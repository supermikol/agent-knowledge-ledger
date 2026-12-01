"""Exercise a named author's drafts, operator review and two live reader grants over stdio."""

import argparse
import asyncio
from contextlib import asynccontextmanager
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
SKILL = "exposure-window"
EXAMPLE = ROOT / "examples" / SKILL
TEXT = (EXAMPLE / "SKILL.md").read_text(encoding="utf-8")
FILES = json.loads((EXAMPLE / "companions.json").read_bytes())
SCRIPT = "scripts/window.js"
AUTHOR = ["--member", "scheduler", "--audience", "review"]


def cli(db, operation, *flags, ok=True):
    proc = subprocess.run([sys.executable, "-m", "knowledge_ledger", operation, "--db", str(db), *flags],
                          cwd=ROOT, text=True, capture_output=True)
    assert (proc.returncode == 0) == ok, (operation, proc.stderr or proc.stdout)
    return json.loads(proc.stdout)


@asynccontextmanager
async def client(db, member, audience, *grants):
    params = StdioServerParameters(command=sys.executable, cwd=ROOT, args=[
        "-m", "knowledge_ledger.mcp_server", "--db", str(db),
        "--audience", audience, "--member", member, *grants,
    ])
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        yield session


async def call(session, tool, **args):
    response = await session.call_tool(tool, args)
    assert not response.isError and response.structuredContent is not None, (tool, response.content)
    return response.structuredContent


async def denied(session, tool, reason=None, **args):
    response = await session.call_tool(tool, args)
    assert response.isError, (tool, response.content)
    if reason:
        assert reason in response.content[0].text.lower(), (tool, response.content)
    return response.content[0].text


async def journey(directory):
    db = directory / "night.sqlite"
    cli(db, "init")
    # Start with real previous-edition DDL and a legacy row. Its digest is over exact UTF-8 bytes.
    old = (ROOT / "knowledge_ledger/data/team/shift-briefing-v1.md").read_bytes()
    legacy_hash = hashlib.sha256(old).hexdigest()
    with sqlite3.connect(db) as conn:
        conn.execute("""CREATE TABLE team_skill_revisions
            (skill_id TEXT NOT NULL, revision INTEGER NOT NULL, audience TEXT NOT NULL,
             description TEXT NOT NULL, digest TEXT NOT NULL, content TEXT NOT NULL,
             PRIMARY KEY (skill_id, revision))""")
        conn.execute("INSERT INTO team_skill_revisions VALUES(?,?,?,?,?,?)",
                     ("shift-briefing", 1, "field", "Prepare a briefing.", legacy_hash, old.decode()))
    sid = {"skill_id": SKILL}
    async with client(db, "scheduler", "review", "--allow-skill-authoring") as author, \
            client(db, "other-reviewer", "review", "--allow-skill-authoring") as peer, \
            client(db, "night-reader", "review", "--allow-documents") as reader:
        legacy = await call(reader, "read_skill", skill_id="shift-briefing")
        assert legacy["digest"] == legacy_hash and legacy["content"].encode() == old
        await denied(reader, "create_skill_draft", "unknown tool", text=TEXT)
        draft = await call(author, "create_skill_draft", text=TEXT, files=FILES)
        first_token = draft["digest"]
        assert draft["member"] == "scheduler" and draft["audience"] == "review"
        await denied(peer, "read_skill_draft", **sid)
        await denied(reader, "read_skill", "unavailable", **sid)
        draft_read = cli(db, "read-skill-draft", "--id", SKILL, *AUTHOR, "--include-files")
        assert draft_read["digest"] == first_token and draft_read["content"] == TEXT
        assert all(draft_read["file_contents"][k] == v for k, v in FILES.items())
        one_file = await call(author, "read_skill_draft_file", **sid,
                              expected_digest=first_token, path=SCRIPT)
        assert one_file["content"] == FILES[SCRIPT]
        for bad_files in [
            {**FILES, "examples/window.json": '[{"input":{"minutes":12,"exposure":3},"expected":19}]'},
            {SCRIPT: FILES[SCRIPT]},
            {**FILES, "../notes.md": "invalid path"},
        ]:
            await denied(author, "update_skill_draft", **sid, expected_digest=first_token, files=bad_files)
        assert (await call(author, "read_skill_draft", **sid))["digest"] == first_token
        await denied(peer, "discard_skill_draft", **sid, expected_digest=first_token)
        def publish(token):
            return cli(db, "publish-skill-draft", "--id", SKILL, *AUTHOR, "--expected-digest", token)

        first = publish(first_token)
        assert first["revision"] == 1 and publish(first_token) == first
        pub = await call(reader, "read_skill", **sid)
        assert pub["digest"] == first["digest"] and pub["current"] and pub["content"] == TEXT
        assert {f["path"] for f in pub["files"]} == {"SKILL.md", *FILES}
        assert FILES[SCRIPT] not in json.dumps(pub)
        path = "references/notes.md"
        page, offset = "", 0
        while offset is not None:
            part = await call(reader, "read_skill_file", **sid, revision=1, path=path, offset=offset, limit=87)
            assert len(part["content"]) <= 87 and part["offset"] == offset
            page += part["content"]
            offset = part["next_offset"]
        assert page == FILES[path]

        # Independent schedule: 24 minutes, four used for setup, four full 5-minute exposures.
        args = dict(**sid, revision=1, path=SCRIPT, input={"minutes":24, "exposure":5})
        run1 = await call(reader, "run_skill_script", **args)
        assert run1["digest"] == first["digest"] and run1["output"] == 4

        second_draft = await call(author, "create_skill_draft", **sid, base_revision=1)
        competing = await call(peer, "create_skill_draft", text=TEXT, base_revision=1)
        # A six-minute setup leaves only 18 minutes. The published example still has two exposures.
        revised_files = {**FILES, SCRIPT: FILES[SCRIPT].replace(" - 4", " - 6")}
        edit = await call(author, "update_skill_draft", **sid, expected_digest=second_draft["digest"], file_changes={SCRIPT: revised_files[SCRIPT]})
        assert edit["digest"] != second_draft["digest"]
        cli(db, "publish-skill-draft", "--id", SKILL, *AUTHOR, "--expected-digest", second_draft["digest"], ok=False)
        await denied(author, "discard_skill_draft", **sid, expected_digest=second_draft["digest"])
        assert (await call(reader, "run_skill_script", **args))["output"] == 4
        second = publish(edit["digest"])
        assert second["revision"] == 2 and second["digest"] != first["digest"]
        cli(db, "publish-skill-draft", "--id", SKILL, "--member", "other-reviewer", "--audience", "review",
            "--expected-digest", competing["digest"], ok=False)
        await call(peer, "discard_skill_draft", **sid, expected_digest=competing["digest"])
        await denied(peer, "read_skill_draft", **sid)
        assert not (await call(reader, "read_skill", **sid, revision=1))["current"]
        await denied(reader, "run_skill_script", "stale", **args)
        run2 = await call(reader, "run_skill_script", **{**args, "revision":2})
        assert run2["output"] == 3 and run2["digest"] == second["digest"]
        from_cli = cli(db, "run-skill-script", "--audience", "review", "--id", SKILL, "--revision", "2",
                       "--path", SCRIPT, "--input", json.dumps(args["input"]))
        assert from_cli == run2
        # The host narrows the participant's launch grant and starts a new stdio process.
        async with client(db, "night-reader", "field") as downgraded:
            assert not (await call(downgraded, "list_skills", query=SKILL))["items"]
            for name, extra in [("read_skill", {}), ("read_skill_file", {"revision":2, "path":SCRIPT}),
                                ("run_skill_script", {"revision":2, "path":SCRIPT, "input":args["input"]})]:
                await denied(downgraded, name, "unavailable", **sid, **extra)
        cli(db, "withdraw-skill", "--audience", "review", "--id", SKILL, "--revision", "1", ok=False)
        inherited = await call(author, "create_skill_draft", text=TEXT, base_revision=2)
        cli(db, "withdraw-skill", "--audience", "review", "--id", SKILL, "--revision", "2")
        assert not (await call(author, "list_skill_drafts"))["items"]
        await denied(author, "read_skill_draft", **sid, include_files=True)
        await denied(author, "read_skill_draft_file", **sid, expected_digest=inherited["digest"], path=SCRIPT)
        await call(author, "discard_skill_draft", **sid, expected_digest=inherited["digest"])
        listed = await call(reader, "list_skills", query=SKILL)
        assert not listed["items"] and listed["exact_withdrawn"]
        await denied(reader, "read_skill", **sid, revision=1)
        await denied(reader, "read_skill_file", **sid, revision=2, path=SCRIPT)
        await denied(reader, "run_skill_script", **{**args, "revision":2})
    with sqlite3.connect(db) as conn:
        persisted = conn.execute("SELECT revision, digest, content FROM team_skill_revisions WHERE skill_id=? ORDER BY revision",
                                 (SKILL,)).fetchall()
        companions = conn.execute("SELECT files FROM team_skill_packages WHERE skill_id=? ORDER BY revision",
                                  (SKILL,)).fetchall()
    assert [json.loads(row[0]) for row in companions] == [FILES, revised_files]
    for (_, digest, text), (raw,) in zip(persisted, companions, strict=True):
        all_files = {"SKILL.md": text, **json.loads(raw)}
        canonical = json.dumps(all_files, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        assert hashlib.sha256(canonical.encode()).hexdigest() == digest
    assert persisted == [(1, first["digest"], TEXT), (2, second["digest"], TEXT)]
    return {"skill": SKILL, "legacy_digest": legacy_hash, "revisions": [run1, run2],
            "historical_rows_after_withdrawal": len(persisted), "sqlite": sqlite3.sqlite_version}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="ledger-calculator-") as tmp:
        receipt = asyncio.run(journey(Path(tmp)))
    if args.report:
        inputs = [*sorted((ROOT / "knowledge_ledger").glob("*.py")), ROOT / "pyproject.toml",
                  *sorted(EXAMPLE.iterdir()), ROOT / "knowledge_ledger/data/team/shift-briefing-v1.md",
                  Path(__file__).resolve()]
        receipt.update(python=platform.python_version(), os=platform.system(), machine=platform.machine(),
                       dependencies={pkg: version(pkg) for pkg in ("quickjs-rs", "wasmtime", "mcp", "pydantic")},
                       inputs_sha256={str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                                      for p in inputs})
        args.report.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("Verified legacy migration, draft isolation, operator publication, script-only revision, scoped execution and withdrawal.")


if __name__ == "__main__":
    main()
