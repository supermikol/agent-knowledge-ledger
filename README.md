# Agent Knowledge Ledger

[![Verify](https://github.com/supermikol/agent-knowledge-ledger/actions/workflows/verify.yml/badge.svg)](https://github.com/supermikol/agent-knowledge-ledger/actions/workflows/verify.yml) · [MIT](LICENSE)

A self-hosted **shared knowledge workspace for teammates who use different AI assistants**. I built it so one person's agent can pick up another person's work, check the evidence, and follow the procedure the team uses today. A teammate can start a fresh chat without forwarding the previous conversation.

| What the team shares | What it lets your agent do |
| --- | --- |
| **Shared action logs** | Recover what a colleague tried, what they found, and what they left open. Add a separately attributed update to the same work. |
| **A shared docs base** | Search both **uploaded documents** (text, Markdown or Word) and **input documents** (text typed or pasted directly). Open and cite the exact revision behind a claim. |
| **Shared skills** | Install the team plugin once. Discover a published procedure in the shared catalog and load its current instructions. A teammate can pick up a newly published revision through their existing connection. |

The docs base is the source library inside the workspace. An action log records what happened on a piece of work. A skill tells an agent how the team does that work. Each has its own authorship and meaning, and both teammates reach all three through the Model Context Protocol (MCP).

## Quickstart

Use Python 3.11+ with SQLite FTS5. In a POSIX shell:

```sh
git clone https://github.com/supermikol/agent-knowledge-ledger.git
cd agent-knowledge-ledger
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[mcp]'
.venv/bin/knowledge-ledger team-demo
```

The demo uses two scripted MCP clients and a temporary database. It runs offline after installation and needs no model key. The outgoing operator uploads an observing guide, loads the shift-briefing skill and logs a question the guide leaves open. The incoming lead enters a new wet-weather direction, reads the original action and both source documents, and uses the revised skill to leave a separate answer. Each entry records the contributing member, client and exact document citations.

To see what actual models did with the same scenario, read the [two-agent run](doc/team-demo-evidence.md). To try it with your own agents, follow the [two-teammate walkthrough](doc/team-quickstart.md).

## Use it with your team

Create **one shared database** on a host your team controls. Publish a procedure there and connect both agents to it. These commands start an empty workspace and publish the included example method.

```sh
.venv/bin/knowledge-ledger init --db team.sqlite
.venv/bin/knowledge-ledger publish-skill --db team.sqlite --revision 1 \
  --file knowledge_ledger/data/team/shift-briefing-v1.md
```

- **Connect your agents.** Codex users can install the included plugin. Other stdio MCP clients can connect to the same server. On separate laptops, use separate SSH keys bound to the shared host, each teammate’s member label, and their audience. [Plugin setup](doc/shared-skills.md) · [Other MCP clients](doc/agent-client.md) · [Shared host](doc/shared-host.md)
- **Add team documents.** Use the operator’s local upload/paste form or ask a connected agent with document contribution enabled to share a specific file or entered note. Each revision retains its origin, source label and searchable text. Authorized teammates can also download the exact original file for an uploaded revision. [Shared docs base](doc/shared-docs.md)
- **Use the action log.** Give both agents the same work key, such as `night-watch`. The installed workflow tells an agent to record material progress on agreed shared work. A colleague can read the log by work key, open its cited documents and contribute their own update. [Action logs](doc/action-logs.md)
- **Publish team skills.** Maintain self-contained `SKILL.md` methods in the catalog. An authorized host operator publishes each version; agents discover and read the procedures available to their audience. [Skill format and publishing](doc/shared-skills.md)

## Architecture and evaluation

This public edition uses SQLite for shared records, revision history, full-text retrieval and the skill catalog. The larger system I built uses WeKnora to store and search shared content. Its knowledge service manages access, source revisions, action history and published skill versions. [Engineering walkthrough](doc/architecture.md) · [WeKnora](https://github.com/Tencent/WeKnora)

The repository includes end-to-end checks for real MCP exchanges, document submission, persistent action logs, catalog updates and cross-agent evidence. All example people, decisions and records are fictional. [Evaluation guide](doc/evaluation.md)
