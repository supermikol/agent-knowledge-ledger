# An on-device agent takes the next shift

This example starts with a handoff written by a Codex agent. An operator has since added an observing decision that answers the previous shift’s open question. A Swift client asks Apple’s on-device model to recover the handoff, investigate the change and save its own note through the ledger’s MCP server.

## Run it

You need an Apple silicon Mac with macOS 26 or later, an available Apple Intelligence language model, a selected Xcode SDK containing FoundationModels, and Python 3.11 or later with SQLite FTS5. From the repository root, use the following commands with a virtual environment.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[mcp]'
.venv/bin/python examples/apple/run.py
```

The launcher compiles the Swift client and reconstructs the fictional database in a fresh temporary directory. The model runs locally and requires no provider credentials. The directory is removed when the launcher exits.

## What the client passes between stages

The first model context can discover, search and read records. The second receives the records actually opened in the first stage and investigates the unanswered question. The third receives both sets of opened records and can capture a handoff. The Python bridge sends each validated call through the public MCP interface. It assigns a short handle to each record and binds citations to the exact versions the model opened. Handles are local to the run. Stored citations contain the full record ID and digest.

During the recorded run the model first tried to cite records it had yet to open. The client rejected that write and the model corrected it. The runnable example constrains the capture tool’s citation choices to original sources the model opened during its investigation.

On completion the launcher reopens both notes and the cited decision through independent CLI processes. It checks that the model opened the outgoing note, opened the new decision and saved a separate handoff with that decision’s exact digest. It prints the submitted prose alongside the cited source so you can check the model’s interpretation. A run can fail to retrieve the right evidence or produce a misleading summary. Model output can vary with the installed operating system and model version.

To inspect the recorded run on any supported Python platform, use the [two-agent replay](../replay_collaboration.py) and [model receipt](../shift-continuation.json).
