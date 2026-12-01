"""Immutable, operator-published team procedures in the same database as the ledger."""

import hashlib
import json
import re
import secrets

from .store import encoded, page_limit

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
CREATE TABLE IF NOT EXISTS team_skill_packages (
    skill_id TEXT NOT NULL, revision INTEGER NOT NULL, files TEXT NOT NULL,
    member TEXT NOT NULL, draft_digest TEXT NOT NULL UNIQUE,
    PRIMARY KEY (skill_id, revision),
    FOREIGN KEY (skill_id, revision) REFERENCES team_skill_revisions
);
CREATE TABLE IF NOT EXISTS team_skill_drafts (
    skill_id TEXT NOT NULL, audience TEXT NOT NULL, member TEXT NOT NULL,
    base_revision INTEGER NOT NULL, description TEXT NOT NULL, digest TEXT NOT NULL,
    content TEXT NOT NULL, files TEXT NOT NULL,
    PRIMARY KEY (audience, member, skill_id)
);
CREATE TABLE IF NOT EXISTS team_skill_withdrawals (
    skill_id TEXT PRIMARY KEY, revision INTEGER NOT NULL,
    FOREIGN KEY (skill_id, revision) REFERENCES team_skill_revisions
);
CREATE TABLE IF NOT EXISTS team_skill_discards (
    digest TEXT PRIMARY KEY, skill_id TEXT NOT NULL, audience TEXT NOT NULL, member TEXT NOT NULL
);
CREATE VIEW IF NOT EXISTS team_skill_heads AS
    SELECT s.*, w.skill_id IS NOT NULL AS withdrawn FROM team_skill_revisions s
    LEFT JOIN team_skill_withdrawals w USING(skill_id)
    WHERE s.revision=(SELECT MAX(r.revision) FROM team_skill_revisions r WHERE r.skill_id=s.skill_id);
"""
FIELDS = "skill_id, revision, audience, description, digest"
UNSPECIFIED = object()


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


def verify_revision(revision, minimum=1):
    if type(revision) is not int or not minimum <= revision < 2**31:
        raise ValueError(f"revision must be an integer from {minimum} to {2**31 - 1}")


def digest_of(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def package_digest(text, files):
    # Existing citations pin SHA-256 of the original SKILL.md bytes. Companions
    # use an unambiguous encoding covering every relative path and its contents.
    if not files:
        return digest_of(text)
    return digest_of(encoded({"SKILL.md": text, **files}))


def manifest(text, files):
    return [{"path": path, "bytes": len(content.encode()), "sha256": digest_of(content)}
            for path, content in [("SKILL.md", text), *sorted(files.items())]]


class Catalog:
    def __init__(self, ledger):
        self.ledger = ledger
        with ledger.connection() as db:
            db.executescript("BEGIN;\n" + SCHEMA + "\nCOMMIT;")

    @property
    def _owner(self):
        return (self.ledger.audience, self.ledger.member)

    def publish(self, text, revision):
        """The original, operator-only text publication command."""
        verify_revision(revision)
        name, description = metadata(text)
        digest = digest_of(text)
        audience = self.ledger.audience
        with self.ledger.transaction(write=True) as db:
            head = db.execute("SELECT * FROM team_skill_heads WHERE skill_id=?", (name,)).fetchone()
            if head and head["audience"] != audience:
                raise ValueError("a published skill keeps its original audience")
            if head and head["withdrawn"]:
                raise ValueError("skill withdrawn")
            prior = db.execute(f"SELECT {FIELDS} FROM team_skill_revisions WHERE skill_id=? AND revision=?",
                               (name, revision)).fetchone()
            if prior:
                if prior["digest"] != digest:
                    raise ValueError("a published skill revision is immutable")
                return dict(prior)
            if revision != (head["revision"] + 1 if head else 1):
                raise ValueError("publish consecutive skill revisions starting at 1")
            return self._insert_revision(db, name, revision, description, text, digest)

    def _insert_revision(self, db, name, revision, description, text, digest):
        audience = self.ledger.audience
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
                SELECT {FIELDS} FROM team_skill_heads
                WHERE audience IN (?,?) AND NOT withdrawn AND skill_id>?
                AND (instr(lower(skill_id),lower(?)) OR instr(lower(description),lower(?)))
                ORDER BY skill_id LIMIT ?
            """, (*self.ledger.visible, after, query, query, limit + 1)).fetchall()
            # A known withdrawn name is not a catalog miss. Other audiences'
            # private entries must remain indistinguishable from absent names.
            withdrawn = db.execute("""
                SELECT 1 FROM team_skill_heads WHERE audience IN (?,?)
                AND withdrawn AND skill_id=lower(?)
            """, (*self.ledger.visible, query)).fetchone()
        items = [dict(row) for row in rows[:limit]]
        return {"items": items, "has_more": len(rows) > limit, "exact_withdrawn": bool(withdrawn),
                "next_after": items[-1]["skill_id"] if len(rows) > limit else None}

    def _visible_head(self, db, skill_id, revision, require_current):
        if revision is not None:
            verify_revision(revision)
        head = db.execute("SELECT revision, withdrawn FROM team_skill_heads WHERE skill_id=? AND audience IN (?,?)",
                          (skill_id, *self.ledger.visible)).fetchone()
        if head is None:
            raise ValueError("skill unavailable")
        if head["withdrawn"]:
            raise ValueError("skill withdrawn")
        if require_current and revision != head["revision"]:
            raise ValueError("stale skill revision; read the current published skill")

        return head["revision"]

    def _visible_revision(self, db, skill_id, revision=None, *, require_current=False):
        head = self._visible_head(db, skill_id, revision, require_current)
        row = db.execute("""
            SELECT r.*, p.files FROM team_skill_revisions r
            LEFT JOIN team_skill_packages p USING(skill_id, revision) WHERE r.skill_id=? AND r.revision=?
        """, (skill_id, revision or head)).fetchone()
        if row is None:
            raise ValueError("skill revision unavailable")
        result = dict(row)
        files = json.loads(result.pop("files") or "{}")
        return {**result, "current": row["revision"] == head}, files

    def read_skill(self, skill_id, revision=None):
        with self.ledger.transaction() as db:
            data, files = self._visible_revision(db, skill_id, revision)
        return {**data, "files": manifest(data["content"], files)}

    def read_file(self, skill_id, revision, path, offset=0, limit=8000):
        verify_revision(revision)
        with self.ledger.transaction() as db:
            data, files = self._visible_revision(db, skill_id, revision)
        identity = {"skill_id": skill_id, "revision": revision, "digest": data["digest"]}
        return {**identity, **self._file_page(data["content"], files, path, offset, limit)}

    @staticmethod
    def _file_page(text, files, path, offset, limit):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 16000:
            raise ValueError("supply a nonnegative character offset and a limit of 1 to 16000 characters")
        content = text if path == "SKILL.md" else files.get(path)
        if content is None:
            raise ValueError("file unavailable in this revision")
        if offset > len(content):
            raise ValueError("offset is past the end of the file")
        return {"path": path, "sha256": digest_of(content), "offset": offset, "content": content[offset:offset + limit],
                "next_offset": offset + limit if offset + limit < len(content) else None}

    def run_script(self, skill_id, revision, path, input):
        from .calculators import run_calculator

        verify_revision(revision)
        with self.ledger.transaction() as db:
            data, files = self._visible_revision(db, skill_id, revision, require_current=True)
        if path not in files or not path.startswith("scripts/") or not path.endswith(".js"):
            raise ValueError("calculator unavailable in this revision")
        output = run_calculator(files[path], input)
        # Publication and withdrawal can proceed during execution. Reauthorize
        # the result against a fresh SQLite snapshot before returning it.
        with self.ledger.transaction() as db:
            self._visible_head(db, skill_id, revision, require_current=True)
        return {"skill_id": skill_id, "revision": revision, "digest": data["digest"],
                "path": path, "output": output}

    def _draft(self, db, skill_id, expected_digest=UNSPECIFIED):
        row = db.execute("SELECT * FROM team_skill_drafts WHERE audience=? AND member=? AND skill_id=?",
                         (*self._owner, skill_id)).fetchone()
        if row is None:
            raise ValueError("owned draft unavailable")
        if expected_digest is not UNSPECIFIED and row["digest"] != expected_digest:
            raise ValueError("stale draft digest; read the owned draft again")
        return row

    @staticmethod
    def _readable_draft(db, row):
        if row["base_revision"] and db.execute("SELECT 1 FROM team_skill_withdrawals WHERE skill_id=?",
                                               (row["skill_id"],)).fetchone():
            raise ValueError("skill withdrawn")

    def list_drafts(self, limit=20, after=""):
        limit = page_limit(limit)
        with self.ledger.transaction() as db:
            rows = db.execute("""
                SELECT skill_id, audience, member, base_revision, description, digest FROM team_skill_drafts d
                WHERE audience=? AND member=? AND skill_id>? AND
                (base_revision=0 OR NOT EXISTS (SELECT 1 FROM team_skill_withdrawals w WHERE w.skill_id=d.skill_id))
                ORDER BY skill_id LIMIT ?
            """, (*self._owner, after, limit + 1)).fetchall()
        items = [dict(row) for row in rows[:limit]]
        return {"items": items, "has_more": len(rows) > limit,
                "next_after": items[-1]["skill_id"] if len(rows) > limit else None}

    @staticmethod
    def _draft_result(row, *, instructions=False, include_files=False):
        data = dict(row)
        files = json.loads(data.pop("files"))
        text = data.pop("content")
        data.update(files=manifest(text, files), content_digest=package_digest(text, files))
        if instructions:
            data["content"] = text
        if include_files:
            data["file_contents"] = files
        return data

    def read_draft(self, skill_id, include_files=False):
        with self.ledger.transaction() as db:
            row = self._draft(db, skill_id)
            self._readable_draft(db, row)
        return self._draft_result(row, instructions=True, include_files=include_files)

    def read_draft_file(self, skill_id, expected_digest, path, offset=0, limit=4096):
        with self.ledger.transaction() as db:
            row = self._draft(db, skill_id, expected_digest)
            self._readable_draft(db, row)
        page = self._file_page(row["content"], json.loads(row["files"]), path, offset, limit)
        return {"skill_id": skill_id, "digest": row["digest"], **page}

    def _check_base(self, db, name, base, *, publish=False):
        head = db.execute("SELECT revision, audience, withdrawn FROM team_skill_heads WHERE skill_id=?", (name,)).fetchone()
        if head and head["audience"] == self.ledger.audience:
            if head["withdrawn"]:
                raise ValueError("skill withdrawn")
            if head["revision"] == base:
                return
        elif base == 0 and (not publish or head is None):
            # A private draft for an unused name is permissible even when an
            # invisible publication happens to have the same name. The trusted
            # operator resolves any collision at publication.
            return
        raise ValueError("base revision unavailable or stale; check the current skill")

    def create_draft(self, text=None, files=None, base_revision=0, *, skill_id=None):
        from .calculators import validate_bundle

        verify_revision(base_revision, minimum=0)
        if text is None:
            if not base_revision or not isinstance(skill_id, str) or len(skill_id) > 64 or not SKILL_NAME.fullmatch(skill_id):
                raise ValueError("supply SKILL.md or the skill ID and positive base revision to inherit it")
            name = skill_id
        else:
            name, description = metadata(text)
            if skill_id is not None and name != skill_id:
                raise ValueError("supply the same skill ID as the name in SKILL.md")
        with self.ledger.transaction() as db:
            self._check_base(db, name, base_revision)
            if base_revision and (text is None or files is None):
                base, companions = self._visible_revision(db, name, base_revision)
                if text is None:
                    text, description = base["content"], base["description"]
                if files is None:
                    files = companions
        if files is None:
            files = {}
        validate_bundle(text, files)
        file_json = encoded(files)
        with self.ledger.transaction(write=True) as db:
            self._check_base(db, name, base_revision)
            existing = db.execute("SELECT * FROM team_skill_drafts WHERE audience=? AND member=? AND skill_id=?",
                                  (*self._owner, name)).fetchone()
            if existing:
                if (existing["base_revision"], existing["content"], existing["files"]) != (base_revision, text, file_json):
                    raise ValueError("owned draft already exists; read and update it")
                return self._draft_result(existing)
            db.execute("INSERT INTO team_skill_drafts VALUES (?,?,?,?,?,?,?,?)",
                       (name, *self._owner, base_revision, description, secrets.token_hex(32), text, file_json))
            return self._draft_result(self._draft(db, name))

    def update_draft(self, skill_id, expected_digest, text=None, files=None, file_changes=None):
        from .calculators import validate_bundle

        with self.ledger.transaction() as db:
            row = self._draft(db, skill_id, expected_digest)
            self._check_base(db, skill_id, row["base_revision"])
        text = row["content"] if text is None else text
        if file_changes is not None:
            if files is not None or not isinstance(file_changes, dict) or len(file_changes) > 48:
                raise ValueError("provide a full files map or up to 48 path changes, separately")
            files = json.loads(row["files"])
            for path, content in file_changes.items():
                if content is None:
                    if path not in files:
                        raise ValueError("cannot remove a path absent from the draft")
                    del files[path]
                else:
                    files[path] = content
        elif files is None:
            files = json.loads(row["files"])
        name, description = metadata(text)
        if name != skill_id:
            raise ValueError("keep the existing skill name when editing a draft")
        validate_bundle(text, files)
        file_json = encoded(files)
        with self.ledger.transaction(write=True) as db:
            row = self._draft(db, skill_id, expected_digest)
            self._check_base(db, skill_id, row["base_revision"])
            if (text, file_json) != (row["content"], row["files"]):
                # New random token even if the author edits back to older bytes,
                # or recreates a discarded draft from the same published base.
                db.execute("""
                    UPDATE team_skill_drafts SET description=?, digest=?, content=?, files=?
                    WHERE audience=? AND member=? AND skill_id=?
                """, (description, secrets.token_hex(32), text, file_json, *self._owner, skill_id))
            return self._draft_result(self._draft(db, skill_id))

    def discard_draft(self, skill_id, expected_digest):
        with self.ledger.transaction(write=True) as db:
            receipt = db.execute("SELECT 1 FROM team_skill_discards WHERE digest=? AND skill_id=? AND audience=? AND member=?",
                                 (expected_digest, skill_id, *self._owner)).fetchone()
            if not receipt:
                self._draft(db, skill_id, expected_digest)
                db.execute("INSERT INTO team_skill_discards VALUES (?,?,?,?)", (expected_digest, skill_id, *self._owner))
                db.execute("DELETE FROM team_skill_drafts WHERE audience=? AND member=? AND skill_id=?",
                           (*self._owner, skill_id))
        return {"skill_id": skill_id, "digest": expected_digest, "discarded": True}

    def publish_draft(self, skill_id, expected_digest):
        with self.ledger.transaction(write=True) as db:
            receipt = db.execute("""
                SELECT r.skill_id, r.revision, r.audience, r.description, r.digest FROM team_skill_revisions r
                JOIN team_skill_packages p USING(skill_id, revision)
                WHERE r.skill_id=? AND r.audience=? AND p.member=? AND p.draft_digest=?
            """, (skill_id, *self._owner, expected_digest)).fetchone()
            if receipt:
                self._visible_revision(db, skill_id, receipt["revision"])
                return dict(receipt)
            row = self._draft(db, skill_id, expected_digest)
            self._check_base(db, skill_id, row["base_revision"], publish=True)
            revision = row["base_revision"] + 1
            verify_revision(revision)
            digest = package_digest(row["content"], json.loads(row["files"]))
            result = self._insert_revision(db, skill_id, revision, row["description"], row["content"], digest)
            db.execute("INSERT INTO team_skill_packages VALUES (?,?,?,?,?)",
                       (skill_id, revision, row["files"], self.ledger.member, expected_digest))
            db.execute("DELETE FROM team_skill_drafts WHERE audience=? AND member=? AND skill_id=?",
                       (*self._owner, skill_id))
        return result

    def withdraw(self, skill_id, revision):
        verify_revision(revision)
        with self.ledger.transaction(write=True) as db:
            row = db.execute("SELECT revision FROM team_skill_heads WHERE skill_id=? AND audience=?",
                             (skill_id, self.ledger.audience)).fetchone()
            if row is None:
                raise ValueError("skill unavailable")
            if row["revision"] != revision:
                raise ValueError("stale withdrawal; read the current published revision")
            db.execute("INSERT OR IGNORE INTO team_skill_withdrawals VALUES (?,?)", (skill_id, revision))
        return {"skill_id": skill_id, "revision": revision, "withdrawn": True}
