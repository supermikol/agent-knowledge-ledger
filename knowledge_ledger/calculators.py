"""Validate a skill's companion files and evaluate JSON calculators in a fresh worker."""

import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryFile
from threading import Timer

IO_LIMIT = 65_536
MAX_SAFE_INTEGER = 2**53 - 1
STEM = r"[a-z0-9][a-z0-9_-]{0,63}"
FILE_PATH = re.compile(
    rf"scripts/{STEM}\.js|examples/{STEM}\.json|references/{STEM}\.(?:md|txt)"
)


def _json_text(value):
    """Reject ambiguous or lossy values before crossing the JavaScript number boundary."""
    def check(item, depth):
        if depth > 64:
            raise ValueError("JSON nesting exceeds 64 levels")
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise ValueError("JSON object keys must be strings")
                check(child, depth + 1)
        elif isinstance(item, list):
            for child in item:
                check(child, depth + 1)
        elif type(item) in (float, int):
            if not math.isfinite(item) or (item % 1 == 0 and abs(item) > MAX_SAFE_INTEGER):
                raise ValueError("use finite JSON numbers and JavaScript-safe integers")
        elif item is not None and not isinstance(item, (bool, str)):
            raise ValueError("supply a JSON value")

    try:
        check(value, 0)
        text = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        if len(text.encode("utf-8")) > IO_LIMIT:
            raise ValueError("calculator JSON exceeds 65536 bytes")
        return text
    except (OverflowError, RecursionError, UnicodeError) as error:
        raise ValueError("invalid or oversized calculator JSON") from error


def run_calculator(source, input):
    if not isinstance(source, str) or not source or len(source.encode("utf-8")) > IO_LIMIT:
        raise ValueError("calculator source must contain 1–65536 UTF-8 bytes")
    request = json.dumps({"source": source, "input_json": _json_text(input)}).encode()
    worker = Path(__file__).with_name("_calculator_worker.py").resolve()
    # Do not pass the ledger process's credentials, environment, or open handles.
    environment = {"RAYON_NUM_THREADS": "1"}
    if os.name == "nt":
        environment["SystemRoot"] = os.environ["SystemRoot"]
    # Use a finite input file so a child that stalls while starting cannot
    # block the parent in a pipe write. Independently cap its entire reply.
    max_reply = 2 * IO_LIMIT + 256
    with TemporaryFile() as incoming:
        incoming.write(request)
        incoming.seek(0)
        with subprocess.Popen(
            [sys.executable, "-IB", str(worker)], stdin=incoming, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=environment, cwd=worker.parent, close_fds=True,
        ) as process:
            deadline = Timer(5, process.kill)
            deadline.start()
            try:
                wire = process.stdout.read(max_reply + 1)
                if len(wire) > max_reply:
                    process.kill()
                    raise ValueError("calculator worker exceeded its reply limit")
                if process.wait() or not wire:
                    raise ValueError("calculator worker stopped before returning a result (time or resource limit)")
            finally:
                deadline.cancel()
    reply = json.loads(wire)
    if "error" in reply:
        raise ValueError(reply["error"])
    result = json.loads(reply["output_json"])
    _json_text(result)
    return result


def _same_json(left, right):
    # Python normally treats True as equal to 1, including inside lists and dicts.
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_same_json(left[k], right[k]) for k in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_same_json(a, b) for a, b in zip(left, right))
    if type(left) in (int, float) and type(right) in (int, float):
        return left == right
    return type(left) is type(right) and left == right


def _unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON object key")
    return result


def validate_bundle(text, files):
    """Check all declared examples before persisting or publishing a skill."""
    if not isinstance(files, dict) or len(files) > 24:
        raise ValueError("supply a mapping with up to 24 companion files")
    total = len(text.encode("utf-8"))
    scripts, examples = {}, {}
    count = 0
    for path, content in files.items():
        if not isinstance(path, str) or not FILE_PATH.fullmatch(path):
            raise ValueError("use scripts/name.js, examples/name.json or references/name.md (.txt also allowed)")
        if not isinstance(content, str) or "\0" in content:
            raise ValueError(f"{path} must contain UTF-8 text")
        size = len(content.encode("utf-8"))
        total += size
        if size > IO_LIMIT or total > 524_288:
            raise ValueError("companion file exceeds 65536 bytes or bundle exceeds 524288 bytes")
        directory, filename = path.split("/")
        name = filename.rsplit(".", 1)[0]
        if directory == "scripts":
            scripts[name] = content
        elif directory == "examples":
            try:
                cases = json.loads(content, object_pairs_hook=_unique_keys)
            except (ValueError, RecursionError) as error:
                raise ValueError(f"{path} must contain valid JSON: {error}") from error
            if not isinstance(cases, list) or not cases:
                raise ValueError(f"{path} must contain a nonempty array of input/expected pairs")
            count += len(cases)
            if count > 8:
                raise ValueError("provide at most eight examples across the bundle")
            examples[name] = cases
    if scripts.keys() != examples.keys():
        raise ValueError("each script needs a matching examples/name.json and vice versa")
    for name, cases in examples.items():
        for number, case in enumerate(cases, 1):
            try:
                if not isinstance(case, dict) or case.keys() != {"input", "expected"}:
                    raise ValueError("supply an input and expected value")
                _json_text(case["expected"])
                result = run_calculator(scripts[name], case["input"])
                if not _same_json(result, case["expected"]):
                    raise ValueError("calculator result differs from expected")
            except ValueError as error:
                raise ValueError(f"examples/{name}.json case {number}: {error}") from error
