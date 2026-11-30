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
        method = await current_procedure(receiver)
        if method["revision"] != 2 or method["digest"] != update["digest"] or "condition" not in method["content"]:
            raise ValueError("the open agent connection did not get the revised procedure")

        actions = await call(receiver, "list_actions", work=work)
        outgoing = actions["items"][0]
        sources = await call(receiver, "discover", tag="calibration")
        readbacks = [await call(receiver, "read", **pin(hit)) for hit in sources["items"]]
        originals = {record["document"]["origin"]: record for record in readbacks}
        if (pin(outgoing) != pin(initial) or outgoing["member"] != "outgoing-operator"
                or pin(originals["upload"]) != pin(guide) or pin(originals["entered"]) != pin(note)):
            raise ValueError("the second agent failed to recover the first contribution and both original documents")
        instruction = "During heavy rain, run a reference calibration every 20 minutes only while tracking continues."
        if instruction not in originals["entered"]["body"]:
            raise ValueError("entered direction does not support the expected instruction")
        result = await call(receiver, "log_action", work=work, request_id="incoming-brief",
                            title="Wet-weather question resolved", body=instruction,
                            citations=[pin(originals["upload"]), pin(originals["entered"])])
        final = await call(sender, "list_actions", work=work)
        if [pin(item) for item in final["items"]] != [pin(result), pin(initial)] or result["member"] != "incoming-lead":
            raise ValueError("both contributions must be visible in the same work log")

    return {"work": work, "published_skills": [first, update], "documents": [
        {"title": guide["title"], "origin": "upload", **pin(guide)},
        {"title": originals["entered"]["title"], "origin": "entered", **pin(note)}],
        "actions": [{"member": item["member"], "title": item["title"], "body": item["body"], **pin(item)}
                    for item in reversed(final["items"])]}


def run_demo(as_json=False):
    if not find_spec("mcp") or not find_spec("yaml"):
        raise ValueError("Install the demo dependencies with: python -m pip install -e '.[mcp]'")
    with TemporaryDirectory() as directory:
        report = asyncio.run(team_journey(Path(directory) / "team.sqlite"))
    if as_json:
        print(json.dumps(report, indent=2))
        return
    print("Two teammates · one shared workspace · scripted MCP walkthrough\n")
    print("The outgoing operator loads shift-briefing v1 and uploads the observing guide.")
    print("  Action log —", report["actions"][0]["body"])
    print("\nThe operator publishes shift-briefing v2. Its new step asks for the limits of each instruction.")
    print("The incoming lead enters the new wet-weather direction, opens both docs and the prior action,")
    print("and uses the current procedure on the same connection.")
    print("  Action log —", report["actions"][1]["body"])
    print("\nVerified two separately attributed actions, two document origins and two published skill revisions.")
