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
from .documents import enter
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
    skills = await call(client, "list_skills", query="campaign-brief")
    return await call(client, "read_skill", skill_id=skills["items"][0]["skill_id"])


async def team_journey(db):
    data = files("knowledge_ledger").joinpath("data", "team")
    ledger = Ledger(db)
    catalog = Catalog(ledger)
    first = catalog.publish(data.joinpath("campaign-brief-v1.md").read_text(encoding="utf-8"), 1)
    work = "spring-email"

    async with connect(db, "campaign-planner", "demo sender") as sender, connect(db, "campaign-owner", "demo receiver") as receiver:
        # These scripted clients let a fork verify the exact same journey offline.
        # Both connections are already open when the operator later publishes an update.
        active = await current_procedure(sender)
        previous_receiver_skill = await current_procedure(receiver)
        if active["digest"] != first["digest"] or previous_receiver_skill["digest"] != first["digest"]:
            raise ValueError("both agents must see the operator's first published procedure")
        upload = await call(sender, "upload_doc", doc_key="spring-email-plan", title="Spring email launch plan",
                            filename="spring-email-plan.md", tags=[work],
                            content_base64=base64.b64encode(data.joinpath("spring-email-plan.md").read_bytes()).decode())
        plan = await call(sender, "read", **pin(upload))
        launch = "Feature the Storage Collection. Send the spring campaign email to returning customers on Friday."
        pending = "The offer is pending merchandising approval."
        if plan["document"]["origin"] != "upload" or any(text not in plan["body"] for text in (launch, pending)):
            raise ValueError("the uploaded plan must specify the launch details and leave the offer pending")
        initial = await call(sender, "log_action", work=work, request_id="draft-brief",
                             title="Spring email brief awaiting offer approval",
                             body=f"{launch} {pending}", citations=[pin(plan)])

        # Merchandising shares the approval before the second teammate picks up the brief.
        note = enter(ledger, record_id="spring-email-offer", revision=1, audience="field",
                     title="Spring email offer approval", author="merchandising", format="markdown",
                     text=data.joinpath("spring-email-offer.md").read_text(encoding="utf-8"), tags=[work])
        update = catalog.publish(data.joinpath("campaign-brief-v2.md").read_text(encoding="utf-8"), 2)
        actions = await call(receiver, "list_actions", work=work)
        outgoing = actions["items"][0]
        if pin(outgoing) != pin(initial) or outgoing["member"] != "campaign-planner" or pending not in outgoing["body"]:
            raise ValueError("the campaign owner did not recover the planner's open item")
        sources = await call(receiver, "discover", tag=work)
        readbacks = [await call(receiver, "read", **pin(hit)) for hit in sources["items"]]
        originals = {record["document"]["origin"]: record for record in readbacks}
        if pin(originals["upload"]) != pin(plan) or pin(originals["entered"]) != pin(note):
            raise ValueError("the campaign owner did not open both shared document revisions")
        method = await current_procedure(receiver)
        if method["revision"] != 2 or method["digest"] != update["digest"]:
            raise ValueError("the open agent connection did not get the revised procedure")
        step = next((line.removeprefix("2. ") for line in method["content"].splitlines()
                     if line.startswith("2. ") and "offer scope" in line and "offer end date" in line), None)
        if not step:
            raise ValueError("the revised skill must ask for the offer scope and end date")

        offer = "Merchandising approved 15% off the Storage Collection only, valid Friday through Sunday."
        if offer not in originals["entered"]["body"]:
            raise ValueError("the entered approval must confirm the offer, its scope, and its end date")
        cited = [pin(originals["upload"]), pin(originals["entered"])]
        result = await call(receiver, "log_action", work=work, request_id="brief-for-review",
                            title="Spring email campaign brief ready for review",
                            body=f"{launch} {offer}", citations=cited)
        final = await call(sender, "list_actions", work=work)
        if [pin(item) for item in final["items"]] != [pin(result), pin(initial)]:
            raise ValueError("the campaign planner could not reopen both contributions in the work log")
        incoming = final["items"][0]
        if incoming["member"] != "campaign-owner" or incoming["body"] != f"{launch} {offer}":
            raise ValueError("the completed brief must retain its author, launch details, and offer")
        if (outgoing["citations"] != [pin(plan)] or len(incoming["citations"]) != len(cited)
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
    print(f"Draft brief | {first['member']} uses {skill['skill_id']} v{report['published_skills'][0]['revision']}")
    print("  Logged after opening the uploaded launch plan")
    print_paragraph(first["body"])
    print(f"\nHandoff | {second['member']} picks up {report['work']}")
    print_paragraph(f"Recovered {prior['member']}’s action “{prior['title']}” from the shared log.")
    print("\nShared docs opened by the campaign owner")
    for doc in report["documents"]:
        source_type = "Uploaded file" if doc["origin"] == "upload" else "Directly entered text"
        print(f"  {source_type} | {doc['title']} v{doc['revision']} [{doc['digest'][:10]}]")
        for paragraph in doc["body"].strip().split("\n\n")[1:]:
            print_paragraph(paragraph, indent="    ")
    print(f"\nCurrent team skill | {skill['skill_id']} v{skill['revision']}")
    print_paragraph("The campaign owner opened the new revision through the same connection.")
    print_paragraph(skill["instruction"])
    print(f"\n{second['title']} | saved by {second['member']}, reopened by {first['member']}")
    print_paragraph(second["body"])
    documents_by_id = {doc["record_id"]: doc for doc in report["documents"]}
    for citation in second["citations"]:
        doc = documents_by_id[citation["record_id"]]
        print(f"  Cites {doc['title']} v{doc['revision']} [{citation['digest'][:10]}]")
