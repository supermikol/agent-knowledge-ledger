"""Translate four on-device model tools into calls on the public ledger's MCP server."""

import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False))


def handle(records, record_id):
    for key, entry in records.items():
        if entry["record_id"] == record_id:
            return key
    key = f"r{len(records) + 1}"
    records[key] = {"record_id": record_id}
    return key


def arguments_for(tool, supplied, records):
    if tool == "read":
        ref = supplied["ref"]
        return {"record_id": records.get(ref, {}).get("record_id", ref)}
    if tool == "capture":
        citations = []
        for ref in supplied["sources"]:
            source = records.get(ref, {})
            if "digest" not in source or source["kind"] == "handoff":
                raise ValueError("Choose source refs marked citable by read. Open an original if needed. A handoff is never a citable source.")
            citations.append({"record_id": source["record_id"], "digest": source["digest"]})
        return {"title": supplied["title"], "body": supplied["body"],
                "request_id": "incoming-apple-shift", "citations": citations}
    return supplied


async def dispatch(directory, tool, arguments):
    server = StdioServerParameters(
        command=sys.executable, cwd=ROOT, env={"PYTHONDONTWRITEBYTECODE": "1"},
        args=["-m", "knowledge_ledger.mcp_server", "--db", str(directory / "run.sqlite"), "--audience", "field"],
    )
    with (directory / "mcp.stderr").open("a") as log:
        async with stdio_client(server, errlog=log) as (reader, writer), ClientSession(reader, writer) as client:
            await client.initialize()
            result = await client.call_tool(tool, arguments)
    if result.isError:
        raise ValueError(result.content[0].text)
    if result.structuredContent is None:
        raise RuntimeError(f"{tool} returned no structured result")
    return result.structuredContent


async def run(directory, tool, supplied):
    records = load(directory / "handles.json")
    stage = (directory / "stage").read_text()
    try:
        arguments = arguments_for(tool, supplied, records)
        value = await dispatch(directory, tool, arguments)
    except ValueError as error:
        print(f"  {tool} rejected: {error}", file=sys.stderr)
        return {"error": str(error)}

    if tool in ("search", "discover"):
        items = [{"ref": handle(records, row["record_id"]), "title": row["title"],
                  "status": row["status"], "kind": row["kind"]} for row in value["items"]]
        response = {"items": items, "has_more": value["has_more"]}
        print(f"  {tool} {next(iter(arguments.values()))!r} → {len(items)} results", file=sys.stderr)
    elif tool == "read":
        key = handle(records, value["record_id"])
        records[key].update(digest=value["digest"], kind=value["kind"])
        response = {"ref": key, "citable": value["kind"] != "handoff",
                    **{k: value[k] for k in ("title", "body", "revision", "status", "kind", "current")}}
        if value.get("citations"):
            response["sources"] = [{"ref": handle(records, c["record_id"]), "record_id": c["record_id"]}
                                   for c in value["citations"]]
        # Only real MCP reads enter the next model context. An intermediate
        # model answer could misquote the retrieved decision or invent a condition.
        path = directory / f"opened-{stage}.json"
        opened = load(path)
        opened[key] = {**response, "citation_handle": key if response["citable"] else None}
        save(path, opened)
        print(f"  read {value['record_id']} · revision {value['revision']}", file=sys.stderr)
    else:
        response = {"saved": True, "ref": handle(records, value["record_id"]), "title": value["title"]}
        save(directory / "saved.json", {"record_id": value["record_id"], "digest": value["digest"],
                                        "title": supplied["title"], "body": supplied["body"]})
    save(directory / "handles.json", records)
    return response


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in ("search", "discover", "read", "capture"):
        raise SystemExit("This bridge is launched by the Swift example.")
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]), sys.argv[2], json.load(sys.stdin))), ensure_ascii=False))
