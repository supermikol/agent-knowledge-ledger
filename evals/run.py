"""Exercise public commands in fresh processes against one disposable SQLite file."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import platform
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def source_fingerprint():
    paths = {Path(__file__).resolve(), ROOT / "pyproject.toml"}
    package = ROOT / "knowledge_ledger"
    for pattern in ("*.py", "*.json"):
        paths.update(package.rglob(pattern))
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def evaluate(db, cases):
    def call(command, *options, audience=None, reject=False):
        args = [sys.executable, "-m", "knowledge_ledger", command, "--db", str(db), *options]
        if audience:
            args.extend(["--audience", audience])
        result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=20)
        check((result.returncode != 0) == reject,
              f"{command}: unexpected exit {result.returncode}: {result.stdout} {result.stderr}")
        payload = json.loads(result.stdout)
        if reject:
            check(bool(payload.get("error")), f"{command}: missing structured rejection: {payload}")
        return payload

    def ids(page):
        return [item["record_id"] for item in page["items"]]

    def page(command, flag, term, limit=10, audience="field"):
        return call(command, flag, term, "--limit", str(limit), audience=audience)

    def pin(record, digest=None):
        options = ["--digest", digest] if digest else []
        return call("read", "--id", record, *options)

    def save(key, body, citation, *, reject=False):
        return call("capture", "--request-id", key, "--title", "Morning field handoff",
                    "--body", body, "--cite", citation, reject=reject)

    call("seed")
    matches = page("search", "--query", "cadence")
    index = page("discover", "--tag", "calibration")
    hits = set(ids(matches)) | set(ids(index))
    expected = {"cadence-rule": ("adopted", 45), "frost-exception": ("adopted", 15),
                "cadence-proposal": ("draft", 60)}
    check(set(expected) <= hits, "topic lookup lost the decision, exception or proposal")
    facts = {}
    for key, (status, interval) in expected.items():
        pointer = next(row for row in matches["items"] + index["items"] if row["record_id"] == key)
        exact = pin(key, pointer["digest"])
        check(exact["digest"] == pointer["digest"] and exact["record_id"] == key,
              "exact read changed the citation identity")
        check(exact["status"] == status and f"{interval} minutes" in exact["body"],
              f"{key}: wrong authority or interval")
        facts[key] = {"status": exact["status"], "interval_minutes": interval, "digest": exact["digest"]}
    cases["authority_and_exception"] = facts

    limited = page("search", "--query", "cadence", limit=1)
    check(len(limited["items"]) == 1 and limited["has_more"] is True, "lost page bound")
    no_match = page("search", "--query", "magnetopauses")
    check(no_match["items"] == [] and no_match["has_more"] is False, "unsupported query returned a hit")
    cases["retrieval_bounds"] = {"top": ids(limited), "more": limited["has_more"], "unknown": ids(no_match)}

    restricted = call("read", "--id", "receiver-notes", audience="review")
    field_error = call("read", "--id", "receiver-notes", audience="field", reject=True)["error"]
    missing_error = call("read", "--id", "missing-record", audience="field", reject=True)["error"]
    check(field_error == missing_error, "a denied read exposed record existence")
    call("history", "--id", "receiver-notes", audience="field", reject=True)
    check(call("history", "--id", "receiver-notes", audience="review")["items"],
          "review history control was empty")
    review_index = page("discover", "--tag", "calibration", audience="review")
    check("receiver-notes" in ids(review_index) and "receiver-notes" not in ids(index),
          "tag discovery failed to isolate audiences")
    review_first = page("search", "--query", "comparison", limit=1, audience="review")
    field_first = page("search", "--query", "comparison", limit=1)
    check(ids(review_first) == ["receiver-notes"], "restricted hit did not exercise the rank cutoff")
    check(ids(field_first) == ["cadence-proposal"], "restricted match displaced the first visible hit")
    check(field_first["has_more"] is False, "result bounds counted a hidden match")
    for response in (matches, index, field_first):
        visible = json.dumps(response)
        check("receiver-notes" not in visible and restricted["title"] not in visible,
              "field response exposed restricted metadata")
    cases["audience_isolation"] = {"field_tag_hits": ids(index), "review_tag_hits": ids(review_index),
                                  "field_first": ids(field_first), "review_first": ids(review_first),
                                  "read_denied": True}

    key = "cadence-rule"
    current = facts[key]["digest"]
    versions = call("history", "--id", key)["items"]
    check([item["revision"] for item in versions] == [2, 1], "missing or reordered source revisions")
    old = versions[-1]["digest"]
    check(old != current and versions[0]["digest"] == current, "revision pointers do not distinguish revisions")
    previous = pin(key, old)
    check(previous["digest"] == old and "30 minutes" in previous["body"], "historical citation returned the wrong version")
    cases["pinned_history"] = {"previous": old, "current": current, "revisions": len(versions)}

    body = "Use a 45-minute interval under clear skies."
    denied_stale = save("field-morning", body, f"{key}@{old}", reject=True)
    denied_hidden = save("field-morning", body, f"receiver-notes@{restricted['digest']}", reject=True)
    citation = f"{key}@{current}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(save, "field-morning", body, citation) for _ in range(2)]
        saved, replay = [attempt.result() for attempt in attempts]
    check((saved["record_id"], saved["digest"]) == (replay["record_id"], replay["digest"]),
          "retry produced a different handoff")
    save("field-morning", "Discard the calibration interval.", citation, reject=True)
    handoff = pin(saved["record_id"])
    check(handoff["body"] == body and handoff["status"] == "recorded", "persistent handoff body or status changed")
    pins = {(item["record_id"], item["digest"]) for item in handoff["citations"]}
    check(pins == {(key, current)}, "persistent handoff lost its evidence")
    receipts = page("search", "--query", "handoff")
    check(ids(receipts) == [saved["record_id"]], "retry duplicated the handoff or it was lost from search")
    cases["durable_capture"] = {"record_id": handoff["record_id"], "digest": handoff["digest"],
                                "cited_record": citation, "stale_rejection": denied_stale["error"],
                                "hidden_rejection": denied_hidden["error"]}

    fixture = db.parent / "new-records.json"

    def apply(rows, *, reject=False):
        fixture.write_text(json.dumps(rows), encoding="utf-8")
        return call("apply", "--file", str(fixture), reject=reject)

    alignment = {"record_id": "grid-alignment", "revision": 1, "audience": "field",
                 "kind": "decision", "status": "adopted", "title": "Grid alignment",
                 "source": "Array alignment book, entry 03", "tags": ["alignment"],
                 "body": "Align the test grid with the east reference marker."}
    changed = dict(alignment, record_id=key, revision=2)
    apply([alignment, changed], reject=True)
    call("read", "--id", "grid-alignment", reject=True)
    check(pin(key)["digest"] == current, "partial import changed an existing revision")
    updated = dict(alignment, revision=2, body="Align the test grid with the north reference marker.")
    apply([alignment, updated])
    apply([alignment, updated])
    imported = pin("grid-alignment")
    check(imported["revision"] == 2 and imported["body"] == updated["body"],
          "fork's current revision was not imported")
    imported_versions = call("history", "--id", "grid-alignment")["items"]
    check([row["revision"] for row in imported_versions] == [2, 1], "replaying import changed history")
    cases["atomic_import"] = {"record_id": imported["record_id"], "digest": imported["digest"],
                              "revisions_after_replay": len(imported_versions)}

    call("withdraw", "--id", key)
    call("seed")
    for record in (key, saved["record_id"]):
        error = call("read", "--id", record, reject=True)["error"]
        check(error == missing_error, "withdrawal or seed replay exposed source or dependent handoff")
        call("history", "--id", record, reject=True)
    after = page("discover", "--tag", "calibration")
    check("frost-exception" in ids(after) and key not in ids(after),
          "withdrawal hid unrelated evidence or left the source in the index")
    check(saved["record_id"] not in ids(page("search", "--query", "handoff")),
          "withdrawn evidence remained discoverable through the handoff")
    cases["withdrawal_after_reseed"] = {"unavailable": [key, saved["record_id"]], "visible": ids(after)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="write the outcome and evidence identifiers as JSON")
    args = parser.parse_args()
    report = {"source_sha256": source_fingerprint(), "python": platform.python_version(),
              "sqlite": sqlite3.sqlite_version, "cases": {}}
    with tempfile.TemporaryDirectory() as directory:
        try:
            evaluate(Path(directory) / "eval.sqlite3", report["cases"])
        except (AssertionError, KeyError, ValueError, subprocess.SubprocessError) as error:
            report["error"] = str(error)
    output = json.dumps(report, indent=2, sort_keys=True)
    if args.report:
        args.report.write_text(output + "\n", encoding="utf-8")
    print(output)
    return int("error" in report)


if __name__ == "__main__":
    sys.exit(main())
