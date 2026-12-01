# What a new agent recovered from a teammate’s action log

The outgoing operator at a fictional observatory asked for a shift briefing. Their Codex session found the published briefing skill, opened the uploaded observing guide, and recorded the clear-sky and frost intervals. For heavy rain, the guide supplied no interval. The operator's agent left that question open in the `night-watch` action log.

Between shifts, an operator entered a new direction and published revision 2 of the briefing skill. The **direction** supplied the missing 20-minute interval during heavy rain, only while tracking continues. The **skill** instructed the next agent to distinguish the conditions supported by each document. A change to the method and a change to the operating rule have separate sources.

Two incoming agents tried the task independently. Each received the same project name and ordinary-language assignment. Both had the outgoing action, the uploaded guide, the entered direction, and the updated skill. Neither prompt contained the earlier conversation, document IDs, or target answer.

| Actual client session | What it found and saved |
| --- | --- |
| Outgoing operator, Codex CLI | Read skill revision 1 and the uploaded guide. Logged 45 minutes for clear skies, 15 minutes for visible frost, and the unanswered rain question. The action pins the guide. |
| Incoming lead, fresh Codex CLI | Recovered the outgoing action, read skill revision 2, and opened both documents. Its separate action credits the observing lead’s new direction, preserves the clear-sky and frost instructions, and limits the 20-minute interval to continued tracking. Its first attempted write had an invalid citation. The successful write cites both originals. |
| Incoming lead, Apple Foundation Models | Recovered the same action and read the updated skill and both documents. Its saved action also gives the 20-minute interval while tracking continues, leaves paused tracking unspecified, and cites both originals. Its opening sentence credits the updated briefing. The interval actually comes from the entered direction, which the note names later. The receipt retains the original wording. |

The two incoming sessions used independent copies of the same pre-handoff state so neither could read the other's answer. These were simulated operator roles on one machine. The server assigned the participant and client labels when opening each connection.

### How the models used the tools

The Codex sessions each started with an empty working directory and connected over MCP. The Apple client used a guided on-device model. Its adapter divided the work into skill lookup, prior-action retrieval, source lookup, and writing. It passed the evidence opened in one step into the next. When a project-name lookup missed the new direction, the guide focused the next search on the unresolved sentence from the action. The adapter limited citation choices to documents the model opened and checked that the proposed update included a numerical interval from the entered direction. The model selected source records and wrote the saved prose.

During development, one Apple attempt attached valid citations but incorrectly left the heavy-rain question unresolved. It ran in a separate disposable database. This explains why the check of the written answer matters alongside verification of the stored citations. The recorded results describe these particular runs.

### Verify the receipt

From a checkout, run the offline verification using Python 3.11 or later.

```sh
python3 examples/verify_team_run.py
```

The verifier reads the four checked-in fixture files, hashes the original inputs, and recomputes the document and action revision digests. It checks each participant’s saved citations against the source reads in the trace and confirms that both incoming agents retrieved the outgoing action. The receipt includes the synthetic prompts, tool calls, stored action text, document origins and skill revisions. [Machine-readable receipt](../examples/team-run.json)

The model runs above occurred before the document reader preserved outer whitespace. Both original input hashes include the fixture’s final newline. The older reader removed that newline from each stored body, so the document revision digests and the actions that cite them identify those historical records. The receipt preserves the exact values the agents saw.

After that fix, two fresh Codex CLI sessions repeated the task in a new database. The outgoing operator loaded skill revision 1 and cited the full uploaded guide. The incoming lead recovered that action, loaded revision 2, and cited both complete documents. The lead’s action correctly attributes the 20-minute interval to the wet-weather direction, limits it to continued tracking and leaves paused tracking open. Its first attempted write failed on an invalid citation. Both successful receipts matched an independent database read. The verification command above checks these new digests against the complete fixture bytes, including the final newlines. [Post-fix run receipt](../examples/team-exact-read-run.json)

The current `knowledge-ledger team-demo` exercises the installed runtime with two scripted clients preparing an ecommerce campaign brief. The document end-to-end evaluation also checks that leading Markdown indentation and the final newline survive a share and readback. [Campaign demo output](../examples/spring-email-demo.txt) · [Document evaluation](../evals/documents.py)

After the live runs, separate field and review MCP connections reopened the actions, cited document revisions, and both published skill revisions. In a copy used for an access check, a reviewer-only document and skill were available to the review connection. The field connection could retrieve neither. The offline command verifies published artifacts; it spends no model tokens.
