# Use your own two AI agents

Install the [quickstart environment](../README.md#quickstart), then [create `team.sqlite` and publish revision 1](../README.md#use-it-with-your-team). Run the operator commands below from that checkout. Each teammate uses their own MCP-capable agent to reach the same ledger.

## Give each teammate a connection

**On two laptops**, give each teammate a separate SSH key for the shared host. The host binds the first key to `outgoing-operator` / `sender` and the second to `incoming-lead` / `receiver`. Each teammate can install the Codex plugin under their own OS account and select their SSH alias, or configure their agent’s stdio MCP entry. [Shared-host recipe](shared-host.md) · [Plugin setup](shared-skills.md)

**For a trial under one OS login**, the plugin’s connection setting is shared by that account. Use two agent apps or isolated profiles, each with its own direct stdio MCP entry. Configure one ledger connection per client. Substitute the absolute paths to the same checkout’s interpreter and `team.sqlite` in both entries. The outgoing operator’s app should launch this command. [Stdio configuration example](agent-client.md)

```sh
/absolute/path/to/.venv/bin/python -m knowledge_ledger.mcp_server \
  --db /absolute/path/to/team.sqlite --audience field \
  --member outgoing-operator --client-label sender --allow-documents
```

The incoming lead’s app should launch its own process with the second identity.

```sh
/absolute/path/to/.venv/bin/python -m knowledge_ledger.mcp_server \
  --db /absolute/path/to/team.sqlite --audience field \
  --member incoming-lead --client-label receiver --allow-documents
```

## Outgoing operator

Attach the sample [observing guide](../knowledge_ledger/data/team/observing-guide.md) to the first agent, or allow its local file tool to read that specific file. Send this request:

> Share the attached observing guide in our field team's docs base. Our shared work is night-watch. Use our current briefing skill to prepare the calibration handoff. Record what we know and what the next shift still needs to establish.

Look for an action under `night-watch` attributed to `outgoing-operator`. Its source should open as an uploaded document. The guide gives clear-sky and frost intervals and leaves heavy rain open. If your agent cannot read file bytes, submit the same file using the [local form](shared-docs.md), then have the agent find the shared guide.

## Between shifts

Publish revision 2 of the example skill on the host. It adds a step requiring the agent to state the limits of an instruction.

```sh
.venv/bin/knowledge-ledger publish-skill --db team.sqlite --revision 2 \
  --file knowledge_ledger/data/team/shift-briefing-v2.md
```

## Incoming lead

Start a fresh chat with the second agent. Supply the new source as directly entered text. The second agent needs the work key and the new direction. It can find the earlier action itself.

> Add this input document to our field team's docs base under the title “Wet-weather direction.” The observing lead directs a reference calibration every 20 minutes during heavy rain only while tracking continues. There is no interval specified while tracking is paused.
>
> Pick up night-watch from the previous shift. Read our current shift-briefing skill, inspect the previous action and check the shared documents. Record a separate update explaining what changed and when it applies.

The result should include two separately attributed actions, two document origins and revision 2 of the team procedure. Use these commands from the host to read back the shared work. Each citation can be opened with `.venv/bin/knowledge-ledger read --db team.sqlite --id RECORD_ID --digest DIGEST`.

```sh
.venv/bin/knowledge-ledger list-actions --work night-watch --db team.sqlite
.venv/bin/knowledge-ledger document list --db team.sqlite
.venv/bin/knowledge-ledger read-skill --id shift-briefing --db team.sqlite
```
