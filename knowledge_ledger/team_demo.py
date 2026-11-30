"""Two independent MCP clients use the public interfaces against a temporary shared database."""

import asyncio
import base64
from contextlib import asynccontextmanager
from importlib.resources import files
import json
from importlib.util import find_spec
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from textwrap import fill

from .catalog import Catalog
from .store import Ledger


@asynccontextmanager
async def connect(db, member, client_label):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=[
        "-m", "knowledge_ledger.mcp_server", "--db", str(db), "--allow-documents",
        "--member", member, "--client-label", client_label,
    ])
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as client:
        await client.initialize()
        yield client


async def call(client, name, **arguments):
    result = await client.call_tool(name, arguments)
    if result.isError or result.structuredContent is None:
        raise ValueError(f"{name}: {result.content[0].text}")
    return result.structuredContent


def pin(record):
    return {"record_id": record["record_id"], "digest": record["digest"]}


async def current_procedure(client):
    skills = await call(client, "list_skills", query="shift")
    return await call(client, "read_skill", skill_id=skills["items"][0]["skill_id"])


async def team_journey(db):
    data = files("knowledge_ledger").joinpath("data", "team")
    ledger = Ledger(db)
    catalog = Catalog(ledger)
    first = catalog.publish(data.joinpath("shift-briefing-v1.md").read_text(encoding="utf-8"), 1)
    work = "night-watch"

    async with connect(db, "outgoing-operator", "demo sender") as sender, connect(db, "incoming-lead", "demo receiver") as receiver:
        # These scripted clients let a fork verify the exact same journey offline.
        # Both connections are already open when the operator later publishes an update.
        active = await current_procedure(sender)
        previous_receiver_skill = await current_procedure(receiver)
        if active["digest"] != first["digest"] or previous_receiver_skill["digest"] != first["digest"]:
            raise ValueError("both agents must see the operator's first published procedure")
        upload = await call(sender, "upload_doc", doc_key="observing-guide", title="Night observing guide",
                            filename="observing-guide.md", tags=["calibration"],
                            content_base64=base64.b64encode(data.joinpath("observing-guide.md").read_bytes()).decode())
        guide = await call(sender, "read", **pin(upload))
        if guide["document"]["origin"] != "upload" or "no interval for heavy rain" not in guide["body"]:
            raise ValueError("the uploaded guide must leave the wet-weather question open")
        initial = await call(sender, "log_action", work=work, request_id="outgoing-brief",
                             title="Heavy-rain interval still open",
                             body="Reviewed the guide. Clear skies use 45 minutes and visible frost uses 15. The guide gives no heavy-rain interval.",
                             citations=[pin(guide)])

        update = catalog.publish(data.joinpath("shift-briefing-v2.md").read_text(encoding="utf-8"), 2)
        note = await call(receiver, "add_input_doc", doc_key="wet-weather", title="Wet-weather direction",
                          text=data.joinpath("rain-note.txt").read_text(encoding="utf-8"), tags=["calibration"])
        actions = await call(receiver, "list_actions", work=work)
        outgoing = actions["items"][0]
        if pin(outgoing) != pin(initial) or outgoing["member"] != "outgoing-operator":
            raise ValueError("the incoming lead did not recover the outgoing operator's action")
        sources = await call(receiver, "discover", tag="calibration")
        readbacks = [await call(receiver, "read", **pin(hit)) for hit in sources["items"]]
        originals = {record["document"]["origin"]: record for record in readbacks}
        if pin(originals["upload"]) != pin(guide) or pin(originals["entered"]) != pin(note):
            raise ValueError("the incoming lead did not open both shared document revisions")
        method = await current_procedure(receiver)
        if method["revision"] != 2 or method["digest"] != update["digest"]:
            raise ValueError("the open agent connection did not get the revised procedure")
        step = next((line.removeprefix("2. ") for line in method["content"].splitlines()
                     if line.startswith("2. ") and "leaves unspecified" in line), None)
        if not step:
            raise ValueError("the revised skill must explain how to report the limits of a source")

        clear_and_frost = ("During clear-sky observations, run the reference calibration every 45 minutes. "
                           "If frost is visible on the feed enclosure, shorten the interval to 15 minutes.")
        wet_weather = ("During heavy rain, run a reference calibration every 20 minutes only while tracking continues. "
                       "This direction specifies no interval while tracking is paused.")
        if clear_and_frost not in originals["upload"]["body"] or wet_weather not in originals["entered"]["body"]:
            raise ValueError("the two documents must support the conditions and limits in the scripted handoff")
        cited = [pin(originals["upload"]), pin(originals["entered"])]
        result = await call(receiver, "log_action", work=work, request_id="incoming-brief",
                            title="Rain interval confirmed while tracking continues",
                            body=("The observing guide still sets 45 minutes for clear skies and 15 for visible frost. "
                                  "The observing lead’s wet-weather direction answers the previous shift’s question. "
                                  + wet_weather), citations=cited)
        final = await call(sender, "list_actions", work=work)
        if [pin(item) for item in final["items"]] != [pin(result), pin(initial)]:
            raise ValueError("the outgoing operator could not reopen both contributions in the work log")
        incoming = final["items"][0]
        if incoming["member"] != "incoming-lead" or wet_weather not in incoming["body"]:
            raise ValueError("the follow-up must retain its author and the limit while tracking is paused")
        if (outgoing["citations"] != [pin(guide)] or len(incoming["citations"]) != len(cited)
                or any(ref not in incoming["citations"] for ref in cited)):
            raise ValueError("the actions must cite the exact document revisions read by each teammate")

    documents = []
    for origin in ("upload", "entered"):
        record = originals[origin]
        documents.append({"title": record["title"], "origin": origin, "revision": record["revision"],
                          "body": record["body"], **pin(record)})
    return {
        "work": work,
        "published_skills": [first, update],
        "documents": documents,
        "actions": [{key: item[key] for key in ("member", "client", "title", "body", "record_id", "digest", "citations")}
                    for item in reversed(final["items"])],
        "incoming_read": {
            "prior_action": {"member": outgoing["member"], "title": outgoing["title"], **pin(outgoing)},
            "skill": {"skill_id": method["skill_id"], "revision": method["revision"], "digest": method["digest"],
                      "instruction": step},
        },
    }


def print_paragraph(text, indent="  "):
    print(fill(text, width=88, initial_indent=indent, subsequent_indent=indent))


def run_demo(as_json=False):
    if not find_spec("mcp") or not find_spec("yaml"):
        raise ValueError("Install the demo dependencies with: python -m pip install -e '.[mcp]'")
    with TemporaryDirectory() as directory:
        report = asyncio.run(team_journey(Path(directory) / "team.sqlite"))
    if as_json:
        print(json.dumps(report, indent=2))
        return
    first, second = report["actions"]
    prior = report["incoming_read"]["prior_action"]
    skill = report["incoming_read"]["skill"]
    print(f"{report['work']} | two scripted MCP clients, no model key\n")
    print(f"Outgoing shift | {first['member']} uses shift-briefing v{report['published_skills'][0]['revision']}")
    print("  Logged after opening the uploaded guide")
    print_paragraph(first["body"])
    print(f"\nIncoming shift | {second['member']} picks up {report['work']}")
    print_paragraph(f"Recovered {prior['member']}’s action “{prior['title']}” from the shared log.")
    print("\nShared docs opened by the incoming lead")
    for doc in report["documents"]:
        source_type = "Uploaded file" if doc["origin"] == "upload" else "Directly entered text"
        print(f"  {source_type} | {doc['title']} v{doc['revision']} [{doc['digest'][:10]}]")
        for paragraph in doc["body"].strip().split("\n\n")[1:]:
            print_paragraph(paragraph, indent="    ")
    print(f"\nCurrent team skill | {skill['skill_id']} v{skill['revision']}")
    print_paragraph("The operator published this revision between shifts. The incoming lead read it on the same connection.")
    print_paragraph(skill["instruction"])
    print(f"\nAction added by {second['member']} and reopened by {first['member']}")
    print_paragraph(second["body"])
    documents_by_id = {doc["record_id"]: doc for doc in report["documents"]}
    for citation in second["citations"]:
        doc = documents_by_id[citation["record_id"]]
        print(f"  Cites {doc['title']} v{doc['revision']} [{citation['digest'][:10]}]")
