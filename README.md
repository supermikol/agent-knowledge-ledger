# Agent Knowledge Ledger

[![Verify](https://github.com/supermikol/agent-knowledge-ledger/actions/workflows/verify.yml/badge.svg)](https://github.com/supermikol/agent-knowledge-ledger/actions/workflows/verify.yml) · [MIT](LICENSE)

I built Agent Knowledge Ledger so **one teammate’s AI assistant can pick up work another teammate started**. Each person uses their own agent and chat. A shared, self-hosted workspace gives both agents access to the action log, the original documents, and the team’s current procedures through the Model Context Protocol (MCP).

[See the demo output without installing anything](examples/night-watch-demo.txt) · [Run it locally](#quickstart) · [Connect two teammates](doc/team-quickstart.md)

## One handoff, two agents

At a fictional observatory, the outgoing operator shares the observing guide and asks their agent to brief the next shift. The agent logs the guide’s instructions to calibrate every 45 minutes in clear skies and every 15 minutes when frost is visible. It leaves the heavy-rain interval open. Between shifts, the observing lead supplies a new direction and the team publishes a revised briefing skill.

The incoming teammate opens a fresh chat and asks their own agent to pick up `night-watch`. It can answer without seeing the outgoing chat.

| What the incoming agent opens | How it uses it |
| --- | --- |
| **Shared action log** | Finds the outgoing operator’s entry and recovers the question they left open. How often should the team calibrate in heavy rain? |
| **Shared docs base** | Checks the **uploaded** observing guide, then the lead’s **input document** (a note entered directly). The note supplies a 20-minute interval during heavy rain **only while tracking continues**. |
| **Current team skill** | Loads revision 2 of `shift-briefing` from the shared catalog. The skill asks for the conditions each source covers and the ones it leaves open. The agent records a separate update, cites both documents, and flags paused tracking as unresolved. |

In a run with two fresh Codex sessions, the incoming agent’s first attempt to save its update failed because a citation was invalid. It corrected the citations and pinned both document revisions. Its saved update ends with the question the next shift still needs to resolve.

> Heavy rain while tracking is paused remains open for the observing lead. Neither source specifies an interval for that condition.

The recorded run includes the agents’ source reads, skill revisions, and saved actions. A guided Apple Foundation Models client tried the same handoff. Its saved update and its source-attribution error are included in the case study. [Read the live model results](doc/team-demo-evidence.md) · [Inspect the two-Codex receipt](examples/team-exact-read-run.json)

## Quickstart

Use Python 3.11+ with SQLite FTS5. In a POSIX shell:

```sh
git clone https://github.com/supermikol/agent-knowledge-ledger.git
cd agent-knowledge-ledger
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[mcp]'
.venv/bin/knowledge-ledger team-demo
```

The command runs the handoff offline after installation, using two scripted clients over real MCP connections and a temporary database. It prints the action the incoming client recovered, the two sources it opened, the skill revision it used, and the update both teammates can read. No model key is needed. Add `--json` to inspect the full revision digests and citations.

To run the scenario with your own assistants, give each teammate a connection to the same ledger and follow the two prompts in the walkthrough. [Use your own two agents](doc/team-quickstart.md)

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
