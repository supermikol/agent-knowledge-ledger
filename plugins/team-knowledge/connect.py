"""Configure or start the plugin's single operator-selected MCP connection."""

import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile


def settings_file():
    # MCP hosts pass HOME to the child but may strip XDG_CONFIG_HOME.
    return Path.home() / ".config" / "agent-knowledge-ledger" / "connection.json"


def command_for(config):
    if config["mode"] == "ssh":
        alias = config["alias"]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", alias):
            raise ValueError("use a single SSH host alias")
        return ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                "-o", "ControlPath=none", alias]
    if config["mode"] != "local":
        raise ValueError("unknown connection mode")
    python, db = Path(config["python"]), Path(config["db"])
    if not python.is_absolute() or not python.is_file() or not db.is_absolute() or not db.is_file():
        raise ValueError("the configured local interpreter and database must exist at absolute paths")
    command = [str(python), "-I", "-m", "knowledge_ledger.mcp_server", "--db", str(db),
            "--audience", "field", "--member", config["member"], "--client-label", config["client_label"]]
    if config.get("allow_documents"):
        command.append("--allow-documents")
    if config.get("allow_skill_authoring") is True:
        if not isinstance(config["member"], str) or not config["member"].strip() or config["member"].strip() == "local":
            raise ValueError("draft authoring requires a named local participant")
        command.append("--allow-skill-authoring")
    return command


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choose = parser.add_mutually_exclusive_group()
    choose.add_argument("--local", type=Path, help="select an existing SQLite file for field access")
    choose.add_argument("--ssh", metavar="ALIAS", help="select an operator-provisioned SSH alias")
    choose.add_argument("--enable-local-authoring", action="store_true",
                        help="grant draft authoring to the named participant on the existing local connection")
    parser.add_argument("--member", help="local attribution label")
    parser.add_argument("--client-label", help="local client attribution label")
    parser.add_argument("--allow-documents", action="store_true", help="enable agent-assisted selected document sharing on this local connection")
    parser.add_argument("--allow-skill-authoring", action="store_true", help="allow this named local participant to manage their own skill drafts")
    args = parser.parse_args()
    if args.allow_skill_authoring and (not args.local or not args.member or args.member.strip() in ("", "local")):
        parser.error("--allow-skill-authoring requires --local and an explicit participant label")
    if args.enable_local_authoring and (args.member is not None or args.client_label is not None or args.allow_documents):
        parser.error("--enable-local-authoring uses the existing participant and settings; use it on its own")
    path = settings_file()
    if args.local or args.ssh or args.enable_local_authoring:
        if args.enable_local_authoring:
            if not path.is_file():
                raise ValueError("choose a named local connection first")
            config = json.loads(path.read_text())
            if config.get("mode") != "local":
                raise ValueError("ask the SSH host operator to bind authoring to your key")
            if not config.get("member", "").strip() or config["member"].strip() == "local":
                raise ValueError("configure a named local participant before enabling draft authoring")
            config["allow_skill_authoring"] = True
        elif args.ssh:
            config = {"mode": "ssh", "alias": args.ssh}
        else:
            config = {"mode": "local", "db": str(args.local.absolute()), "python": sys.executable,
                      "member": args.member or "local", "client_label": args.client_label or "codex", "allow_documents": args.allow_documents,
                      "allow_skill_authoring": args.allow_skill_authoring}
        command_for(config)
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as out:
            json.dump(config, out)
        os.replace(out.name, path)
        print(f"Saved the {config['mode']} connection to {path}")
        return
    if not path.is_file():
        raise ValueError("configure the team connection using connect.py --local DATABASE or --ssh ALIAS")
    command = command_for(json.loads(path.read_text()))
    os.execvp(command[0], command)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Team Knowledge: {error}", file=sys.stderr)
        sys.exit(1)
