"""Local operator CLI and an offline walkthrough of a single agent handoff."""

import argparse
import json
import sqlite3
import sys
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

from .store import AUDIENCES, Ledger


def fixture():
    path = files("knowledge_ledger").joinpath("data", "observatory.json")
    return json.loads(path.read_text(encoding="utf-8"))


def walkthrough():
    print("What calibration interval should the next observing shift use?\n")
    with TemporaryDirectory() as directory:
        db = Path(directory) / "walkthrough.db"
        ledger = Ledger(db)
        ledger.apply(fixture())
        candidates = ledger.discover("calibration")["items"]
        print("1. Discover the field team's calibration records")
        for candidate in candidates:
            print(f"   {candidate['status']:8}  {candidate['title']}")
        print("\n2. Open the exact revisions and compare their authority")
        records = [ledger.read(item["record_id"], item["digest"]) for item in candidates]
        conclusions = []
        for record in records:
            first_sentence = record["body"].split(". ", 1)[0].rstrip(".") + "."
            conclusions.append(f"{record['status'].title()} — {first_sentence}")
            print(f"   {record['record_id']} v{record['revision']} · {record['source']}")
            print(f"     {first_sentence}")
        print("\n3. Save a handoff and reopen it from another connection")
        saved = ledger.capture("shift-change", "Calibration for the next shift", "\n".join(conclusions),
                               [{"record_id": r["record_id"], "digest": r["digest"]} for r in records])
        reopened = Ledger(db).read(saved["record_id"], saved["digest"])
        print(f"   {reopened['title']} · {reopened['status']} · {len(reopened['citations'])} pinned citations")
        for ref in reopened["citations"]:
            print(f"   {ref['record_id']}@{ref['digest'][:12]}…")
    print("\nThis scripted walkthrough used a temporary database. Use seed to keep a working copy.")


def document_commands(commands):
    docs = commands.add_parser("document", help="add or upload a document to the shared docs base")
    operations = docs.add_subparsers(dest="document_operation", required=True)
    add = operations.add_parser("add", help="share a file or directly entered text")
    add.add_argument("--db", default="ledger.db")
    add.add_argument("--id", required=True, help="Stable document identifier")
    add.add_argument("--title", required=True)
    add.add_argument("--audience", choices=AUDIENCES, default="field")
    add.add_argument("--revision", type=int, default=1)
    add.add_argument("--tag", action="append", default=[])
    add.add_argument("--author", default="")
    add.add_argument("--format", choices=("text", "markdown"), default="text", help="Format of entered text")
    source = add.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path)
    source.add_argument("--text")
    source.add_argument("--stdin", action="store_true")
    browse = operations.add_parser("list", help="browse the visible docs base")
    browse.add_argument("--db", default="ledger.db")
    browse.add_argument("--audience", choices=AUDIENCES, default="field")
    browse.add_argument("--query", default="")
    browse.add_argument("--origin", choices=("upload", "entered"))
    browse.add_argument("--limit", type=int, default=20)
    browse.add_argument("--after", default="")
    download = operations.add_parser("download", help="save the original bytes of a visible uploaded document")
    download.add_argument("--db", default="ledger.db")
    download.add_argument("--audience", choices=AUDIENCES, default="field")
    download.add_argument("--id", required=True)
    download.add_argument("--digest", help="Exact stored revision digest (defaults to current)")
    download.add_argument("--out", required=True, type=Path, help="New output file")
    web = operations.add_parser("serve", help="open a loopback-only document submission form")
    web.add_argument("--db", default="ledger.db")
    web.add_argument("--port", default=0, type=int)


def add_document(args, ledger):
    from .documents import MAX_UPLOAD_BYTES, enter, upload

    fields = dict(record_id=args.id, revision=args.revision, title=args.title, audience=args.audience,
                  tags=args.tag, author=args.author)
    if args.file is not None:
        with args.file.open("rb") as handle:
            data = handle.read(MAX_UPLOAD_BYTES + 1)
        return upload(ledger, filename=args.file.name, data=data, **fields)
    text = sys.stdin.buffer.read(MAX_UPLOAD_BYTES + 1).decode("utf-8") if args.stdin else args.text
    return enter(ledger, text=text, format=args.format, **fields)


def parse_citations(values):
    citations = []
    for value in values:
        record_id, _, digest = value.rpartition("@")
        citations.append({"record_id": record_id, "digest": digest})
    return citations


def parser():
    cli = argparse.ArgumentParser(description="An evidence ledger for tool-using agents.")
    commands = cli.add_subparsers(dest="operation", required=True)
    commands.add_parser("demo", help="run a scripted, offline shift handoff")
    demo = commands.add_parser("team-demo", help="see two independent agent connections use logs, docs and skills")
    demo.add_argument("--json", action="store_true", help="print the receipts as JSON")
    document_commands(commands)
    for name, help_text in [
        ("init", "initialize an empty team database (safe to repeat)"),
        ("log-action", "append attributed progress to a named work log"),
        ("list-actions", "read a named work log"),
        ("publish-skill", "publish an exact SKILL.md revision to the shared catalog"),
        ("list-skills", "find team procedures available to this audience"),
        ("read-skill", "read a published team procedure"),
        ("seed", "load the synthetic observatory"),
        ("apply", "atomically import an array of source revisions"),
        ("withdraw", "hide a source and dependent handoffs"),
        ("search", "rank current visible text"),
        ("discover", "list visible records by an exact tag"),
        ("read", "read the current or an exact historical revision"),
        ("history", "list readable revisions of one record"),
        ("capture", "record a handoff with current citations"),
    ]:
        cmd = commands.add_parser(name, help=help_text)
        cmd.add_argument("--db", default="ledger.db", help="SQLite file (default: ledger.db)")
        if name in {"search", "discover", "read", "history", "capture", "log-action", "list-actions", "publish-skill", "list-skills", "read-skill"}:
            cmd.add_argument("--audience", choices=AUDIENCES, default="field")
        if name in {"discover", "search", "list-skills", "list-actions"}:
            cmd.add_argument("--limit", type=int, default=5)
        if name in {"log-action", "list-actions"}:
            cmd.add_argument("--work", required=True, help="Shared work key, for example night-watch")
        if name == "list-actions":
            cmd.add_argument("--before", help="Use next_before from a previous page")
        if name == "list-skills":
            cmd.add_argument("--query", default="")
            cmd.add_argument("--after", default="")
        if name == "read-skill":
            cmd.add_argument("--id", required=True)
            cmd.add_argument("--revision", type=int)
        if name == "publish-skill":
            cmd.add_argument("--file", required=True, type=Path)
            cmd.add_argument("--revision", required=True, type=int)
        if name == "log-action":
            cmd.add_argument("--member", required=True, help="Participant to attribute this local contribution to")
            cmd.add_argument("--client-label", default="CLI")
        if name == "search":
            cmd.add_argument("--query", required=True)
        if name == "discover":
            cmd.add_argument("--tag", required=True)
        if name in {"withdraw", "read", "history"}:
            cmd.add_argument("--id", required=True)
        if name == "read":
            cmd.add_argument("--digest")
        if name == "apply":
            cmd.add_argument("--file", required=True, type=Path)
        if name in {"capture", "log-action"}:
            cmd.add_argument("--request-id", required=True)
            cmd.add_argument("--title", required=True)
            cmd.add_argument("--body", required=True)
            cmd.add_argument("--cite", action="append", default=[], required=name == "capture", help="RECORD_ID@DIGEST; repeat for more evidence")
    return cli


def run(args):
    from .catalog import Catalog
    ledger = Ledger(args.db, getattr(args, "audience", "field"), member=getattr(args, "member", "local"),
                    client_label=getattr(args, "client_label", "CLI"))
    match args.operation:
        case "init":
            return {"initialized": True}
        case "document" if args.document_operation == "download":
            from .documents import original_bytes
            info, content = original_bytes(ledger, args.id, args.digest)
            # Open only after the full source has been read and independently verified.
            output = args.out.open("xb")
            try:
                with output:
                    output.write(content)
            except OSError:
                args.out.unlink(missing_ok=True)
                raise
            return {"record_id": info["record_id"], "digest": info["digest"], "size_bytes": len(content)}
        case "document" if args.document_operation == "list":
            from .documents import list_documents
            return list_documents(ledger, args.query, args.origin, args.limit, args.after)
        case "document":
            return add_document(args, ledger)
        case "log-action":
            return ledger.log_action(args.work, args.request_id, args.title, args.body, parse_citations(args.cite))
        case "list-actions":
            return ledger.list_actions(args.work, args.limit, args.before)
        case "publish-skill":
            with args.file.open("rb") as stream:
                text = stream.read(256_001).decode("utf-8")
            return Catalog(ledger).publish(text, args.revision)
        case "list-skills":
            return Catalog(ledger).list_skills(args.query, args.limit, args.after)
        case "read-skill":
            return Catalog(ledger).read_skill(args.id, args.revision)
        case "seed":
            return ledger.apply(fixture())
        case "apply":
            return ledger.apply(json.loads(args.file.read_text(encoding="utf-8")))
        case "withdraw":
            return ledger.withdraw(args.id)
        case "search":
            return ledger.search(args.query, args.limit)
        case "discover":
            return ledger.discover(args.tag, args.limit)
        case "read":
            return ledger.read(args.id, args.digest)
        case "history":
            return ledger.history(args.id)
        case "capture":
            return ledger.capture(args.request_id, args.title, args.body, parse_citations(args.cite))


def main():
    args = parser().parse_args()
    try:
        if args.operation == "team-demo":
            from .team_demo import run_demo
            run_demo(args.json)
        elif args.operation == "document" and args.document_operation == "serve":
            from .documents import serve
            serve(args.db, args.port)
        elif args.operation == "demo":
            walkthrough()
        else:
            print(json.dumps(run(args), ensure_ascii=False, indent=2))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    return 0
