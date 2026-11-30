"""Verify catalog publication, live MCP refresh and optional native Codex installation."""

import argparse
import asyncio
from contextlib import asynccontextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "team-knowledge"
PLUGIN_ID = "team-knowledge@agent-knowledge-ledger"


def cli(db, operation, *args, succeeds=True):
    result = subprocess.run([sys.executable, "-m", "knowledge_ledger", operation, "--db", str(db), *args],
                            cwd=ROOT, text=True, capture_output=True)
    if (result.returncode == 0) != succeeds:
        raise AssertionError(f"{operation}: {result.stderr or result.stdout}")
    return json.loads(result.stdout)


def publish(db, path, revision, audience="field", succeeds=True):
    return cli(db, "publish-skill", "--file", str(path), "--revision", str(revision),
               "--audience", audience, succeeds=succeeds)


def fixture(directory, name, instructions, description="Compare the bench readings."):
    path = directory / (name + ".md")
    text = f"---\r\nname: {name}\r\ndescription: >-\r\n  {description}\r\n---\r\n\r\n{instructions}\r\n"
    path.write_bytes(text.encode())
    return path


@asynccontextmanager
async def client(db, audience):
    params = StdioServerParameters(command=sys.executable, cwd=ROOT,
                                  args=["-m", "knowledge_ledger.mcp_server", "--db", str(db), "--audience", audience])
    async with stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()
        yield session


async def call(session, name, arguments):
    response = await session.call_tool(name, arguments)
    if response.isError or response.structuredContent is None:
        raise AssertionError(f"{name}: {response.content}")
    return response.structuredContent


async def catalog_journey(directory, db):
    original = fixture(directory, "bench-setup", "Set the meter to the low range.")
    initial_bytes = original.read_bytes()
    receipt = publish(db, original, 1)
    assert receipt["digest"] == hashlib.sha256(initial_bytes).hexdigest()
    hidden = fixture(directory, "review-instrument", "Inspect the review-only circuit.")
    publish(db, hidden, 1, "review")
    publish(db, fixture(directory, "meter-care", "Store the meter in its case.", "Protect the meter."), 1)
    async with client(db, "field") as field, client(db, "review") as review:
        before = await call(field, "read_skill", {"skill_id": "bench-setup"})
        assert before["content"].encode() == initial_bytes and before["current"]
        listed = await call(field, "list_skills", {"query": "bench"})
        assert [r["skill_id"] for r in listed["items"]] == ["bench-setup"]
        # The seed contains ordinary calibration decisions with "cadence" in
        # their titles. Those records must never appear as published methods.
        assert (await call(field, "list_skills", {"query": "cadence"}))["items"] == []
        page = await call(field, "list_skills", {"limit": 1})
        tail = await call(field, "list_skills", {"limit": 1, "after": page["next_after"]})
        assert page["has_more"] and page["items"][0]["skill_id"] == "bench-setup"
        assert not tail["has_more"] and tail["items"][0]["skill_id"] == "meter-care"
        assert "review-instrument" not in json.dumps(await call(field, "list_skills", {}))
        denied = await field.call_tool("read_skill", {"skill_id": "review-instrument", "revision": 1})
        assert denied.isError and "skill unavailable" in denied.content[0].text
        assert (await call(review, "read_skill", {"skill_id": "review-instrument"}))["content"].encode() == hidden.read_bytes()
        specs = (await field.list_tools()).tools
        assert "publish_skill" not in [tool.name for tool in specs]
        assert publish(db, original, 1) == receipt
        changed = fixture(directory, "bench-setup", "Set the meter to the high range.")
        assert "immutable" in publish(db, changed, 1, succeeds=False)["error"]
        assert "consecutive" in publish(db, changed, 3, succeeds=False)["error"]
        assert "audience" in publish(db, changed, 2, "review", succeeds=False)["error"]
        publish(db, changed, 2)
        current = await call(field, "read_skill", {"skill_id": "bench-setup"})
        assert current["content"].encode() == changed.read_bytes() and current["revision"] == 2
        prior = await call(field, "read_skill", {"skill_id": "bench-setup", "revision": 1})
        assert not prior["current"] and prior["content"].encode() == initial_bytes
    print("Verified immutable skill revisions, exact file bytes, visibility and live MCP refresh.")


async def native_journey(directory, db, codex):
    # A fresh host profile exercises native installation without touching a user's
    # marketplace, keychain, MCP configuration, enablement or existing chat.
    profile, home, work = (directory / name for name in ("profile", "home", "empty-workspace"))
    for location in (profile, home, work):
        location.mkdir()
    env = {k: os.environ[k] for k in ("PATH", "TMPDIR", "LANG", "LC_ALL", "SYSTEMROOT") if k in os.environ}
    env.update(HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(profile))

    def run(args):
        return subprocess.check_output(args, cwd=work, env=env, text=True, timeout=60)

    run([sys.executable, str(PLUGIN / "connect.py"), "--local", str(db),
         "--member", "operator-demo", "--client-label", "codex-eval", "--allow-documents"])
    run([codex, "plugin", "marketplace", "add", str(ROOT)])
    installed = json.loads(run([codex, "plugin", "add", PLUGIN_ID, "--json"]))
    assert installed["pluginId"] == PLUGIN_ID
    process = await asyncio.create_subprocess_exec(
        codex, "app-server", cwd=work, env=env, stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=4_000_000,
    )
    seq = 0

    async def request(method, params):
        nonlocal seq
        seq += 1
        process.stdin.write((json.dumps({"method": method, "id": seq, "params": params}) + "\n").encode())
        await process.stdin.drain()
        while raw := await asyncio.wait_for(process.stdout.readline(), 45):
            message = json.loads(raw)
            if message.get("id") == seq:
                if "error" in message:
                    raise AssertionError(f"{method}: {message['error']}")
                return message["result"]
        raise AssertionError(f"native client stopped before {method}")

    try:
        await request("initialize", {"clientInfo": {"name": "ledger-evaluation", "version": "1"},
                                     "capabilities": {"experimentalApi": True}})
        process.stdin.write(b'{"method":"initialized"}\n')
        skills = await request("skills/list", {"cwds": [str(work)], "forceReload": True})
        entry = next(s for row in skills["data"] for s in row["skills"] if s["name"] == "team-knowledge:team-knowledge")
        source = PLUGIN / "skills" / "team-knowledge" / "SKILL.md"
        assert Path(entry["path"]).is_relative_to(profile.resolve()) and Path(entry["path"]).read_bytes() == source.read_bytes()
        thread = await request("thread/start", {"cwd": str(work), "ephemeral": True, "approvalPolicy": "never", "sandbox": "read-only"})
        thread_id = thread["thread"]["id"]
        servers = await request("mcpServerStatus/list", {"threadId": thread_id, "detail": "full"})
        server = next(s for s in servers["data"] if s.get("pluginId") == PLUGIN_ID)
        assert "read_skill" in server["tools"], server.get("toolsError")
        identity = {"threadId": thread_id, "server": server["name"]}

        async def load():
            response = await request("mcpServer/tool/call", {**identity, "tool": "read_skill",
                                     "arguments": {"skill_id": "bench-setup"}})
            assert not response.get("isError"), response["content"]
            return response["structuredContent"]

        assert (await load())["revision"] == 2
        update = fixture(directory, "bench-setup", "Stop and record saturation before changing the range.")
        publish(db, update, 3)
        latest = await load()
        assert latest["revision"] == 3 and latest["content"].encode() == update.read_bytes()
        print("Verified native Codex install, loaded plugin skill and live method update on the same native connection.")
    finally:
        process.terminate()
        await process.wait()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", action="store_true", help="also exercise installed Codex CLI with an isolated temporary profile")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="ledger-skill-eval-") as directory:
        path = Path(directory).resolve()
        db = path / "ledger.sqlite"
        cli(db, "seed")
        await catalog_journey(path, db)
        if args.native:
            codex = shutil.which("codex")
            if not codex:
                raise SystemExit("Codex CLI is required for --native")
            await native_journey(path, db, codex)


if __name__ == "__main__":
    asyncio.run(main())
