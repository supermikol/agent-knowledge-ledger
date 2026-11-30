"""SQLite owns revision identity, visibility, and the write receipt for a handoff."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

AUDIENCES = ("field", "review")
INDEX = {"field": "text_field", "review": "text_review"}
KINDS = {
    "decision": {"adopted"},
    "exception": {"adopted"},
    "observation": {"observed"},
    "proposal": {"draft"},
}
ID = re.compile(r"[a-z][a-z0-9-]{0,79}\Z")
HASH = re.compile(r"[a-f0-9]{64}\Z")
SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    record_id TEXT PRIMARY KEY, audience TEXT NOT NULL, kind TEXT NOT NULL,
    head INTEGER NOT NULL, withdrawn INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS revisions (
    record_id TEXT NOT NULL REFERENCES records, revision INTEGER NOT NULL,
    digest TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY(record_id, revision), UNIQUE(record_id, digest)
);
CREATE TABLE IF NOT EXISTS citations (
    handoff TEXT NOT NULL REFERENCES records, source TEXT NOT NULL, digest TEXT NOT NULL,
    PRIMARY KEY(handoff, source), FOREIGN KEY(source, digest) REFERENCES revisions(record_id, digest)
);
CREATE INDEX IF NOT EXISTS cited_source ON citations(source);
CREATE VIEW IF NOT EXISTS live_heads AS
    SELECT r.record_id, r.audience, r.kind, v.digest, v.payload FROM records r
    JOIN revisions v ON v.record_id=r.record_id AND v.revision=r.head
    WHERE r.withdrawn=0 AND NOT EXISTS (
        SELECT 1 FROM citations c JOIN records s ON s.record_id=c.source
        WHERE c.handoff=r.record_id AND s.withdrawn=1
    );
"""


def encoded(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def checksum(value):
    return hashlib.sha256(encoded(value).encode()).hexdigest()


def bounded(value, label, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or "\0" in value:
        raise ValueError(f"{label} must contain 1 to {maximum} characters")
    return value.strip()


def page_limit(limit):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("limit must be an integer from 1 to 50")
    return limit


def source_record(raw):
    fields = {"record_id", "revision", "audience", "kind", "status", "title", "body", "tags", "source"}
    if not isinstance(raw, dict) or raw.keys() != fields:
        raise ValueError(f"each source revision requires exactly {', '.join(sorted(fields))}")
    item = dict(raw)
    for key, size in [("record_id", 80), ("title", 240), ("source", 400), ("body", 64_000),
                      ("kind", 32), ("status", 32), ("audience", 32)]:
        item[key] = bounded(item[key], key, size)
    if not ID.fullmatch(item["record_id"]) or item["record_id"].startswith("handoff-"):
        raise ValueError("invalid source record ID (handoff- is reserved)")
    if type(item["revision"]) is not int or not 1 <= item["revision"] < 2**31:
        raise ValueError("revision must be a positive 32-bit integer")
    if item["audience"] not in AUDIENCES or item["status"] not in KINDS.get(item["kind"], set()):
        raise ValueError("unsupported audience, kind, or status")
    tags = item["tags"]
    if not isinstance(tags, list) or len(tags) > 24 or not all(isinstance(t, str) and ID.fullmatch(t) for t in tags):
        raise ValueError("tags must be a list of at most 24 lowercase identifiers")
    item["tags"] = sorted(set(tags))
    return item


class Ledger:
    """One trusted local client. The host fixes its audience when it starts."""

    def __init__(self, db: str | Path, audience: str = "field"):
        if audience not in AUDIENCES:
            raise ValueError("unknown audience")
        self.audience = audience
        self.path = str(db)
        with self.connection() as cx:
            cx.executescript(SCHEMA)
            for table in INDEX.values():
                cx.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS {table} USING fts5(record_id UNINDEXED, title, body)")

    @contextmanager
    def connection(self):
        cx = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            cx.row_factory = sqlite3.Row
            cx.execute("PRAGMA foreign_keys=ON")
            yield cx
        finally:
            cx.close()

    @contextmanager
    def transaction(self, *, write=False):
        with self.connection() as cx:
            cx.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            with cx:
                yield cx

    @property
    def visible(self):
        return ("field", self.audience)

    def _head(self, cx, record_id):
        row = cx.execute(
            "SELECT * FROM live_heads WHERE record_id=? AND audience IN (?,?)",
            (record_id, *self.visible),
        ).fetchone()
        if row is None:
            raise ValueError("record unavailable")
        return row

    @staticmethod
    def _write_revision(cx, item):
        rid = item["record_id"]
        digest = checksum(item)
        cx.execute("INSERT INTO revisions VALUES (?,?,?,?)", (rid, item["revision"], digest, encoded(item)))
        cx.execute("UPDATE records SET head=? WHERE record_id=?", (item["revision"], rid))
        for audience, table in INDEX.items():
            if item["audience"] in ("field", audience):
                cx.execute(f"DELETE FROM {table} WHERE record_id=?", (rid,))
                cx.execute(f"INSERT INTO {table} VALUES (?,?,?)", (rid, item["title"], item["body"]))
        return digest

    def apply(self, batch):
        """All revisions in one operator import commit together. Tombstones win on replay."""
        if not isinstance(batch, list) or not 1 <= len(batch) <= 10_000:
            raise ValueError("supply an array of 1 to 10000 source revisions")
        counts = {"inserted": 0, "unchanged": 0, "withdrawn": 0}
        with self.transaction(write=True) as cx:
            for raw in batch:
                item = source_record(raw)
                rid, version = item["record_id"], item["revision"]
                row = cx.execute("SELECT * FROM records WHERE record_id=?", (rid,)).fetchone()
                if row and row["withdrawn"]:
                    counts["withdrawn"] += 1
                    continue
                prior = cx.execute("SELECT digest FROM revisions WHERE record_id=? AND revision=?", (rid, version)).fetchone()
                if prior:
                    if prior["digest"] != checksum(item):
                        raise ValueError("an existing revision is immutable")
                    counts["unchanged"] += 1
                    continue
                if version != (row["head"] + 1 if row else 1):
                    raise ValueError("new revisions must be consecutive, starting at 1")
                if row and (row["audience"], row["kind"]) != (item["audience"], item["kind"]):
                    raise ValueError("audience and kind are fixed for the lifetime of a record")
                if row is None:
                    cx.execute("INSERT INTO records(record_id,audience,kind,head) VALUES (?,?,?,?)",
                               (rid, item["audience"], item["kind"], version))
                self._write_revision(cx, item)
                counts["inserted"] += 1
        return counts

    @staticmethod
    def _present(row):
        return {**json.loads(row["payload"]), "digest": row["digest"]}

    @staticmethod
    def _summary(row):
        item = Ledger._present(row)
        return {key: item[key] for key in ("record_id", "title", "revision", "digest", "kind", "status", "tags", "source")}

    def search(self, query, limit=5):
        """Search current visible titles and bodies. Return ranked leads for exact reading."""
        limit = page_limit(limit)
        tokens = list(dict.fromkeys(re.findall(r"[^\W_]+", bounded(query, "query", 400), re.UNICODE)))
        if not tokens:
            raise ValueError("query must contain a word or number")
        pattern = " OR ".join(f'"{word}"' for word in tokens)
        table = INDEX[self.audience]
        with self.transaction() as cx:
            rows = cx.execute(f"""
                SELECT h.*, snippet({table}, 2, '[', ']', ' … ', 22) AS excerpt
                  FROM {table} JOIN live_heads h ON h.record_id={table}.record_id
                 WHERE {table} MATCH ? AND h.audience IN (?,?)
                 ORDER BY bm25({table}, 0, 3, 1), h.record_id LIMIT ?
            """, (pattern, *self.visible, limit + 1)).fetchall()
        return {"items": [{**self._summary(row), "excerpt": row["excerpt"]} for row in rows[:limit]],
                "has_more": len(rows) > limit}

    def discover(self, tag, limit=5):
        """Match an exact operator-assigned tag independently of full-text rank."""
        limit = page_limit(limit)
        tag = bounded(tag, "tag", 80)
        with self.transaction() as cx:
            rows = cx.execute("""
                SELECT * FROM live_heads h WHERE h.audience IN (?,?)
                AND EXISTS (SELECT 1 FROM json_each(h.payload, '$.tags') WHERE value=?)
                ORDER BY h.record_id LIMIT ?
            """, (*self.visible, tag, limit + 1)).fetchall()
        return {"items": [self._summary(row) for row in rows[:limit]], "has_more": len(rows) > limit}

    def read(self, record_id, digest=None):
        with self.transaction() as cx:
            head = self._head(cx, record_id)
            if digest is None or head["digest"] == digest:
                return {**self._present(head), "current": True}
            row = cx.execute("SELECT * FROM revisions WHERE record_id=? AND digest=?", (record_id, digest)).fetchone()
            if row is None:
                raise ValueError("revision unavailable")
            return {**self._present(row), "current": False}

    def history(self, record_id):
        with self.transaction() as cx:
            current = self._head(cx, record_id)
            rows = cx.execute("SELECT * FROM revisions WHERE record_id=? ORDER BY revision DESC", (record_id,))
            return {"items": [{**self._summary(row), "current": row["digest"] == current["digest"]} for row in rows]}

    def capture(self, request_id, title, body, citations):
        """Write a cited handoff. Only operator-managed sources can supply evidence."""
        request_id = bounded(request_id, "request_id", 200)
        title = bounded(title, "title", 240)
        body = bounded(body, "body", 16_000)
        if not isinstance(citations, list) or not 1 <= len(citations) <= 16:
            raise ValueError("supply between 1 and 16 citations")
        ids = set()
        for ref in citations:
            if not isinstance(ref, dict) or ref.keys() != {"record_id", "digest"}:
                raise ValueError("each citation requires record_id and digest")
            rid, digest = ref["record_id"], ref["digest"]
            if not isinstance(rid, str) or not ID.fullmatch(rid) or not isinstance(digest, str) or not HASH.fullmatch(digest):
                raise ValueError("invalid citation")
            if rid in ids:
                raise ValueError("supply one revision per cited record")
            ids.add(rid)
        refs = sorted(citations, key=lambda ref: ref["record_id"])
        rid = "handoff-" + checksum([self.audience, request_id])[:40]
        item = {"record_id": rid, "revision": 1, "audience": self.audience, "kind": "handoff",
                "status": "recorded", "title": title, "body": body, "tags": ["handoff"],
                "source": "Agent handoff", "citations": refs}
        with self.transaction(write=True) as cx:
            if cx.execute("SELECT 1 FROM records WHERE record_id=?", (rid,)).fetchone():
                head = self._head(cx, rid)
                if head["digest"] != checksum(item):
                    raise ValueError("request ID already bound to different content")
                return self._present(head)
            for ref in refs:
                head = self._head(cx, ref["record_id"])
                if head["kind"] == "handoff":
                    raise ValueError("cite the original source")
                if head["digest"] != ref["digest"]:
                    raise ValueError("cited revision has changed; read the current source")
            cx.execute("INSERT INTO records(record_id,audience,kind,head) VALUES (?,?,?,1)", (rid, self.audience, "handoff"))
            digest = self._write_revision(cx, item)
            cx.executemany("INSERT INTO citations VALUES (?,?,?)", [(rid, r["record_id"], r["digest"]) for r in refs])
            return {**item, "digest": digest}

    def withdraw(self, record_id):
        """Remove a record and dependent handoffs from discovery; retain immutable history on disk."""
        with self.transaction(write=True) as cx:
            if not cx.execute("SELECT 1 FROM records WHERE record_id=?", (record_id,)).fetchone():
                raise ValueError("record unavailable")
            cx.execute("UPDATE records SET withdrawn=1 WHERE record_id=?", (record_id,))
            for table in INDEX.values():
                cx.execute(f"DELETE FROM {table} WHERE record_id=? OR record_id IN (SELECT handoff FROM citations WHERE source=?)",
                           (record_id, record_id))
        return {"record_id": record_id, "withdrawn": True}
