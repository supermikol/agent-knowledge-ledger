# The outgoing shift’s handoff

A fresh Codex CLI session received a field-audience connection to the synthetic observatory. Its working directory was empty. The task asked it to find the calibration cadence for clear skies, frost and heavy rain, check whether a longer trial had been adopted, and save a cited note for the next shift. The prompt supplied no intervals or record IDs.

| Condition | Answer from the run | Record the agent opened |
| --- | --- | --- |
| Clear skies | Calibrate every **45 minutes**. | `cadence-rule`, revision 2 |
| Visible frost on the feed enclosure | Use **15 minutes**. Resume the clear-sky interval when the enclosure is dry and the reference has stabilized. | `frost-exception`, revision 1 |
| Heavy rain | The visible evidence supplies **no interval**. The log describes one interrupted session. | `rain-log`, revision 1 |
| Proposed longer trial | **60 minutes** remains a draft. | `cadence-proposal`, revision 1 |

The [two-agent walkthrough](collaboration.md) follows this note to the incoming shift lead and shows how a later decision resolved the heavy-rain question.

### Where the lookup changed the answer

A text search for the longer trial returned the draft proposal first. Opening it showed that the methods group had requested a comparison run and had approved no operating change. The agent also opened the adopted decision and inspected its revision history. This let it distinguish the current 45-minute interval from the older commissioning interval.

Looking up the exact `rain` tag returned zero records. Searching for “heavy rain” and looking up the broader `weather` tag found the night log. The agent read the log itself. It could then say what was known about rain and why an interval was still missing.

### What another session can verify

The agent made 12 successful MCP calls and captured one handoff with four full revision digests. A separate CLI process reopened the saved note and its sources. Starting again with only the public fixture, the replay script reconstructed the identical handoff.

```sh
python3 examples/replay_handoff.py
```

The [structured trace](../examples/shift-handoff.json) contains the ordered calls, retrieved record IDs, conclusions and exact source pins. This is one observed model run. The [end-to-end suite](evaluation.md) separately exercises the underlying tool and storage guarantees on every push.
