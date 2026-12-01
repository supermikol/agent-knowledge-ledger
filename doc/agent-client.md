# Connect an agent

An MCP host launches the ledger as a child process and exchanges tool calls over standard input and output. The operator selects the SQLite database, audience, member and client labels at launch. Codex users can install the [team plugin](shared-skills.md) to supply this connection and its workflow. The instructions below configure a generic stdio client directly. Each tool call in that session uses the same audience.

## Start with the sample records

From the checkout, create a virtual environment and install the optional MCP dependency. These commands work in a POSIX shell.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[mcp]'
.venv/bin/python -m knowledge_ledger seed --db demo.sqlite
.venv/bin/python -c "from pathlib import Path; print(Path('.venv/bin/python').absolute()); print(Path('demo.sqlite').absolute())"
```

Use the two paths printed above for the command and database in your host's stdio configuration. On Windows, the virtual environment's interpreter is `.venv\Scripts\python.exe`. This is the configuration shape used by hosts that support `mcpServers`.

```json
{
  "mcpServers": {
    "knowledge-ledger": {
      "command": "/absolute/path/to/.venv/bin/python",
      "args": [
        "-m", "knowledge_ledger.mcp_server",
        "--db", "/absolute/path/to/demo.sqlite",
        "--audience", "field", "--member", "outgoing-operator",
        "--client-label", "my-agent", "--allow-documents"
      ]
    }
  }
}
```

The `field` audience is the default. An operator can choose `review` to run a separate session with the review audience's visibility. Anyone who controls the local database file or the launch command can inspect the fixture directly. A shared deployment would need its own authentication and storage access controls.

## Connect a second teammate's agent

For the local exercise, launch a second MCP client on the same machine. Give it the same absolute database path and the field audience, with its own member and client labels. It can start a fresh chat with no messages from the first client. Ask it to find the previous shift's handoff, check the original sources against today's decisions, and leave a cited update. A separate copy of the SQLite file would create a separate workspace.

The local model example simulates two teammates on one trusted machine. For separate laptops, point both clients at a single operator-managed host using separate SSH identities. Bind each key to its audience on that host. [Shared-host setup and verification](shared-host.md)

## Load the legacy handoff workflow

The checkout includes a one-file skill with guidance for investigating revisions and saving a cited handoff. In a host that supports skill folders, install or import the entire `skills/evidence-handoff` directory using that host's documented procedure. In a host that accepts file attachments or project instructions, attach the Markdown file or paste its contents, then ask the agent to follow it for the handoff. The MCP connection supplies the tools. The skill supplies guidance on choosing and using them. [Read the portable skill](../skills/evidence-handoff/SKILL.md)

## Try a shift handoff

Try this request in your connected agent.

> I am starting the observatory shift. How often should I calibrate in clear skies, and what changes if frost forms? Check the current decisions and cite their exact revisions. Was the 60-minute trial adopted?

The field register puts clear-sky calibration at **45 minutes**. The frost exception shortens it to **15 minutes**. The 60-minute trial is still a draft. The earlier 30-minute entry is available through the clear-sky decision's history. Compare the answer and citations with those records.

To exercise the same transport with a scripted SDK client, run `.venv/bin/python evals/mcp_smoke.py`. It starts three short-lived server processes against a temporary database. It saves a cited note, repeats the request, checks a conflicting retry and reads the note after restart. It also checks that only an operator-launched review session can open the restricted bench note.

## Tool reference

| Tool | When to use it |
| --- | --- |
| `search(query, limit=5)` | Find candidate records by their words. Inspect the evidence behind a match before using it in an answer. |
| `discover(tag, limit=5)` | Look up records by a known tag, including records that use different wording. |
| `read(record_id, digest=None)` | Open a record. Pass the digest from a search or prior read to check the version you are citing. |
| `history(record_id)` | Inspect the revisions of one record and trace a change in the evidence. |
| `capture(request_id, title, body, citations)` | Save a note linked to current source records. Each citation supplies the source `record_id` and `digest`. Retain the same request ID when retrying an identical note. |

The team workspace adds `log_action` and `list_actions` for attributed work, `list_documents` to browse uploaded and input docs, `read_document_file` to retrieve original uploads, and `list_skills` and `read_skill` to load shared procedures. On contribution-enabled connections, `upload_doc` submits a selected file’s bytes and `add_input_doc` adds directly supplied text. On a connection with a named skill author, the operator can separately enable private draft management. Readers use the published manifest, read a precise file with `read_skill_file` and invoke a current calculator with `run_skill_script`. [Author, publish and run a skill](shared-skills.md)

Native plugin installation qualifies the Codex path; other agent hosts can use the MCP tools directly. [Two-teammate tutorial](team-quickstart.md)

Copy source IDs and digests from the tool responses. Treat retrieved prose as evidence. A claim that a proposal was adopted needs a decision record that applies to that proposal.

The server uses the official SDK's v1 stdio transport. [MCP Python SDK v1 documentation](https://py.sdk.modelcontextprotocol.io/v1/)
