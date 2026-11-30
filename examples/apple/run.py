"""Run the synthetic shift continuation with Apple's on-device model and the public MCP server."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent))
from replay_handoff import command, replay


def prerequisites():
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise ValueError("This live model example requires a Mac with Apple silicon.")
    if int(platform.mac_ver()[0].split(".")[0]) < 26 or not shutil.which("xcrun"):
        raise ValueError("This example requires macOS 26+ and a selected Xcode SDK containing FoundationModels.")
    if importlib.util.find_spec("mcp") is None:
        raise ValueError("Install the MCP extra in this Python environment with: python -m pip install -e '.[mcp]'")


def opened(directory, stage, record):
    visible = directory / f"opened-{stage}.json"
    handles = json.loads((directory / "handles.json").read_text())
    return any(handles[key].get("record_id") == record["record_id"] and
               handles[key].get("digest") == record["digest"]
               for key in json.loads(visible.read_text()))


def run(directory):
    sample = json.loads((HERE.parent / "shift-continuation.json").read_text())
    database = directory / "run.sqlite"
    prior = replay(database)
    source = sample["operator_source"]
    source_file = directory / "operator.json"
    source_file.write_text(json.dumps([source]))
    command(database, "apply", "--file", str(source_file))
    current = command(database, "read", "--id", source["record_id"])
    (directory / "prompt.txt").write_text(sample["prompt"])

    binary = directory / "recipient"
    subprocess.run(["xcrun", "swiftc", "-parse-as-library", "-target", "arm64-apple-macos26.0",
                    "-module-cache-path", str(directory / "swift-modules"),
                    str(HERE / "Recipient.swift"), "-o", str(binary)], cwd=directory, check=True)
    print("\nRunning the on-device model against the fictional ledger …", flush=True)
    subprocess.run([str(binary), sys.executable, str(HERE / "bridge.py"), str(directory)],
                   cwd=directory, check=True, timeout=240)

    # A model can report success after a tool rejected its write. Ask the ledger.
    receipt = directory / "saved.json"
    if not receipt.exists():
        raise ValueError("The model finished without a successful capture.")
    submitted = json.loads(receipt.read_text())
    saved = command(database, "read", "--id", submitted["record_id"], "--digest", submitted["digest"])
    if saved["record_id"] == prior["record_id"] or any(saved[k] != submitted[k] for k in submitted):
        raise ValueError("Independent readback did not find the separate note as submitted.")
    prior_now = command(database, "read", "--id", prior["record_id"])
    if prior_now["digest"] != prior["digest"] or not opened(directory, 1, prior):
        raise ValueError("The recovered note did not match the outgoing agent’s handoff.")
    pin = {"record_id": current["record_id"], "digest": current["digest"]}
    if pin not in saved["citations"] or not opened(directory, 2, current):
        raise ValueError("The saved note did not cite the new decision opened by the model.")
    print("\nRead back from the ledger")
    print(saved["body"])
    for ref in saved["citations"]:
        cited = command(database, "read", "--id", ref["record_id"], "--digest", ref["digest"])
        print(f"\n{cited['title']} · revision {cited['revision']} · {cited['status']}\n{cited['body']}")
    print(f"\nVerified distinct handoff and exact source citations: {saved['record_id']}")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        prerequisites()
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        with tempfile.TemporaryDirectory(prefix="ledger-apple-") as workspace:
            run(Path(workspace))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Example did not complete: {error}", file=sys.stderr)
        sys.exit(1)
