# Calculator execution on the ledger host

A calculator defines a synchronous JavaScript function named `run`. It receives one JSON value and returns one JSON value. For example, `function run(input) { return { minutes: input.frames * input.minutesPerFrame }; }` returns `{"minutes":21}` for `{"frames":7,"minutesPerFrame":3}`. Supply all measurements as input. The ledger operator installs the runtime on the host. A reader invokes a specific published script by skill ID, revision and relative path.

## Boundaries to qualify

| Possible failure | Observable check |
| --- | --- |
| A previously working text-only server cannot run a calculator. | On the original release, read a published text procedure and attempt the new run tool over the same MCP connection. The procedure reads successfully and the server reports an unknown tool. |
| An author saves an example with the wrong answer, the wrong JSON type, or no matching script. | Submit each invalid bundle through the authoring tool. Check that the draft still has its previous contents. |
| A computation uses state or host resources its caller did not supply. | Run a stateful example twice. Each invocation starts fresh. An environment inspection inside ordinary JavaScript finds no filesystem, network, module loader, or process APIs. |
| A runaway computation exhausts the ledger process or ties up later readers. | Run a finite ordinary example, request a deliberately over-budget calculation, then run the original example again on the same connection. |
| Truncation or serialization changes a result silently. | Check JSON types, reject non-finite numbers and oversized input/output, and compare a successful result with an independent hand calculation. |

The pre-feature MCP check at `3ac898f` published and read the fictional `shift-briefing` text method, then received `Unknown tool: run_skill_script` from that same server.

## File and value limits

Supply the method as `SKILL.md`. Its existing 256,000-byte limit still applies. Pass companion files as a mapping from relative path to UTF-8 text. Use lowercase ASCII basenames up to 64 characters, beginning with a letter or digit and optionally containing hyphens or underscores. Every `scripts/window.js` needs its own `examples/window.json`. For the example above the matching file contains:

```json
[{"input":{"frames":7,"minutesPerFrame":3},"expected":{"minutes":21}}]
```

Put supporting Markdown or plain text under `references/`. A bundle accepts up to 24 companion files, 65,536 UTF-8 bytes per companion, 524,288 bytes of content overall, and eight examples in total. The host runs every example in a fresh worker. A missing pair, mismatching value or mismatching JSON type rejects the proposed bundle. Each example demonstrates only the supplied case.

Input and output each allow 65,536 bytes of compact UTF-8 JSON and 64 levels of nesting. Use finite numbers and integer magnitudes at most 9,007,199,254,740,991. Represent larger identifiers as strings. Return strings, booleans, null, numbers, arrays, or plain objects. Exceptions and budget failures return a tool error.

## Host isolation and verification

The host starts an isolated Python child for each calculation. QuickJS-NG interprets the source inside WebAssembly through Wasmtime. The guest has a fresh global environment, 16 MiB of JavaScript heap, a 512 KiB stack and a 0.5-second deadline per evaluation. The host ends the entire child after five seconds including startup. The worker starts with closed inherited handles and a minimal environment. The integration registers no host functions, module loader or preopened directories. It passes only the calculator source and supplied JSON. There is no application database or model API inside the guest. The embedding package is experimental. Keep the host interpreter and Wasmtime dependencies maintained. [Runtime and security model](https://pypi.org/project/quickjs-rs/0.3.0/)

On macOS arm64 and CPython 3.12, the host worker returned 21 minutes for the seven-frame input. Two independent calls to a calculator with a mutable counter each started at one. The guest reported `undefined` for `process`, `require`, `fetch` and `Deno`. A finite loop beyond its time budget returned an interruption. A large array allocation returned an out-of-memory error. Oversized input, oversized output, an asynchronous result and a non-finite result each failed. A subsequent ordinary calculation returned 21 minutes again. This exercised the local worker with quickjs-rs 0.3.0 and Wasmtime 51.0.0.

The guest clock is fixed at the Unix epoch. A fresh invocation also resets its pseudorandom sequence. The JavaScript heap limit covers guest allocations. Wasmtime and the Python process have their own startup and memory overhead. The parent enforces a byte limit on the entire worker reply independently of the guest's output validation.

Run `.venv/bin/python evals/calculator_limits.py` from the checkout. The check submits examples through an author MCP connection, publishes the reviewed draft through the CLI, and exercises the published script through one reader. The final independent case expects five frames of seven ticks each and a sample average of 2.75. It must succeed twice after the time, memory, JSON and size failures with a fresh counter each time.

The MCP run also preserves top-level strings such as `"[1,2]"` and `"null"`. Before correcting the SDK argument conversion, the first string reached the worker as an array. The published echo case now returns the original string for both inputs. A separate clean CPython 3.12 environment installed the built 0.3.0 wheel with its MCP extra, initialized a ledger, published a text skill and ran the packaged worker from outside the source checkout. Its independent input of 1.5 hours returned 90 minutes.
