"""Safely refresh an enabled Team Knowledge plugin from its existing local marketplace."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import codex_guidance

PLUGIN = "team-knowledge@agent-knowledge-ledger"
# Native reinstall removes the previous cache. Identify the unmodified public
# predecessor before allowing that operation; forks can record their own release.
PACKAGE_DIGESTS = {
    "1.0.0": "d561300126280929800eb85da4c560a6aa7fecd38e0df1b0d7bb0666660215e2",
    "1.1.0": "b4f4eb2e6469dd9e159251f4a27b24a78a18e4f0a6eeab2b6d0d18c5282cb545",
}


def fingerprint(directory):
    digest = hashlib.sha256()
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError(f"Expected a package directory at {directory}")
    for entry in sorted(directory.rglob("*"), key=lambda p: p.relative_to(directory).as_posix()):
        if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
            raise ValueError(f"Keep the current installation and review {entry}")
        if entry.is_dir():
            if not any(entry.iterdir()):
                raise ValueError(f"Keep the current installation and review the empty directory {entry}")
            continue
        digest.update(entry.relative_to(directory).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(entry.read_bytes()).digest())
    return digest.hexdigest()


def setup(codex, install=False, remove_routing=False):
    def native(*args):
        return json.loads(subprocess.check_output([codex, "plugin", *args, "--json"], text=True))

    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    if remove_routing:
        codex_guidance.write(codex_guidance.plan(home, remove=True))
        print("Removed the managed catalog-first instructions from this profile.")
        return
    source = Path(__file__).resolve().parent / "team-knowledge"
    root = source.parents[1]
    expected = fingerprint(source)
    target = json.loads((source / "plugin.json").read_text())["version"]
    if target != "1.1.0" or expected != PACKAGE_DIGESTS.get(target):
        raise ValueError("The selected marketplace differs from the reviewed release. Keep your edits and review the package before distributing a fork.")
    markets = native("marketplace", "list")["marketplaces"]
    market = next((m for m in markets if m["name"] == "agent-knowledge-ledger"), None)
    if not market and install:
        native("marketplace", "add", str(root))
    elif not market or Path(market["root"]).resolve() != root:
        raise ValueError("Run the helper in the checkout registered as this plugin's marketplace, or use --install for a new profile.")
    rows = native("list", "--marketplace", "agent-knowledge-ledger", "--available")
    row = next((p for p in rows["installed"] if p["pluginId"] == PLUGIN), None)
    if (row and not row.get("enabled")) or (not row and not install):
        raise ValueError("This profile has no enabled Team Knowledge installation. Its state was preserved.")
    selected = row or next((p for p in rows["available"] if p["pluginId"] == PLUGIN), {})
    origin = selected.get("source", {})
    if origin.get("source") != "local" or Path(origin["path"]).resolve() != source:
        raise ValueError("The registered marketplace selects a different plugin source. Check the registration.")
    family = home / "plugins" / "cache" / "agent-knowledge-ledger" / "team-knowledge"
    version = row["version"] if row else None
    if version is not None and version not in PACKAGE_DIGESTS:
        raise ValueError(f"Unknown installed version {version!r}. Review it before changing it.")
    cache = family / version if version else None
    if family.is_symlink() or (family.exists() and set(family.iterdir()) != ({cache} if cache else set())):
        raise ValueError(f"Review additional or relocated cache entries at {family} before updating.")
    if cache and fingerprint(cache) != PACKAGE_DIGESTS[version]:
        raise ValueError(f"The installed copy at {cache} differs from its release. Save your edits, reconcile them in your marketplace checkout, and restore the old cached release before retrying.")
    # Preflight the effective instructions before performing a native replacement.
    changes = codex_guidance.plan(home)
    if version != target:
        receipt = native("add", PLUGIN)
        if receipt.get("version") != target or fingerprint(Path(receipt["installedPath"])) != expected:
            raise ValueError("The native installer returned different package bytes. Check the selected marketplace.")
    codex_guidance.write(changes)
    if version == target and not changes:
        print(f"Team Knowledge {target} and its catalog-first instructions are already installed.")
    else:
        print(f"Installed Team Knowledge {target} and its catalog-first instructions. Open a fresh chat on your existing connection.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Set up the Team Knowledge plugin and catalog-first Codex profile instructions.")
    parser.add_argument("--codex", default="codex", help="path to a compatible Codex CLI")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install", action="store_true", help="register this marketplace and install on a new profile")
    mode.add_argument("--remove-routing", action="store_true", help="remove only the unedited managed instructions")
    try:
        args = parser.parse_args()
        setup(args.codex, args.install, args.remove_routing)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
