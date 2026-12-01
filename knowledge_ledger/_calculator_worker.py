"""One evaluation per process. Only this worker loads the embedded WebAssembly runtime."""

import json
import sys

# Serialize inside the guest. The only value transported out of Wasm is a
# bounded JSON string. Reject JS values that JSON.stringify silently coerces.
SERIALIZE = """
(value => {
    function check(item, depth) {
        if (depth > 64) throw Error("JSON nesting exceeds 64 levels");
        if (item === null || typeof item === "boolean" || typeof item === "string") return;
        if (typeof item === "number" && Number.isFinite(item) &&
            (!Number.isInteger(item) || Number.isSafeInteger(item))) return;
        if (typeof item !== "object") throw Error("return a JSON value");
        if (Array.isArray(item)) {
            for (const child of item) check(child, depth + 1);
        } else {
            const proto = Object.getPrototypeOf(item);
            if (proto !== Object.prototype && proto !== null) throw Error("return a plain JSON object");
            for (const child of Object.values(item)) check(child, depth + 1);
        }
    }
    check(value, 0);
    const encoded = JSON.stringify(value);
    if (typeof encoded !== "string" || encoded.length > 65536) throw Error("result exceeds JSON limit");
    return encoded;
})
"""


def main():
    try:
        from quickjs_rs import QuickJSError, Runtime
    except ImportError:
        return {"error": "calculator runtime unavailable; install the ledger's host dependencies"}
    request = json.load(sys.stdin.buffer)
    # The guest has no module loader, preopened directories or Python callables.
    # The parent enforces a second deadline around compilation and serialization.
    try:
        with Runtime(memory_limit=16 * 1024 * 1024, stack_limit=512 * 1024, clock=lambda: 0) as runtime:
            with runtime.new_context(timeout=0.5) as ctx:
                ctx.eval(request["source"] + "\n;void 0;", strict=True)
                input_literal = json.dumps(request["input_json"])
                encoded = ctx.eval(f"{SERIALIZE}(run(JSON.parse({input_literal})))", strict=True)
                if not isinstance(encoded, str) or len(encoded.encode("utf-8")) > 65_536:
                    return {"error": "calculator result exceeds 65536 bytes"}
                return {"output_json": encoded}
    except QuickJSError as error:
        message = str(error).splitlines()
        return {"error": "calculator failed: " + (message[0][:200] if message else type(error).__name__)}


if __name__ == "__main__":
    sys.stdout.buffer.write(json.dumps(main(), ensure_ascii=False).encode("utf-8"))
