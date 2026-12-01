"""Local operator entry points. Network clients get the separately scoped MCP tools."""

import json
from pathlib import Path

from .catalog import Catalog
from .store import AUDIENCES


def skill_commands(commands):
    def command(name, help_text, *, identity=False, owner=False, token=False, path=False):
        cmd = commands.add_parser(name, help=help_text)
        cmd.set_defaults(skill_command=True)
        cmd.add_argument("--db", default="ledger.db", help="SQLite file")
        cmd.add_argument("--audience", choices=AUDIENCES, default="field")
        if identity:
            cmd.add_argument("--id", required=True, help="Skill name from SKILL.md")
        if owner:
            cmd.add_argument("--member", required=True, help="Member who owns the draft in this audience")
        if token:
            cmd.add_argument("--expected-digest", required=True, help="Current draft edit token")
        if path:
            cmd.add_argument("--path", required=True, help="Exact relative path from the manifest")
        return cmd

    def page(cmd):
        cmd.add_argument("--limit", type=int, default=5)
        cmd.add_argument("--after", default="")

    def file_page(cmd):
        cmd.add_argument("--offset", default=0, type=int)
        cmd.add_argument("--limit", default=4096, type=int)

    cmd = command("publish-skill", "publish an exact text-only SKILL.md revision")
    cmd.add_argument("--file", required=True, type=Path)
    cmd.add_argument("--revision", required=True, type=int)
    cmd = command("list-skills", "find published methods available to this audience")
    cmd.add_argument("--query", default="")
    page(cmd)
    cmd = command("read-skill", "read published instructions and file manifest", identity=True)
    cmd.add_argument("--revision", type=int)
    cmd = command("read-skill-file", "read one file at a pinned publication", identity=True, path=True)
    cmd.add_argument("--revision", required=True, type=int)
    file_page(cmd)
    cmd = command("run-skill-script", "run a current published calculator", identity=True, path=True)
    cmd.add_argument("--revision", required=True, type=int)
    cmd.add_argument("--input", required=True, help="JSON calculator input")
    cmd = command("create-skill-draft", "save and validate a member's private draft", owner=True)
    source = cmd.add_mutually_exclusive_group(required=True)
    source.add_argument("--file", type=Path, help="Complete SKILL.md")
    source.add_argument("--id", help="Copy the exact published instructions from --base-revision")
    cmd.add_argument("--files", type=Path, help="JSON file mapping companion paths to text")
    cmd.add_argument("--base-revision", type=int, default=0)
    page(command("list-skill-drafts", "find a member's drafts", owner=True))
    cmd = command("read-skill-draft", "inspect a member's proposed publication", identity=True, owner=True)
    cmd.add_argument("--include-files", action="store_true", help="Also print all companion file contents")
    file_page(command("read-skill-draft-file", "inspect a specific file of the exact draft",
                      identity=True, owner=True, path=True, token=True))
    cmd = command("update-skill-draft", "revise a member's exact draft", identity=True, owner=True, token=True)
    cmd.add_argument("--file", type=Path, help="New SKILL.md; omit to retain existing instructions")
    edits = cmd.add_mutually_exclusive_group()
    edits.add_argument("--files", type=Path, help="Complete replacement companion map as JSON")
    edits.add_argument("--file-changes", type=Path, help="JSON mapping paths to new content or null to remove")
    command("discard-skill-draft", "discard a member's unpublished edit", identity=True, owner=True, token=True)
    command("publish-skill-draft", "publish a member's exact reviewed edit", identity=True, owner=True, token=True)
    cmd = command("withdraw-skill", "withdraw the current publication and retain its history", identity=True)
    cmd.add_argument("--revision", required=True, type=int)


def read_utf8(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{path.name} exceeds the {limit}-byte input limit")
    return data.decode("utf-8")


def mapping(path):
    if path is None:
        return None
    # JSON escapes may occupy six bytes per character of the decoded bundle.
    value = json.loads(read_utf8(path, 4 * 1024 * 1024))
    if not isinstance(value, dict):
        raise ValueError("supply a JSON object mapping relative paths to companion contents")
    return value


def run_skill_command(args, ledger):
    catalog = Catalog(ledger)
    match args.operation:
        case "list-skills":
            return catalog.list_skills(args.query, args.limit, args.after)
        case "read-skill":
            return catalog.read_skill(args.id, args.revision)
        case "read-skill-file":
            return catalog.read_file(args.id, args.revision, args.path, args.offset, args.limit)
        case "run-skill-script":
            return catalog.run_script(args.id, args.revision, args.path, json.loads(args.input))
        case "publish-skill":
            return catalog.publish(read_utf8(args.file, 256_000), args.revision)
        case "create-skill-draft":
            text = read_utf8(args.file, 256_000) if args.file else None
            return catalog.create_draft(text, mapping(args.files), args.base_revision, skill_id=args.id)
        case "list-skill-drafts":
            return catalog.list_drafts(args.limit, args.after)
        case "read-skill-draft":
            return catalog.read_draft(args.id, include_files=args.include_files)
        case "read-skill-draft-file":
            return catalog.read_draft_file(args.id, args.expected_digest, args.path, args.offset, args.limit)
        case "update-skill-draft":
            text = read_utf8(args.file, 256_000) if args.file else None
            return catalog.update_draft(args.id, args.expected_digest, text=text, files=mapping(args.files),
                                        file_changes=mapping(args.file_changes))
        case "discard-skill-draft":
            return catalog.discard_draft(args.id, args.expected_digest)
        case "publish-skill-draft":
            return catalog.publish_draft(args.id, args.expected_digest)
        case "withdraw-skill":
            return catalog.withdraw(args.id, args.revision)
