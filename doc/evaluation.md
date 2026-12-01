# Evaluating the ledger

## What can go wrong?

A field operator asks for the calibration interval. A proposal happens to be newer than the adopted rule. A hardware reviewer has additional notes that field operators cannot see. The handoff must survive a restart, preserve its evidence and tolerate a retry.

| Failure | Observation from outside the store |
| --- | --- |
| A recent proposal passes for an operating rule | Search for the topic, open both records and inspect their status and text. Check the separate frost exception. |
| A restricted candidate leaks or displaces a visible result | Run the same bounded lookup in both audiences. Check the visible page, direct read and history. |
| A result lacks evidence or silently points to a new revision | Fetch each listed digest, then recover the earlier interval by its own digest. |
| A handoff cites old or inaccessible evidence | Try those writes, then save the same handoff with a currently readable citation. Read its body and citations back in a new process. |
| Retrying a save duplicates or replaces work | Submit the same request from two concurrent processes, try changing its body and read the original handoff again. |
| Importing a fork's records partially applies a bad batch | Submit a valid new record followed by a checked-in revision with different text. Confirm the new record is absent and the original is intact, then import a valid revision and replay it. |
| An unsupported query produces unrelated evidence | Search for a term absent from the corpus and check that the result set is empty. |

## Why latest-first retrieval fails

This tiny SQLite comparison isolates one design choice. Both rows match the topic. A recency sort picks the trial proposal. Check the status of the returned record before turning its interval into operating instructions.

```sql
WITH records(id, updated, status) AS (
  VALUES ('cadence-rule', 1, 'adopted'),
         ('cadence-proposal', 2, 'draft')
)
SELECT id, status FROM records WHERE id LIKE '%cadence%' ORDER BY updated DESC LIMIT 1;
```

The query returns `cadence-proposal | draft`. The adopted record is `cadence-rule`. This two-row example measures only the effect of recency when the user's question requires authority.

## Run the acceptance journey

From the root of a checkout, run these commands. The CLI suite needs only Python and SQLite. Installing the MCP extra enables the separate transport check.

```sh
python evals/run.py --report acceptance.json
python -m pip install '.[mcp]'
python evals/mcp_smoke.py
```

Each CLI call starts a new process against the same temporary database. The final step withdraws the original rule and replays the fixture import. Both the rule and its dependent handoff must disappear from reads and discovery while the unrelated frost exception stays accessible. Each run starts from fresh data.

The report includes the exact source fingerprint, Python and SQLite versions, discovered record IDs, revision digests and rejection outcomes. To verify a citation independently, seed another database, use `read` with a record ID and digest from the report, then inspect the body, status and revision. The fingerprint covers the package sources, synthetic corpus, package metadata and CLI evaluator. CI retains the report as a workflow artifact.

The measured boundaries are the local store and its client interfaces. Model judgment, retrieval on other corpora and identity enforcement in a hosted service require separate evaluation.

## Inspect an agent's handoff

A Codex CLI run used the field-audience MCP tools to prepare the next observing shift. It distinguished the adopted 45-minute clear-sky interval, the 15-minute frost exception and the proposed 60-minute trial. Its search for heavy rain found a log entry about a shower. The agent reported the missing heavy-rain interval and saved its handoff with four exact citations. The record includes the 12 tool calls in dispatch order and the persisted handoff. [Recorded shift handoff](../examples/shift-handoff.json)

To reproduce the receipt, run the command below from the checkout. It starts fresh, reads four source revisions through the CLI and recreates the handoff using the recorded request ID, body and citations. The final read must match the saved handoff's ID and digest. This replay is deterministic. A fresh model run can choose different searches and wording.

```sh
python examples/replay_handoff.py
```


## Verify the transfer between two agents

The collaboration example starts with the outgoing agent's recorded handoff. A source owner then adds a new adopted decision. The incoming agent receives a fresh task describing the open question in ordinary language. It must find the earlier note, check the changed evidence and leave a separate update.

```sh
python3 examples/replay_collaboration.py
```

The replay rebuilds the ledger, imports the added source, checks that a new session can discover the original handoff, and reconstructs the recipient's note from its recorded citations. It reopens both notes in independent CLI processes and compares each digest with the native run. Model-generated text can vary between live runs. The offline replay uses the two observed outputs so an exact comparison is possible. [Collaboration walkthrough](collaboration.md)

## Team workspace checks

Run the scripted spring email demo, docs suite and skill catalog suite with the MCP extra installed. The demo uses real stdio connections, attribution, both document origins and a skill update published while the campaign owner is connected. The document suite checks actual multipart file uploads, input documents, revisions and cross-client visibility. The catalog suite checks publication, visibility and current versus historical instructions.

```sh
python -m knowledge_ledger team-demo --json
python evals/documents.py
python evals/catalog_plugin.py
python evals/catalog_plugin.py --native
```

The last command needs a compatible Codex CLI and exercises installation in a disposable profile. [Earlier observatory handoff with live agents](team-demo-evidence.md)

## Check a scripted skill from authoring to withdrawal

Run these from the installed checkout:

```sh
.venv/bin/python evals/skill_calculators.py --report calculator-evidence.json
.venv/bin/python evals/calculator_limits.py
.venv/bin/python evals/skill_ssh.py
```

The first check seeds a pre-upgrade schema with exact legacy bytes, opens author and reader MCP sessions, reviews and publishes through the CLI, and independently reads SQLite after withdrawal. With a previously unseen 24-minute window, deducting four minutes leaves four complete five-minute exposures. A revised six-minute allowance leaves three. The check recomputes each release digest over the full UTF-8 path-to-content mapping. CI retains the two real calculator responses, dependency versions, input file hashes and storage readback summary. The recorded Linux run returned four exposures on revision 1 and three on revision 2, with both rows still present after withdrawal. [Inspect the Linux receipt](../examples/calculator-run.json)

The second check uses a published calculator to exercise the worker limits, JSON types and recovery. The optional third check needs a local SSH daemon. It uses two disposable keys and reduces one reader's audience before reconnecting. For the actual Codex install, update and separate model runs, see the [installed client evaluation](client-skill-upgrade.md).

The host checks passed in clean Linux environments using Python 3.12.16, SQLite 3.46.1, quickjs-rs 0.3.0 and Wasmtime 51.0.0 on native arm64 and emulated amd64. Both architectures produced the same two publication digests and counts. On macOS arm64, the loopback SSH check also passed. Native Codex behavior is qualified separately on macOS in the installed client evaluation.
