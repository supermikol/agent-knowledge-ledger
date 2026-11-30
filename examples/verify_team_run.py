"""Verify the recorded team exercise against the published fixtures, offline."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "knowledge_ledger" / "data" / "team"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def record_digest(record):
    data = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return digest(data.encode("utf-8"))


def verify(receipt):
    documents = {}
    for evidence in receipt["documents"]:
        record = evidence["record"]
        data = (FIXTURES / evidence["fixture"]).read_bytes()
        require(record_digest(record) == evidence["digest"], "Document revision digest mismatch")
        require(digest(data) == record["document"]["sha256"], "Document input bytes changed")
        # The recorded runs predate the fix that preserves the final newline.
        require(record["body"] + "\n" == data.decode("utf-8"), "Recorded document text changed")
        documents[record["record_id"]] = evidence["digest"]
    origins = [d["record"]["document"]["origin"] for d in receipt["documents"]]
    require(origins == ["upload", "entered"], "Expected the uploaded guide followed by the entered note")

    actions = []
    scenarios = [(0, "outgoing-operator", receipt["sessions"]["outgoing"]),
                 (1, "incoming-lead", receipt["sessions"]["incoming"]),
                 (1, "incoming-lead", receipt["alternative_receiver"])]
    for index, expected_member, session in scenarios:
        action = session["action"]["record"]
        calls = session["tool_calls"]
        skill = receipt["skills"][index]
        original = (FIXTURES / skill["fixture"]).read_bytes()
        require(digest(original) == skill["digest"], "Published skill file changed")
        require(skill["name"] == "shift-briefing" and skill["revision"] == index + 1, "Unexpected skill revision")
        require(any(c["tool"] == "read_skill" and c.get("digest") == skill["digest"] for c in calls),
                "Missing recorded read of the expected skill")
        require(record_digest(action) == session["action"]["digest"], "Action digest mismatch")
        require(action["member"] == expected_member and action["work"] == receipt["scenario"],
                "Unexpected participant or project")
        completed = [c for c in calls if c["tool"] == "log_action" and c.get("digest") == session["action"]["digest"]]
        require(len(completed) == 1, "Missing or repeated action receipt")
        for ref in action["citations"]:
            require(documents.get(ref["record_id"]) == ref["digest"], "Citation points to an unknown revision")
            require(any(c["tool"] == "read" and c.get("digest") == ref["digest"] for c in calls),
                    "Missing source read for a cited revision")
        expected_pins = {d["digest"] for d in receipt["documents"][:index + 1]}
        require({r["digest"] for r in action["citations"]} == expected_pins,
                "The action does not cite all documents used in this handoff")
        actions.append(action["record_id"])
    require(len(set(actions)) == 3, "Expected independent contributions from all three sessions")
    for session in (receipt["sessions"]["incoming"], receipt["alternative_receiver"]):
        require(any(c["tool"] == "list_actions" and actions[0] in c["returned"] for c in session["tool_calls"]),
                "Incoming client did not retrieve the preceding action")
    print("Verified two skill versions, both document origins and all three sessions’ cited actions.")


def verify_exact_reads(receipt, earlier):
    """Compare new citations with complete fixture bytes, including the trailing newline."""
    documents = {}
    for entry in receipt["document_revisions"]:
        original = next(d for d in earlier["documents"] if d["fixture"] == entry["fixture"])
        text = (FIXTURES / entry["fixture"]).read_bytes().decode("utf-8")
        record = {**original["record"], "body": text}
        require(record_digest(record) == entry["digest"], "Exact document revision mismatch")
        documents[record["record_id"]] = entry["digest"]

    earlier_action = None
    for index, (key, member) in enumerate([("outgoing", "outgoing-operator"), ("incoming", "incoming-lead")]):
        run = receipt["sessions"][key]
        note = run["action"]
        record = note["record"]
        require(record_digest(record) == note["digest"], "Current action digest mismatch")
        require(record["member"] == member and record["client"] == "Codex" and record["work"] == receipt["scenario"],
                "Current action attribution mismatch")
        skill = earlier["skills"][index]
        require(run["skill_read"] == {"skill": skill["name"], "revision": skill["revision"], "digest": skill["digest"]},
                "Current run loaded a different skill revision")
        expected = {d["digest"] for d in receipt["document_revisions"][:index + 1]}
        require({r["digest"] for r in record["citations"]} == expected, "Current action missing expected citations")
        for ref in record["citations"]:
            require(documents[ref["record_id"]] == ref["digest"] and ref["digest"] in run["opened_revisions"],
                    "Current action cites a revision the client did not open")
        require([w["digest"] for w in run["writes"] if w["status"] == "saved"] == [note["digest"]],
                "Current action missing a successful write")
        if earlier_action is not None:
            require(record["record_id"] != earlier_action and any(earlier_action in rows for rows in run["log_reads"]),
                    "Current recipient did not retrieve the separate outgoing action")
        earlier_action = record["record_id"]
    print("Verified the fresh two-agent run against both byte-exact document bodies.")


if __name__ == "__main__":
    historical = json.loads((ROOT / "examples" / "team-run.json").read_text(encoding="utf-8"))
    verify(historical)
    current = json.loads((ROOT / "examples" / "team-exact-read-run.json").read_text(encoding="utf-8"))
    verify_exact_reads(current, historical)
