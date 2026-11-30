# Shared team procedures

The installed plugin teaches an assistant how to use the team's knowledge connection. An operator publishes each team procedure separately, as an exact revision of a self-contained SKILL.md. A colleague can retrieve the new revision through the same connection in another chat.

## Checks the release must pass

| Failure | Observable check |
| --- | --- |
| Installed client keeps a bundled copy of yesterday's procedure | Publish two revisions while one MCP client remains connected. The default read must return the new text and an explicit historical read must return the old text. |
| An import or note can impersonate a team procedure | Only operator publication inserts into the catalog. Check the MCP tool surface and search for an ordinary note in the skill catalog. |
| Hidden procedures or their descriptions reach the field client | List, search and directly read a review-only procedure through two differently scoped MCP sessions. |
| A retry changes a published revision or leaves a broken head | Replay identical bytes, reject different bytes at the same revision and reject a skipped revision. Reopen the original text and digest. |
| Package exists in Git but the assistant cannot load it | Install into a disposable native Codex profile and inspect the loaded plugin skill and actual MCP integration. |

Before implementation, a seeded MCP server successfully returned an adopted decision but rejected the catalog lookup as an unknown tool.

## Install once and choose a team connection

From the checkout, install the runtime into a Python 3.11+ virtual environment. This example initializes a local team workspace. The selected interpreter must have the installed package and MCP dependency.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[mcp]'
.venv/bin/python -m knowledge_ledger init --db team.sqlite
.venv/bin/python plugins/team-knowledge/connect.py --local team.sqlite --member field-operator --client-label codex --allow-documents
codex plugin marketplace add "$PWD"
codex plugin add team-knowledge@agent-knowledge-ledger
```

For a shared host, configure a verified SSH alias and bind the teammate's key to the correct server-side command, audience and member. Select that alias on the laptop with `python3 plugins/team-knowledge/connect.py --ssh team-ledger`. The operator chooses the host's document contribution permission. The local launcher’s document sharing flag is optional. [Shared-host setup](shared-host.md)

The plugin ships its own MCP entry and workflow skill. If you previously added a standalone MCP entry for the same ledger, use just one connection in the client. For a manually configured Codex server named `knowledge-ledger`, `codex mcp remove knowledge-ledger` removes that redundant entry after the plugin is verified. The connection choice lives outside the installed plugin, in `~/.config/agent-knowledge-ledger/connection.json`. It contains an interpreter and database path or an SSH alias. Each OS account has one connection setting. Changing it affects the next plugin connection for that account. Two agent clients sharing one account can use separate stdio configurations for the [two-teammate walkthrough](team-quickstart.md). Under local mode, anyone controlling the SQLite file or configuration is a trusted operator. SSH authorization is enforced on the shared host.

## Publish and use a method

Create a self-contained UTF-8 `SKILL.md` with Agent Skills YAML frontmatter, a unique name and a description. Put all required instructions and exceptions inside that file. The catalog stores the complete file, including frontmatter and original line endings. It serves text and does not transfer neighboring scripts, assets or references. [Agent Skills format](https://agentskills.io/specification)

```sh
.venv/bin/python -m knowledge_ledger publish-skill --db team.sqlite --file knowledge_ledger/data/team/shift-briefing-v1.md --revision 1 --audience field
.venv/bin/python -m knowledge_ledger list-skills --db team.sqlite
.venv/bin/python -m knowledge_ledger read-skill --db team.sqlite --id shift-briefing
```

In a fresh chat, ask your assistant to find the team's current shift-briefing procedure and explain when it applies. The plugin first requests metadata, then opens the complete published instructions selected for the task. Have the operator change an exception and publish revision 2 under the same name and audience. Ask the same assistant to recheck the current procedure. The same installed connection can read the new revision and still open revision 1 explicitly. Publication is a trusted operator action. Each audience sees the same catalog subset it can read, and MCP clients have read access to the catalog. The SQLite directory belongs with the host's other private ledger state.

Publishing an unchanged revision again is safe. Reusing a revision with different bytes, changing an existing skill's audience or skipping a revision fails. The SHA-256 digest identifies the exact published file and can be verified independently. A method describes a workflow and grants no additional tool permissions.

## Verify the installed path

From the checkout, run `.venv/bin/python evals/catalog_plugin.py` using the environment created above. Add `--native` when Codex CLI is installed to exercise the real client. The native check uses a temporary profile, registers this checkout's marketplace, installs its portable plugin, locates the bundled skill in the runtime's skill inventory, opens a temporary chat and calls the catalog through the plugin's own MCP connection. While that client stays connected, the operator publishes a revision. The same native connection must retrieve the exact new bytes. The check makes no model request and leaves the operator's regular Codex profile alone.

A separate loopback OpenSSH run used the plugin connector and two disposable keys bound to field and review audiences on one ledger. The field connection received an unavailable result for a review-only method. The review connection opened its exact published content. A team can repeat that check on its own host with the setup above.
