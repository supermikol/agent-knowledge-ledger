# Use your own two AI agents

Set up one ledger and one published skill using the commands in the [README](../README.md). Both teammates need a connection to this same ledger. Use an MCP-capable agent for each participant. For Codex, install the team plugin; for another agent host, configure its stdio MCP entry. [Plugin installation](shared-skills.md) · [MCP setup](agent-client.md)

## Give each teammate a connection

For a local trial on one machine, point two independent agent clients at the same absolute path to `team.sqlite`. The outgoing operator's command has this shape. Substitute the virtual environment’s absolute Python path and the database’s absolute path in your client configuration.

```sh
/absolute/path/to/.venv/bin/python -m knowledge_ledger.mcp_server \
  --db /absolute/path/to/team.sqlite --audience field \
  --member outgoing-operator --client-label sender --allow-documents
```

On the incoming teammate's connection, keep `--audience field --allow-documents` and use `--member incoming-lead --client-label receiver`. For two laptops, keep the database on the shared host and bind these flags to distinct SSH keys there. Each teammate configures their own local plugin or MCP client. [Shared-host recipe](shared-host.md)

## Outgoing operator

Attach the sample [observing guide](../knowledge_ledger/data/team/observing-guide.md) to the first agent, or allow its local file tool to read that specific file. Send this request:

> Share the attached observing guide in our field team's docs base. Our shared work is night-watch. Use our current briefing skill to prepare the calibration handoff. Record what we know and what the next shift still needs to establish.

Look for an action under `night-watch` attributed to `outgoing-operator`. Its source should open as an uploaded document. The guide gives clear-sky and frost intervals and leaves heavy rain open. If your agent cannot read file bytes, submit the same file using the [local form](shared-docs.md), then have the agent find the shared guide.

## Between shifts

Publish revision 2 of the example skill on the host. It adds a step requiring the agent to state the limits of an instruction.

```sh
python -m knowledge_ledger publish-skill --db team.sqlite --revision 2 \
  --file knowledge_ledger/data/team/shift-briefing-v2.md
```

## Incoming lead

Start a fresh chat with the second agent. Supply the new source as directly entered text. The second agent needs the work key and the new direction. It can find the earlier action itself.

> Add this input document to our field team's docs base under the title “Wet-weather direction.” The observing lead directs a reference calibration every 20 minutes during heavy rain only while tracking continues. There is no interval specified while tracking is paused.
>
> Pick up night-watch from the previous shift. Read our current shift-briefing skill, inspect the previous action and check the shared documents. Record a separate update explaining what changed and when it applies.

The result should include two separately attributed actions, two document origins and revision 2 of the team procedure. Use the command below from the host to read back the shared work. Each citation can be opened with `read --id RECORD_ID --digest DIGEST`.

```sh
python -m knowledge_ledger list-actions --work night-watch --db team.sqlite
python -m knowledge_ledger document list --db team.sqlite
python -m knowledge_ledger read-skill --id shift-briefing --db team.sqlite
```
