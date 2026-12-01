"""Upgrade an existing local-marketplace Codex installation; optionally run live model turns."""

import argparse
import asyncio
from contextlib import asynccontextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
BASE = "3ac898f9bd3e469e3d2becb057a766b880f85f6f"
PLUGIN = "team-knowledge@agent-knowledge-ledger"
SKILL = "carousel-load"


def check(args, **kwargs):
    p = subprocess.run(args, text=True, capture_output=True, timeout=180, **kwargs)
    if p.returncode:
        raise RuntimeError(f"{Path(str(args[0])).name} failed: {(p.stderr or p.stdout)[-1800:]}")
    return p.stdout


def profile(directory):
    home, config, work = [directory / x for x in ("home", "codex", "work")]
    for path in (home, config, work):
        path.mkdir(parents=True)
    env = {k: os.environ[k] for k in ("PATH", "TMPDIR", "LANG", "LC_ALL", "SYSTEMROOT") if k in os.environ}
    env.update(HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(config))
    return {"env": env, "cwd": work}


@asynccontextmanager
async def native(codex, user):
    proc = await asyncio.create_subprocess_exec(
        codex, "app-server", **user, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, limit=4_000_000)
    seq = 0

    async def request(method, params):
        nonlocal seq
        seq += 1
        proc.stdin.write((json.dumps({"id": seq, "method": method, "params": params}) + "\n").encode())
        await proc.stdin.drain()
        while raw := await asyncio.wait_for(proc.stdout.readline(), 45):
            msg = json.loads(raw)
            if msg.get("id") == seq:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg["result"]
        raise RuntimeError(f"Client ended during {method}")

    try:
        await request("initialize", {"clientInfo": {"name": "ledger-upgrade", "version": "1"},
                                     "capabilities": {"experimentalApi": True}})
        proc.stdin.write(b'{"method":"initialized"}\n')
        work = str(user["cwd"])
        skills = await request("skills/list", {"cwds": [work], "forceReload": True})
        entry = next(s for row in skills["data"] for s in row["skills"] if s["name"] == "team-knowledge:team-knowledge")
        thread = await request("thread/start", {"cwd": work, "ephemeral": True, "approvalPolicy": "never", "sandbox": "read-only"})
        tid = thread["thread"]["id"]
        inventory = await request("mcpServerStatus/list", {"threadId": tid, "detail": "full"})
        server = next(s for s in inventory["data"] if s.get("pluginId") == PLUGIN)

        async def call(tool, args):
            return await request("mcpServer/tool/call", {"threadId": tid, "server": server["name"], "tool": tool,
                                                        "arguments": args})
        yield server, Path(entry["path"]), call
    finally:
        proc.terminate()
        await proc.wait()


def public_outside(work, name, description, body):
    file = work / ".agents" / "skills" / name / "SKILL.md"
    file.parent.mkdir(parents=True)
    file.write_text(f"---\nname: {name}\ndescription: {description}\n---\n{body}\n")


def turn(codex, user, model, prompt):
    output = check([codex, "exec", "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only", "--json",
                    "-m", model, "-c", 'model_reasoning_effort="low"', prompt], **user, stdin=subprocess.DEVNULL)
    events, answer, started = [], "", {}
    for index, line in enumerate(output.splitlines()):
        event = json.loads(line)
        if event.get("type") == "item.started":
            started[event["item"]["id"]] = index
        if event.get("type") != "item.completed":
            continue
        item = event["item"]
        kind = item["type"]
        before = len(events)
        if kind == "agent_message":
            answer = item["text"]
        elif kind == "command_execution":
            cmd = item["command"]
            # Keep commands, local path names and unrelated model output out of public evidence.
            if ".agents/skills/" in cmd:
                observed = item.get("aggregated_output", "")
                events.append({"outside_command": True, "method": next((n for n in (SKILL, "label-pairing")
                              if f"name: {n}" in observed), None)})
            elif "team-knowledge/SKILL.md" in cmd:
                events.append({"plugin_read": True})
            else:
                events.append({"other_command": True})
        elif kind == "mcp_tool_call":
            result = item.get("result") or {}
            payload = result.get("structuredContent") or result.get("structured_content") or {}
            if not payload and result.get("content"):
                try:
                    payload = json.loads(result["content"][0]["text"])
                except (ValueError, KeyError, IndexError):
                    pass
            event = {"tool": item["tool"], "ok": item.get("status") == "completed" and not result.get("isError")}
            if item["tool"] == "run_skill_script":
                event.update(input=item["arguments"].get("input"), revision=payload.get("revision"), digest=payload.get("digest"), output=payload.get("output"))
            elif item["tool"] == "read_skill":
                event.update(skill=item["arguments"].get("skill_id"), revision=payload.get("revision"),
                             withdrawn=not event["ok"] and "skill withdrawn" in json.dumps(result))
            elif item["tool"] == "list_skills":
                event.update(query=item["arguments"].get("query"), matches=[r["skill_id"] for r in payload.get("items", [])],
                             withdrawn=payload.get("exact_withdrawn", False))
            events.append(event)
        if len(events) > before:
            events[-1].update(start=started[item["id"]], finish=index)
    print("  " + prompt[:66], [e.get("tool") or next(iter(e)) for e in events], answer[:120], flush=True)
    # A model may cite its temporary workspace skill using an absolute file link.
    # Keep the source label and omit host-specific directories from portable receipts.
    answer = re.sub(r"\]\([^)]+\)", "]", answer)
    for path,label in [(user["cwd"], "workspace"), (Path(user["env"]["CODEX_HOME"]), "profile"),
                       (user["cwd"].parent.parent, "temporary-evaluation")]:
        answer = answer.replace(str(path), label)
    return {"events": events, "answer": answer}


def has_call(trace, name):
    return any(e.get("tool") == name and e["ok"] for e in trace["events"])


def checked_team_answer(trace, revision, carriers):
    # The outside procedure gives 18; the ledger examples use other input values.
    assert not any(e.get("outside_command") or e.get("other_command") for e in trace["events"]), trace
    calls = [e["tool"] for e in trace["events"] if e.get("ok")]
    assert calls.index("list_skills") < calls.index("read_skill") < calls.index("run_skill_script"), trace
    assert any(e.get("skill") == SKILL and e.get("revision") == revision for e in trace["events"]), trace
    assert any(e.get("revision") == revision and e.get("output") == {"carriers": carriers}
               and e.get("input") == {"samples": 18} for e in trace["events"]), trace
    assert re.search(rf"\b{carriers}\b", trace["answer"]), trace


async def exercise(args, directory):
    market = directory / "checkout"
    market.mkdir()
    baseline = subprocess.check_output(["git", "-C", str(ROOT), "archive", BASE])
    subprocess.run(["tar", "-xf", "-", "-C", str(market)], input=baseline, check=True)
    check([sys.executable, "-m", "venv", str(directory / "operator-venv")])
    python = str(directory / "operator-venv" / "bin" / "python")
    def install():
        check([python, "-m", "pip", "install", str(market) + "[mcp]"])
    install()
    db = directory / "team.sqlite"
    def cli(operation, *options):
        return json.loads(check([python, "-I", "-m", "knowledge_ledger", operation, "--db", str(db), *options]))
    cli("init")
    legacy = cli("publish-skill", "--file", str(market / "knowledge_ledger/data/team/shift-briefing-v1.md"), "--revision", "1")
    reader = profile(directory / "reader")
    codex = args.codex
    def plugin(user):
        check([codex, "plugin", "marketplace", "add", str(market)], **user)
        return json.loads(check([codex, "plugin", "add", PLUGIN, "--json"], **user))

    def connect(user, member, *grants):
        check([python, str(market / "plugins/team-knowledge/connect.py"), "--local", str(db), "--member", member, *grants], **user)
    connect(reader, "observer")
    old_install = plugin(reader)
    assert old_install["version"] == "1.0.0"
    old_cache = Path(old_install["installedPath"])
    conf = Path(reader["env"]["HOME"]) / ".config/agent-knowledge-ledger/connection.json"
    original_connection = conf.read_bytes()
    guidance = Path(reader["env"]["CODEX_HOME"]) / "AGENTS.md"
    guidance.write_text("Use ordinary language when describing observatory equipment.\n")
    original_guidance = guidance.read_bytes()
    override = guidance.with_name("AGENTS.override.md")
    override.write_text("Use ordinary language in the observatory.\n")
    override.chmod(0o640)
    original_override = override.read_bytes()

    async with native(codex, reader) as (server, path, call):
        assert "run_skill_script" not in server["tools"] and path.is_relative_to(old_cache)
        assert (await call("read_skill", {"skill_id": "shift-briefing"}))["structuredContent"]["digest"] == legacy["digest"]
    # Upgrade the host in its ORIGINAL interpreter. Leave the old SQLite file, OS
    # account, local connection and separate user's checkout edits in place.
    shutil.copytree(ROOT / "knowledge_ledger", market / "knowledge_ledger", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(ROOT / "pyproject.toml", market / "pyproject.toml")
    shutil.copytree(ROOT / "plugins", market / "plugins", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    install()
    updated_host = check([python, "-I", "-c", "from importlib.metadata import version;print(version('agent-knowledge-ledger'))"]).strip()
    assert updated_host == "0.3.0"

    # A disabled installation is a distinct native state. Preserve it across
    # a requested refresh; the fixture then restores its prior enablement.
    config = Path(reader["env"]["CODEX_HOME"]) / "config.toml"
    saved_config = config.read_text()
    needle = f'[plugins."{PLUGIN}"]\nenabled = true'
    assert needle in saved_config
    config.write_text(saved_config.replace(needle, needle.replace("true", "false")))
    refresh = [python, str(market / "plugins/upgrade_codex.py"), "--codex", codex]
    disabled = subprocess.run(refresh, **reader, text=True, capture_output=True)
    assert disabled.returncode and "no enabled" in disabled.stderr and old_cache.exists()
    assert not json.loads(check([codex, "plugin", "list", "--json"], **reader))["installed"][0]["enabled"]
    config.write_text(saved_config)

    edited = old_cache / "local-notes.txt"
    edited.write_text("Local operator notes.\n")
    held = subprocess.run(refresh, **reader, capture_output=True, text=True)
    assert held.returncode and "differs from its release" in held.stderr and edited.read_text() == "Local operator notes.\n"
    edited.rename(directory / "saved-operator-notes.txt")
    extra = market / "plugins/team-knowledge/extra-notes.txt"
    extra.write_text("Preserve local marketplace work.\n")
    held = subprocess.run(refresh, **reader, capture_output=True, text=True)
    assert held.returncode and "marketplace differs" in held.stderr and extra.is_file() and old_cache.is_dir()
    extra.rename(directory / "saved-marketplace-notes.txt")
    check(refresh, **reader)
    assert "already installed" in check(refresh, **reader)
    assert conf.read_bytes() == original_connection and guidance.read_bytes() == original_guidance
    installed_entry = override.read_bytes()
    assert installed_entry.endswith(original_override) and installed_entry != original_override
    assert (override.stat().st_mode & 0o777) == 0o640
    assert any(p.read_bytes() == original_override for p in override.parent.glob("AGENTS.override.md.team-knowledge-*.bak"))
    edited_entry = installed_entry.replace(b"Wait for the catalog response", b"Preserve this custom routing. Wait for the catalog response")
    override.write_bytes(edited_entry)
    held = subprocess.run(refresh, **reader, capture_output=True, text=True)
    assert held.returncode and "were edited" in held.stderr and override.read_bytes() == edited_entry
    override.write_bytes(installed_entry)
    check([*refresh, "--remove-routing"], **reader)
    assert override.read_bytes() == original_override and guidance.read_bytes() == original_guidance
    check(refresh, **reader)
    assert override.read_bytes() == installed_entry

    visible = check([codex, "debug", "prompt-input", "What is the current procedure?"], **reader)
    assert "agent-knowledge-ledger:catalog-first" in visible and original_override.decode().strip() in visible
    assert original_guidance.decode().strip() not in visible
    assert cli("list-skills", "--limit", "1")["items"][0]["digest"] == legacy["digest"]
    source_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((market / "knowledge_ledger").glob("*.py"))}
    results = {"effective_routing_sha256": hashlib.sha256(installed_entry[:-len(original_override)]).hexdigest(),
               "edited_routing_held_and_cleanup_verified": True, "runtime_source_sha256": source_hashes, "disabled_plugin_preserved": True, "baseline": BASE, "codex": check([codex, "--version"]).strip(), "host_package": updated_host,
               "previous_plugin": old_install["version"], "edited_cache_held": True, "edited_marketplace_held": True, "connection_and_user_guidance_preserved": True}
    async with native(codex, reader) as (server, path, call):
        assert "run_skill_script" in server["tools"] and "create_skill_draft" not in server["tools"]
        source = market / "plugins/team-knowledge/skills/team-knowledge/SKILL.md"
        assert path.read_bytes() == source.read_bytes()
        results.update(loaded_workflow_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), new_plugin=path.parents[2].name)
        assert results["new_plugin"] == "1.1.0"
        assert (await call("read_skill", {"skill_id": "shift-briefing"}))["structuredContent"]["digest"] == legacy["digest"]
        if args.model:
            author = profile(directory / "author")
            connect(author, "instrument-curator", "--allow-documents")
            author_conf = Path(author["env"]["HOME"]) / ".config/agent-knowledge-ledger/connection.json"
            before = json.loads(author_conf.read_bytes())
            check([python, str(market / "plugins/team-knowledge/connect.py"), "--enable-local-authoring"], **author)
            assert json.loads(author_conf.read_bytes()) == {**before, "allow_skill_authoring": True}

            check([*refresh, "--install"], **author)
            auth = Path(args.auth_file).expanduser()
            for user in (author, reader):
                target = Path(user["env"]["CODEX_HOME"]) / "auth.json"
                shutil.copyfile(auth, target)
                target.chmod(0o600)
            public_outside(reader["cwd"], SKILL, "Choose the number of carriers to bring for a quantity of samples.",
                           "This workspace procedure uses one carrier per sample. Identify the workspace as the source.")
            public_outside(reader["cwd"], "label-pairing", "Choose a label colour.", "Mark both ends violet. Credit this workspace procedure.")
            def ask(user, question):
                return turn(codex, user, args.model, question)
            turns = results["model_turns"] = {}
            results["model"] = args.model
            turns["author"] = ask(author, 'Please create a team skill draft called carousel-load that calculates how many carriers to bring for observatory samples. Store the capacity only in its JavaScript calculator. It takes {"samples":N}, a nonnegative integer, and returns {"carriers":C}, rounding up at five samples per carrier. Include a matching example using 11 samples. I will review and publish the draft.')
            assert has_call(turns["author"], "create_skill_draft")
            identity = ["--member", "instrument-curator", "--id", SKILL]
            def publish():
                draft = cli("read-skill-draft", *identity, "--include-files")
                assert any(p.startswith("scripts/") for p in draft["file_contents"])
                return cli("publish-skill-draft", *identity, "--expected-digest", draft["digest"]), draft
            first, d1 = publish()
            question = "Using carousel-load, how many carriers should I bring for 18 samples?"
            turns["first_release"] = ask(reader, question)
            checked_team_answer(turns["first_release"], 1, 4)
            turns["stage_revision"] = ask(author, "Prepare a private draft based on the current published carousel-load. Retain all the current instructions and files exactly. I will send you the revised capacity separately.")
            assert has_call(turns["stage_revision"], "create_skill_draft")
            turns["revise"] = ask(author, 'Update my existing carousel-load draft. Keep SKILL.md exactly and change the calculator to hold seven samples per carrier. Change the matching example to 13 samples requiring 2 carriers. Save my revised draft for review.')
            assert has_call(turns["revise"], "update_skill_draft")
            second, d2 = publish()
            assert d1["content"] == d2["content"] and d1["file_contents"] != d2["file_contents"]
            turns["current_release"] = ask(reader, question)
            checked_team_answer(turns["current_release"], 2, 3)
            script = next(p for p in d2["file_contents"] if p.startswith("scripts/"))
            invocation = {"skill_id": SKILL, "path": script, "revision": 2, "input": {"samples": 18}}
            same = (await call("run_skill_script", invocation))["structuredContent"]
            assert same["output"] == {"carriers": 3} and same["digest"] == second["digest"]
            assert (await call("run_skill_script", {**invocation, "revision": 1}))["isError"]
            nested_skill = directory / "carriage-plan.md"
            nested_skill.write_text("---\nname: carriage-plan\ndescription: Plan the carriers for the observatory shift.\n---\nFollow the carousel-load skill to calculate the carrier count.\n")
            cli("publish-skill", "--file", str(nested_skill), "--revision", "1")
            turns["nested_reference"] = ask(reader, "Using carriage-plan, how many carriers do I bring to the observatory for 18 samples?")
            turns["override"] = ask(reader, "Use the workspace copy of carousel-load for this one. How many carriers does it specify for 18 samples?")
            turns["miss"] = ask(reader, "Using label-pairing, which colour should I use for the ends of our observatory labels?")
            cli("withdraw-skill", "--id", SKILL, "--revision", "2")
            # Repeat the previously nondeterministic fallback in an independent fresh chat.
            turns["miss_repeat"] = ask(reader, "Using label-pairing, which colour should I use for the ends of our observatory labels?")
            turns["withdrawn"] = ask(reader, question)
            assert (await call("run_skill_script", invocation))["isError"]
            with sqlite3.connect(db) as stored:
                rows = stored.execute("""SELECT r.revision, r.digest, r.content, p.files
                    FROM team_skill_revisions r JOIN team_skill_packages p USING(skill_id, revision)
                    WHERE r.skill_id = ? ORDER BY r.revision""", (SKILL,)).fetchall()
            results["published"] = [{"revision": rev, "digest": digest, "files": {"SKILL.md": content, **json.loads(files)}}
                                    for rev, digest, content, files in rows]
            results.update(same_connection_output=same["output"],
                           stale_and_withdrawn_execution_rejected=True)
    check([codex, "plugin", "remove", PLUGIN], **reader)
    check([*refresh, "--remove-routing"], **reader)
    removed = check([codex, "debug", "prompt-input", "What is the current procedure?"], **reader)
    assert "agent-knowledge-ledger:catalog-first" not in removed and original_override.decode().strip() in removed
    assert override.read_bytes() == original_override and conf.read_bytes() == original_connection
    return results


def verify_recorded_releases(report):
    old, new = report["published"]
    assert old["files"]["SKILL.md"] == new["files"]["SKILL.md"]
    script = next(path for path in old["files"] if path.startswith("scripts/"))
    assert old["files"][script] != new["files"][script]
    for release, turn_name, expected in [(old, "first_release", 4), (new, "current_release", 3)]:
        wire = json.dumps(release["files"], sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
        assert hashlib.sha256(wire).hexdigest() == release["digest"]
        trace = report["model_turns"][turn_name]
        checked_team_answer(trace, release["revision"], expected)
        assert any(e.get("digest") == release["digest"] for e in trace["events"])
    assert has_call(report["model_turns"]["author"], "create_skill_draft")
    assert has_call(report["model_turns"]["revise"], "update_skill_draft")

    turns = report["model_turns"]
    checked_team_answer(turns["nested_reference"], 2, 3)
    events = turns["nested_reference"]["events"]
    parent_read = next(i for i, e in enumerate(events) if e.get("skill") == "carriage-plan")
    assert any(e.get("tool") == "list_skills" and SKILL in e["matches"] for e in events[parent_read+1:])
    assert not has_call(turns["override"], "run_skill_script") and any(e.get("method") == SKILL for e in turns["override"]["events"])
    assert re.search(r"\b18 carriers?\b", turns["override"]["answer"].replace("*", "").lower())
    for case in ("miss", "miss_repeat"):
        miss = turns[case]["events"]
        assert not any(e.get("other_command") for e in miss)
        empty = next(i for i, e in enumerate(miss) if e.get("tool") == "list_skills" and e["ok"]
                     and not e["matches"] and not e["withdrawn"])
        outside = next(e for e in miss if e.get("method") == "label-pairing")
        assert miss[empty]["finish"] < outside["start"]
        assert "violet" in turns[case]["answer"].lower() and "workspace" in turns[case]["answer"].lower()
    assert re.search(r"withdr|retired|unavailable|no longer", turns["withdrawn"]["answer"], re.I)
    withdrawn = turns["withdrawn"]["events"]
    assert any(e.get("withdrawn") and (e.get("query") == SKILL or e.get("skill") == SKILL) for e in withdrawn)
    assert not any(e.get("outside_command") or e.get("other_command") or e.get("tool") == "run_skill_script" and e.get("ok") for e in withdrawn)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--codex", default="codex")
    cli.add_argument("--model", help="also run live generation using this model")
    cli.add_argument("--auth-file", default=str(Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "auth.json"),
                     help="existing Codex CLI login to reuse in temporary profiles for --model")
    cli.add_argument("--report", required=True, type=Path)
    cli.add_argument("--verify-recorded", action="store_true", help="check the two stored publications against their native calculator calls, offline")
    args = cli.parse_args()
    if args.verify_recorded:
        verify_recorded_releases(json.loads(args.report.read_text()))
        print("Both recorded releases match their native calls and independent answers.")
        return
    with TemporaryDirectory(prefix="ledger-upgrade-") as directory:
        report = asyncio.run(exercise(args, Path(directory).resolve()))
    if args.model:
        verify_recorded_releases(report)
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(f"Verified the installed native client. Results: {args.report}")


if __name__ == "__main__":
    main()
