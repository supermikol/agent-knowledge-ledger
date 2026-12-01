"""Exercise MCP tool calls and restart behavior over real stdio connections."""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import subprocess
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@asynccontextmanager
async def connect(database, audience=None, *, member="local", client_label="MCP"):
    args = ["-m", "knowledge_ledger.mcp_server", "--db", str(database)]
    args.extend(["--member", member, "--client-label", client_label])
    if audience:
        args.extend(["--audience", audience])
    parameters = StdioServerParameters(
        command=sys.executable,
        args=args,
    )
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            yield client


async def call(client, name, arguments):
    response = await client.call_tool(name, arguments)
    if response.isError or response.structuredContent is None:
        raise AssertionError(f"{name} did not return a structured result: {response.content}")
    return response.structuredContent


async def exercise(database):
    async with connect(database) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
        assert set(tools) == {"search", "discover", "history", "read", "capture",
                              "log_action", "list_actions", "list_skills", "read_skill", "read_skill_file",
                              "run_skill_script", "list_documents", "read_document_file"}
        assert all("audience" not in tool.inputSchema["properties"] for tool in tools.values())
        denied = await client.call_tool("read", {"record_id": "receiver-notes", "audience": "review"})
        assert denied.isError, "model-supplied arguments must not widen the default field audience"
        results = await call(client, "search", {"query": "calibration"})
        rule = next(row for row in results["items"] if row["record_id"] == "cadence-rule")
        source = await call(client, "read", {"record_id": rule["record_id"], "digest": rule["digest"]})
        by_tag = await call(client, "discover", {"tag": "frost"})
        assert [row["record_id"] for row in by_tag["items"]] == ["frost-exception"]
        history = await call(client, "history", {"record_id": rule["record_id"]})
        previous = next(row for row in history["items"] if not row["current"])
        earlier = await call(client, "read", {"record_id": rule["record_id"], "digest": previous["digest"]})
        assert "30 minutes" in earlier["body"]
        citation = {"record_id": "cadence-rule", "digest": source["digest"]}
        supplied = {
            "request_id": "stdio-handoff",
            "title": "Field calibration handoff",
            "body": "Use the adopted calibration interval in the cited field guide.",
            "citations": [citation],
        }
        capture = await call(client, "capture", supplied)
        replay = await call(client, "capture", supplied)
        assert capture["record_id"] == replay["record_id"]

        changed = await client.call_tool("capture", {**supplied, "body": "Different note."})
        assert changed.isError, "a conflicting retry must reach the host as a tool error"

    async with connect(database) as client:
        saved = await call(client, "read", {"record_id": capture["record_id"]})
        assert saved["body"] == supplied["body"]
        assert saved["citations"] == [citation]
        exact = await call(client, "read", citation)
        assert exact["body"] == source["body"]

    async with connect(database, audience="review") as client:
        restricted = await call(client, "read", {"record_id": "receiver-notes"})
        assert "quartz receiver bench" in restricted["body"]


async def action_journey(db):
    async with connect(db, member="outgoing", client_label="first agent") as first, \
            connect(db, member="incoming", client_label="second agent") as second, \
            connect(db, "review", member="reviewer") as review:
        supplied = {"work": "night-watch", "request_id": "shift", "title": "Open question",
                    "body": "Asked the observing lead for a wet-weather interval."}
        note = await call(first, "log_action", supplied)
        assert note["citations"] == [] and note["member"] == "outgoing" and note["client"] == "first agent"
        replay = await call(first, "log_action", supplied)
        assert replay["digest"] == note["digest"] and replay["record_id"] == note["record_id"]
        conflict = await first.call_tool("log_action", {**supplied, "body": "A different account of the shift."})
        assert conflict.isError
        forged = await first.call_tool("log_action", {**supplied, "member": "another member",
                                                      "request_id": "injected-attribution"})
        if not forged.isError:  # SDKs may ignore unknown arguments.
            assert forged.structuredContent["member"] == "outgoing"
        await call(review, "log_action", {**supplied, "work": "separate-work", "body": "Review-room finding."})
        assert not (await call(second, "list_actions", {"work": "separate-work"}))["items"]
        assert len((await call(review, "list_actions", {"work": "separate-work"}))["items"]) == 1
        # Identical request keys from two separately configured members are independent writes.
        update = await call(second, "log_action", {**supplied, "body": "Checked the timing register."})
        assert update["member"] == "incoming" and update["record_id"] != note["record_id"]
        newest = await call(first, "list_actions", {"work": "night-watch", "limit": 1})
        assert newest["items"][0]["digest"] == update["digest"] and newest["has_more"]
        older = await call(second, "list_actions", {"work": "night-watch", "before": newest["next_before"]})
        assert older["items"][-1]["digest"] == note["digest"] and older["items"][-1]["recorded_at"].endswith("Z")


def main():
    with tempfile.TemporaryDirectory() as directory:
        database = Path(directory) / "demo.sqlite"
        subprocess.run(
            [sys.executable, "-m", "knowledge_ledger", "seed", "--db", str(database)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        asyncio.run(exercise(database))
        asyncio.run(action_journey(database))
    print("PASS: MCP discovery, attribution, uncited actions, work pagination, scoped reads and durable writes")


if __name__ == "__main__":
    main()
