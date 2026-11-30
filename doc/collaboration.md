# Picking up a teammate's work with another AI assistant

The outgoing observatory operator needed to brief the incoming shift lead. The lead needed to know which operating rules were settled, what the operator had left open, and whether anything had changed. The people and observatory are fictional. The two agents ran separately. The incoming agent received an isolated SQLite copy of the outgoing agent’s ledger with one new source added. It inherited the stored contribution and its source revisions. It started with a fresh conversation.

## What the outgoing operator left

The first operator asked Codex to check calibration in clear skies, frost and heavy rain. Codex found the adopted 45-minute clear-sky interval, the 15-minute frost exception and a 60-minute proposal still awaiting adoption. For rain, it found a night log describing an interrupted session. The log supplied no interval. Codex saved those findings and the open question, with four citations. [First agent's evidence](../examples/shift-handoff.json)

## What changed between shifts

A source owner contributed a new adopted decision to the shared ledger. The wet-weather register now called for a reference calibration every **20 minutes during heavy rain, while tracking continues**. The earlier handoff remained available, including its observation that the answer was unknown at the time.

## What the incoming shift lead received

The lead started a fresh session and asked their assistant to recover the previous shift's work, check current decisions and leave an update. The prompt supplied no prior conversation, handoff identifier, source identifiers or target interval.

For the incoming lead, an on-device Apple Foundation Models client used the same MCP interface. Its guide split the task into three steps. First the model recovered the previous contribution. Then it investigated the open question and wrote a follow-up. The client carried the actual text of records the model opened between steps. When the model chose an original source, the client attached the exact digest from that read. The fork includes the [Swift client and MCP adapter](../examples/apple/README.md). [Apple on-device model](https://developer.apple.com/documentation/foundationmodels/systemlanguagemodel)

The first two tool calls in the successful run discovered and opened Codex’s saved handoff. The model then opened the newly adopted rain rule and wrote a separate note. Its update gave the **20-minute interval only while tracking continues**. A fresh database read verified both contributions and the new note’s citation to the wet-weather register. [Incoming agent's evidence](../examples/shift-continuation.json)

**What it took to succeed.** Three earlier attempts failed to produce a verified handoff. One treated the previous summary as authority. Another carried an unsupported condition forward. In the successful run, the client passed original evidence between steps and rejected a citation the agent had not opened. The model corrected the citation and the ledger returned a save receipt. The saved prose includes a temporary reference, `r6`. The durable citation is the full source ID and revision digest stored alongside it. The trace documents one successful guided run; the earlier attempts matter when interpreting its reliability.

## Try the same transfer

From a clone, run the replay using Python 3.11+ with SQLite FTS5.

```sh
python3 examples/replay_collaboration.py
```

It reconstructs the two observed contributions, verifies each source revision, and checks that both notes survive retrieval from a new process. You can also connect two agents to the same local ledger and ask the incoming agent the question in the second trace. [Agent setup](agent-client.md)

The shared object in this example is the handoff and its evidence. Each assistant has its own chat and connection. The model run used two fictional roles on one machine. A separate OpenSSH check used two distinct keys and server-bound audiences. Both connections could recover a shared handoff, while only the reviewer could open the restricted source. [Connect two teammates through a shared host](shared-host.md)
