"""Local operator CLI and an offline walkthrough of a single agent handoff."""

import argparse
import json
import sqlite3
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


def parser():
    cli = argparse.ArgumentParser(description="An evidence ledger for tool-using agents.")
    commands = cli.add_subparsers(dest="operation", required=True)
    commands.add_parser("demo", help="run a scripted, offline shift handoff")
    for name, help_text in [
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
        if name in {"search", "discover", "read", "history", "capture"}:
            cmd.add_argument("--audience", choices=AUDIENCES, default="field")
        if name in {"discover", "search"}:
            cmd.add_argument("--limit", type=int, default=5)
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
        if name == "capture":
            cmd.add_argument("--request-id", required=True)
            cmd.add_argument("--title", required=True)
            cmd.add_argument("--body", required=True)
            cmd.add_argument("--cite", action="append", required=True, help="RECORD_ID@DIGEST; repeat for more evidence")
    return cli


def run(args):
    ledger = Ledger(args.db, getattr(args, "audience", "field"))
    match args.operation:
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
            citations = []
            for value in args.cite:
                record_id, _, digest = value.rpartition("@")
                citations.append({"record_id": record_id, "digest": digest})
            return ledger.capture(args.request_id, args.title, args.body, citations)


def main():
    args = parser().parse_args()
    try:
        if args.operation == "demo":
            walkthrough()
        else:
            print(json.dumps(run(args), ensure_ascii=False, indent=2))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    return 0
