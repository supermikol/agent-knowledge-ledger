"""Catalog tools inherit the participant and audience of the operator-launched process."""

from typing import Annotated, Any

from mcp.types import ToolAnnotations
from pydantic import JsonValue, PlainValidator, TypeAdapter

# FastMCP v1 tries json.loads on string values for non-str arguments. Preserve
# literal inputs like "null" and "[1,2]", while advertising and validating the
# complete JSON value contract for clients that send objects, arrays or scalars.
CalculatorInput = Annotated[str, PlainValidator(TypeAdapter(JsonValue).validate_python,
                                                json_schema_input_type=JsonValue)]


def register_skill_tools(server, catalog, allow_authoring):
    read = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

    @server.tool(annotations=read)
    def list_skills(query: str = "", limit: int = 20, after: str = "") -> dict[str, Any]:
        """Find team methods by name or description. Page with next_after. exact_withdrawn blocks fallback."""
        return catalog.list_skills(query, limit, after)

    @server.tool(annotations=read)
    def read_skill(skill_id: str, revision: int | None = None) -> dict[str, Any]:
        """Open published instructions and the file manifest. Omit revision to get the current version."""
        return catalog.read_skill(skill_id, revision)

    @server.tool(annotations=read)
    def read_skill_file(skill_id: str, revision: int, path: str, offset: int = 0,
                        limit: int = 4096) -> dict[str, Any]:
        """Read a page of one manifest file. For the next page use the returned next_offset."""
        return catalog.read_file(skill_id, revision, path, offset, limit)

    @server.tool(annotations=read)
    def run_skill_script(skill_id: str, revision: int, path: str, input: CalculatorInput) -> dict[str, Any]:
        """Run a current published scripts/*.js calculator on supplied JSON. Refresh a stale revision."""
        return catalog.run_script(skill_id, revision, path, input)

    if not allow_authoring:
        return

    draft_write = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)

    @server.tool(annotations=draft_write)
    def create_skill_draft(text: str | None = None, files: dict[str, str] | None = None,
                          base_revision: int = 0, skill_id: str | None = None) -> dict[str, Any]:
        """Create your private draft. text is the complete SKILL.md with name and description frontmatter.
        Supply companions as path-to-text pairs: scripts/name.js defines function run(input); examples/name.json
        contains an array of {input, expected}; reference text goes under references/. Use the current
        base_revision with skill_id to inherit the exact published instructions and files.
        """
        return catalog.create_draft(text, files, base_revision, skill_id=skill_id)

    @server.tool(annotations=read)
    def list_skill_drafts(limit: int = 20, after: str = "") -> dict[str, Any]:
        """List your drafts on this connection. Use next_after for additional pages."""
        return catalog.list_drafts(limit, after)

    @server.tool(annotations=read)
    def read_skill_draft(skill_id: str, include_files: bool = False) -> dict[str, Any]:
        """Inspect your draft, manifest and current edit token. include_files adds full companion contents."""
        return catalog.read_draft(skill_id, include_files=include_files)

    @server.tool(annotations=read)
    def read_skill_draft_file(skill_id: str, expected_digest: str, path: str, offset: int = 0,
                              limit: int = 4096) -> dict[str, Any]:
        """Read one file of your exact private draft. Page with next_offset."""
        return catalog.read_draft_file(skill_id, expected_digest, path, offset, limit)

    @server.tool(annotations=draft_write)
    def update_skill_draft(skill_id: str, expected_digest: str, text: str | None = None,
                           files: dict[str, str] | None = None,
                           file_changes: dict[str, str | None] | None = None) -> dict[str, Any]:
        """Change your draft using its latest digest. Omitted text or files are retained. A supplied
        files map replaces all companions. Alternatively use file_changes to replace just the named paths
        (null deletes a companion); unrelated files are kept.
        Return the new digest to the operator for review and publication.
        """
        return catalog.update_draft(skill_id, expected_digest, text=text, files=files, file_changes=file_changes)

    @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False))
    def discard_skill_draft(skill_id: str, expected_digest: str) -> dict[str, Any]:
        """Discard your unpublished draft at this exact edit. An operator withdraws published methods."""
        return catalog.discard_draft(skill_id, expected_digest)
