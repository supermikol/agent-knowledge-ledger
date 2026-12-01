"""Qualify JSON and worker limits on a published calculator over one real reader connection."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from skill_calculators import call, cli, client, denied

SKILL = "sample-strip"
TEXT = """---
name: sample-strip
description: Calculate a sample-strip summary from supplied counts and labels.
---

Return the frame count, total ticks and labels for the supplied observing strip.
"""
SCRIPT = """let batches = 0;
function run(input) {
    if (typeof input !== "object" || input === null || Array.isArray(input)) return input;
    const samples = Array(input.samples).fill(input.reading);
    let ticks = 0;
    for (let frame = 0; frame < input.frames; frame++) ticks += input.ticksPerFrame;
    return {
        batch: ++batches,
        strip: [samples.length, { average: samples.reduce((a, b) => a + b, 0) / samples.length }],
        ticks,
        label: input.label.repeat(input.copies),
        usable: input.frames > 0
    };
}"""
SAMPLE = {"samples": 2, "reading": 1.5, "frames": 2, "ticksPerFrame": 3, "label": "A", "copies": 1}
EXPECTED = {"batch": 1, "strip": [2, {"average": 1.5}], "ticks": 6, "label": "A", "usable": True}


async def journey(db):
    cli(db, "init")
    async with client(db, "fixture-author", "field", "--allow-skill-authoring") as author:
        files = {"scripts/strip.js": SCRIPT, "examples/strip.json": json.dumps([
            {"input": SAMPLE, "expected": {**EXPECTED, "usable": 1}}
        ])}
        await denied(author, "create_skill_draft", "differs from expected", text=TEXT, files=files)
        files["examples/strip.json"] = json.dumps([{"input": SAMPLE, "expected": EXPECTED}])
        draft = await call(author, "create_skill_draft", text=TEXT, files=files)
        published = cli(db, "publish-skill-draft", "--id", SKILL, "--member", "fixture-author",
                        "--audience", "field", "--expected-digest", draft["digest"])
    ref = {"skill_id": SKILL, "revision": published["revision"], "path": "scripts/strip.js"}
    async with client(db, "strip-reader", "field") as reader:
        # JSON strings are valid top-level inputs, even when their contents look
        # like an encoded array or null. Preserve the literal MCP value and type.
        for literal in ("[1,2]", "null"):
            echo = await call(reader, "run_skill_script", **ref, input=literal)
            assert echo["output"] == literal, (literal, echo["output"])
        # This input is independent of the validating example: five frames x seven ticks = 35.
        live = {**SAMPLE, "samples": 3, "reading": 2.75, "frames": 5, "ticksPerFrame": 7,
                "label": "星", "copies": 2}
        expected = {"batch": 1, "strip": [3, {"average": 2.75}], "ticks": 35, "label": "星星", "usable": True}
        for changes, failure in [
            ({"label": "a" * 65_537}, "json exceeds"),
            ({"frames": 10_000_000_000}, "interrupted"),
            ({"samples": 30_000_000}, "out of memory"),
            ({"copies": 25_000}, "result exceeds"),  # 25k three-byte characters
            ({"samples": 0}, "return a json value"),  # undefined sample mean
            ({"reading": 2**53 + 1}, "safe integers"),
        ]:
            await denied(reader, "run_skill_script", failure, **ref, input={**live, **changes})
        for _ in range(2):
            answer = await call(reader, "run_skill_script", **ref, input=live)
            assert answer["digest"] == published["digest"]
            assert answer["output"] == expected and answer["output"]["usable"] is True


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ledger-sample-strip-") as tmp:
        asyncio.run(journey(Path(tmp) / "workspace.sqlite"))
    print("Verified runtime limits, nested JSON, example type checking and recovery on one MCP reader.")
