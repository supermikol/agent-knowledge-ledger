"""Immutable, operator-published team procedures in the same database as the ledger."""

import hashlib
import re

from .store import page_limit

SKILL_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
SCHEMA = """
CREATE TABLE IF NOT EXISTS team_skill_revisions (
    skill_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    audience TEXT NOT NULL,
    description TEXT NOT NULL,
    digest TEXT NOT NULL,
    content TEXT NOT NULL,
    PRIMARY KEY (skill_id, revision)
);
"""
FIELDS = "skill_id, revision, audience, description, digest"


def metadata(text):
    import yaml

    if not isinstance(text, str) or not text.strip() or len(text.encode("utf-8")) > 256_000 or "\0" in text:
        raise ValueError("a skill file must contain up to 256000 bytes of UTF-8 text")
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError("start SKILL.md with YAML frontmatter between --- lines")
    end = lines.index("---", 1)
    if not any(line.strip() for line in lines[end + 1:]):
        raise ValueError("the skill needs instructions after its frontmatter")
    try:
        info = yaml.safe_load("\n".join(lines[1:end]))
    except yaml.YAMLError as error:
        raise ValueError("invalid SKILL.md frontmatter") from error
    if not isinstance(info, dict):
        raise ValueError("frontmatter must define name and description")
    name, description = info.get("name"), info.get("description")
    if not isinstance(name, str) or len(name) > 64 or not SKILL_NAME.fullmatch(name):
        raise ValueError("use a 1–64 character lowercase skill name with words separated by hyphens")
    if not isinstance(description, str) or not description.strip() or len(description) > 1024:
        raise ValueError("provide a description of up to 1024 characters")
    return name, description.strip()


class Catalog:
    def __init__(self, ledger):
        self.ledger = ledger
        with ledger.connection() as db:
            db.execute(SCHEMA)

    def publish(self, text, revision):
        if type(revision) is not int or not 1 <= revision < 2**31:
            raise ValueError("revision must be a positive integer")
        name, description = metadata(text)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        audience = self.ledger.audience
        with self.ledger.transaction(write=True) as db:
            head = db.execute("SELECT revision, audience FROM team_skill_revisions WHERE skill_id=? ORDER BY revision DESC LIMIT 1", (name,)).fetchone()
            if head and head["audience"] != audience:
                raise ValueError("a published skill keeps its original audience")
            prior = db.execute(f"SELECT {FIELDS} FROM team_skill_revisions WHERE skill_id=? AND revision=?", (name, revision)).fetchone()
            if prior:
                if prior["digest"] != digest:
                    raise ValueError("a published skill revision is immutable")
                return dict(prior)
            if revision != (head["revision"] + 1 if head else 1):
                raise ValueError("publish consecutive skill revisions starting at 1")
            db.execute("INSERT INTO team_skill_revisions VALUES (?,?,?,?,?,?)",
                       (name, revision, audience, description, digest, text))
        return {"skill_id": name, "revision": revision, "audience": audience,
                "description": description, "digest": digest}

    def list_skills(self, query="", limit=20, after=""):
        limit = page_limit(limit)
        if not isinstance(query, str) or len(query) > 512 or not isinstance(after, str):
            raise ValueError("supply a short query and an optional last skill ID")
        with self.ledger.transaction() as db:
            rows = db.execute(f"""
                SELECT {FIELDS} FROM team_skill_revisions AS s
                WHERE s.audience IN (?,?) AND s.skill_id>?
                AND s.revision=(SELECT MAX(r.revision) FROM team_skill_revisions AS r WHERE r.skill_id=s.skill_id)
                AND (instr(lower(s.skill_id),lower(?)) OR instr(lower(s.description),lower(?)))
                ORDER BY s.skill_id LIMIT ?
            """, (*self.ledger.visible, after, query, query, limit + 1)).fetchall()
        items = [dict(row) for row in rows[:limit]]
        return {"items": items, "has_more": len(rows) > limit,
                "next_after": items[-1]["skill_id"] if len(rows) > limit else None}

    def read_skill(self, skill_id, revision=None):
        if revision is not None and (type(revision) is not int or not 1 <= revision < 2**31):
            raise ValueError("revision must be a positive integer")
        with self.ledger.transaction() as db:
            head = db.execute("SELECT max(revision) FROM team_skill_revisions WHERE skill_id=? AND audience IN (?,?)",
                              (skill_id, *self.ledger.visible)).fetchone()[0]
            if head is None:
                raise ValueError("skill unavailable")
            row = db.execute("SELECT * FROM team_skill_revisions WHERE skill_id=? AND revision=? AND audience IN (?,?)",
                             (skill_id, revision or head, *self.ledger.visible)).fetchone()
            if row is None:
                raise ValueError("skill revision unavailable")
        return {**dict(row), "current": row["revision"] == head}
