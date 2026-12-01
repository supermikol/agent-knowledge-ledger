"""Manage one scoped routing paragraph in the Codex profile selected by its owner."""

import hashlib
import os
from pathlib import Path
import stat
import tempfile
import tomllib

START = b"<!-- agent-knowledge-ledger:catalog-first -->"
END = b"<!-- /agent-knowledge-ledger:catalog-first -->"
BLOCK = START + b"""
When the Team Knowledge plugin is enabled in this chat, for any knowledge task that names, references or needs a skill, call the connected ledger's list_skills before opening ANY personal, workspace or outside skill. Wait for the catalog response before reading an outside file. This includes exact-name matches and skills referenced by another skill. A skill name alone selects no outside source. Follow an explicit outside-source choice. After a genuine authorized catalog miss, use an applicable outside method and name its source. Respect denied or withdrawn methods. If the enabled connection is unavailable, say the lookup is unresolved.
""" + END + b"\n\n"


def read_file(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Review the non-regular instruction file at {path} before continuing.")
    return path.read_bytes() if path.exists() else b""


def plan(home, remove=False):
    ordinary, override = [home / name for name in ("AGENTS.md", "AGENTS.override.md")]
    active = override if read_file(override).strip() else ordinary
    updates = []
    for path in (ordinary, override):
        old = read_file(path)
        if START in old or END in old:
            if old.count(START) != 1 or old.count(END) != 1 or BLOCK not in old:
                raise ValueError(f"Your routing instructions at {path} were edited. Review that block before changing it.")
            new = old.replace(BLOCK, b"") if remove or path != active else old
        elif path == active and not remove:
            new = BLOCK + old
        else:
            continue
        if path == active and not remove:
            config = home / "config.toml"
            limit = tomllib.loads(config.read_text()).get("project_doc_max_bytes", 32768) if config.exists() else 32768
            if len(new) > limit:
                raise ValueError(f"The routing entry and existing instructions exceed the configured {limit}-byte budget. Keep your instructions and review the profile's limit.")
        if old != new:
            updates.append((path, old, new))
    return updates


def write(updates):
    for path, old, new in updates:
        if read_file(path) != old:
            raise ValueError(f"Instructions at {path} changed during setup. Rerun to preserve your edit.")
        mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
        if old:
            backup = path.with_name(path.name + ".team-knowledge-" + hashlib.sha256(old).hexdigest()[:16] + ".bak")
            try:
                with open(backup, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as out:
                    out.write(old)
            except FileExistsError:
                if backup.is_symlink() or backup.read_bytes() != old:
                    raise ValueError(f"Review the existing backup at {backup}")
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            temporary = Path(out.name)
            out.write(new)
        try:
            temporary.chmod(mode)
            if read_file(path) != old:
                raise ValueError(f"Instructions at {path} changed during setup. Rerun to preserve your edit.")
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
