"""Replay two agents' contributions from their public receipts, without calling a model."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from replay_handoff import command, replay, reproduce

EXAMPLE = Path(__file__).with_name("shift-continuation.json")


def run(directory):
    trace = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    db = directory / "shared.sqlite"

    print("Outgoing operator · the first agent leaves the heavy-rain interval open")
    outgoing = replay(db)
    expected = trace["prior_handoff"]
    if any(outgoing[k] != expected[k] for k in ("record_id", "digest")):
        raise ValueError("the recipient's evidence came from a different first handoff")

    print("\nBetween shifts · the source owner records a new decision")
    decision = trace["operator_source"]
    source_file = directory / "decision.json"
    source_file.write_text(json.dumps([decision]), encoding="utf-8")
    command(db, "apply", "--file", str(source_file))
    current = command(db, "read", "--id", decision["record_id"])
    print(f"  {current['body']}")

    print("\nIncoming shift lead · the second agent recovers the first note and saves an update")
    available = command(db, "discover", "--tag", "handoff")["items"]
    if not any(hit["record_id"] == outgoing["record_id"] and hit["digest"] == outgoing["digest"] for hit in available):
        raise ValueError("the prior contribution is missing from the new session's discovery results")
    incoming = reproduce(db, trace["handoff"])
    decision_pin = {"record_id": current["record_id"], "digest": current["digest"]}
    if incoming["record_id"] == outgoing["record_id"] or decision_pin not in incoming["citations"]:
        raise ValueError("the continuation must be a separate contribution citing the new decision")
    print("\n  " + incoming["body"].strip())
    for note in (outgoing, incoming):
        latest = command(db, "read", "--id", note["record_id"])
        if latest["digest"] != note["digest"]:
            raise ValueError("the shared ledger failed to preserve both contributions")
    print("\nBoth agents' handoffs and their source revisions verified.")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        run(Path(directory))
