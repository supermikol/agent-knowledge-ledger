# Agent Knowledge Ledger

Agent Knowledge Ledger is a self-hosted workspace where teammates can pick up and finish each other’s work with their own AI agents. Teammates can use different agents or harnesses while sharing the same work history, source documents, and published procedures.

## Why use Agent Knowledge Ledger?

A teammate taking over an unfinished task needs to know what to deliver, what has already been tried or decided, and what remains open. Their agent also needs the sources behind those decisions and the team’s current procedure. If that context lives in the previous chat, someone has to reconstruct it for the next agent. The ledger keeps it with the task so a teammate can ask their own agent to continue the work.

At a fictional retailer, a campaign planner starts an email brief for the Storage Collection under the shared work item `spring-email`. Their agent reads the uploaded launch plan and records the audience, send date, and pending offer in the **action log**. When merchandising approves the offer, the team adds the approval directly to the **shared docs**.

The campaign owner opens a fresh chat with their own agent.

> Pick up `spring-email` and finish the campaign brief.

The second agent recovers the planner’s entry, reads both documents, and follows the current **campaign brief skill** to document the audience, send date, offer scope, and deadline. It saves a brief for review that specifies a Friday email to returning customers and a 15% discount limited to the Storage Collection, valid Friday through Sunday. The planner can reopen the brief and check its citations against the launch plan and merchandising approval.

## Installation and setup

### Quickstart

Clone this repository or your fork. From the repository root, run the commands below in a POSIX shell with Python 3.11 or newer and SQLite full-text search (FTS5) enabled. The demo uses two scripted clients and a temporary database, so it can run without a model API key.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[mcp]'
.venv/bin/knowledge-ledger team-demo
```

The output shows the planner’s action, the documents and skill revision opened by the second client, and the brief it saved. Add `--json` to inspect the exact citations. [Example output](examples/spring-email-demo.txt)

### Use it with your team

Run the quickstart installation commands on a host your team controls. Create a shared database and publish the example campaign brief skill.

```sh
.venv/bin/knowledge-ledger init --db team.sqlite
.venv/bin/knowledge-ledger publish-skill --db team.sqlite --revision 1 \
  --file knowledge_ledger/data/team/campaign-brief-v1.md
```

Connect each teammate’s agent under its own identity using the installable Codex plugin or another client that supports the Model Context Protocol (MCP) over standard input and output. For teammates on separate machines, the shared host uses individual SSH keys to identify each connection. [Two-person setup](doc/team-quickstart.md) · [Install the Codex plugin](doc/shared-skills.md#connect-a-reader-or-author) · [Upgrade an existing setup](doc/client-skill-upgrade.md)

## How it works

### Three data types

- **Action logs** record progress, decisions, and open questions. Entries are grouped by work item and identify the teammate and agent client that contributed them.
- **Shared docs** are the team’s source library for uploaded files and documents entered directly. Each citation includes a record ID and revision digest, so a teammate can reopen the source version behind a finding after the document changes.
- **Shared skills** are team procedures written as `SKILL.md` files. Teammates with authoring access can draft skills with their agents. An operator reviews and publishes each version to the shared catalog. Skills can include JavaScript calculators with checked examples. [Create a shared skill](doc/shared-skills.md#create-in-a-conversation)

### Underlying architecture

Each agent uses MCP to search records, open sources, read published skills, and save updates. The host controls which records a connection can access. When an agent saves an update, the host attributes it to the connected teammate and checks that cited source revisions are current and visible to that connection. The ledger uses SQLite for storage and FTS5 for full-text search.

The Codex plugin directs agents to the team’s skill catalog first. The catalog serves the current published revision, so an existing connection can use an updated skill on its next lookup. Calculators run on the host, which returns the result and the skill revision used. [Architecture](doc/architecture.md) · [Evaluations](doc/evaluation.md)

[Report an issue](https://github.com/supermikol/agent-knowledge-ledger/issues) · [Contributor guide](AGENTS.md) · [MIT license](LICENSE)
