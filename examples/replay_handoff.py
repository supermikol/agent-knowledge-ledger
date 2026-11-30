"""Reconstruct the recorded handoff from the public fixture using the CLI."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "shift-handoff.json"


def replay(db):
    handoff = json.loads(EXAMPLE.read_text(encoding="utf-8"))["handoff"]

    def command(name, *args):
        output = subprocess.check_output(
            [sys.executable, "-m", "knowledge_ledger", name, "--db", str(db), *args],
            cwd=ROOT, text=True,
        )
        return json.loads(output)

    command("seed")
    citations = []
    for reference in handoff["citations"]:
        record = command("read", "--id", reference["record_id"], "--digest", reference["digest"])
        if any(record[key] != value for key, value in reference.items()):
            raise ValueError(f"source revision differs: {reference['record_id']}")
        print(f"Verified {record['record_id']} v{record['revision']} ({record['status']})")
        citations.extend(["--cite", f"{record['record_id']}@{record['digest']}"])

    receipt = command("capture", "--request-id", handoff["request_id"], "--title", handoff["title"],
                      "--body", handoff["body"], *citations)
    saved = command("read", "--id", receipt["record_id"], "--digest", receipt["digest"])
    if any(saved[key] != handoff[key] for key in ("record_id", "digest", "title", "body")):
        raise ValueError("reconstructed handoff differs from the observed handoff")
    print(f"Verified handoff {saved['record_id']}@{saved['digest']}")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        replay(Path(directory) / "handoff.sqlite")
