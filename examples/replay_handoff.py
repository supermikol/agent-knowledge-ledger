"""Verify a recorded agent handoff using independent CLI processes."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "shift-handoff.json"


def command(db, name, *args):
    output = subprocess.check_output(
        [sys.executable, "-m", "knowledge_ledger", name, "--db", str(db), *args],
        cwd=ROOT, text=True,
    )
    return json.loads(output)


def reproduce(db, handoff):
    citations = []
    for reference in handoff["citations"]:
        record = command(db, "read", "--id", reference["record_id"], "--digest", reference["digest"])
        if any(record[key] != value for key, value in reference.items()):
            raise ValueError(f"source revision differs: {reference['record_id']}")
        print(f"  {record['record_id']} v{record['revision']} ({record['status']})")
        citations.extend(["--cite", f"{record['record_id']}@{record['digest']}"])

    receipt = command(db, "capture", "--request-id", handoff["request_id"], "--title", handoff["title"],
                      "--body", handoff["body"], *citations)
    saved = command(db, "read", "--id", receipt["record_id"], "--digest", receipt["digest"])
    if any(saved[key] != handoff[key] for key in ("record_id", "digest", "title", "body")):
        raise ValueError("reconstructed handoff differs from the observed handoff")
    print(f"  Verified: {saved['title']} ({saved['digest'][:12]}…)")
    return saved


def replay(db):
    command(db, "seed")
    return reproduce(db, json.loads(EXAMPLE.read_text(encoding="utf-8"))["handoff"])


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        replay(Path(directory) / "handoff.sqlite")
