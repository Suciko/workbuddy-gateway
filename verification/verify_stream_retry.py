"""Behavioural test for the P1-7 fix: extract the REAL patched SSEConnectionManager
from codebuddy_router.py and verify retry semantics."""
import asyncio, logging, re, sys
import httpx

import os
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROUTER = os.path.join(_HERE, "..", "src", "codebuddy_router.py")
src = open(_ROUTER, encoding="utf-8").read()
m = re.search(r"class SSEConnectionManager:.*?(?=\nclass )", src, re.S)
assert m, "could not locate SSEConnectionManager"

ns = {"httpx": httpx, "asyncio": asyncio, "logger": logging.getLogger("t")}
emitted_errors = []
def format_sse_error(msg, kind):
    emitted_errors.append((kind, msg))
    return f"data: {{\"error\":\"{kind}\"}}\n\n"
ns["format_sse_error"] = format_sse_error
exec(m.group(0), ns)
SSEConnectionManager = ns["SSEConnectionManager"]

passed = failed = 0
def check(name, cond, detail=""):
    global passed, failed
    if cond: print(f"  ✓ {name}"); passed += 1
    else: print(f"  ✗ {name}\n      {detail}"); failed += 1

async def main():
    # --- Case 1: failure AFTER partial output -> must NOT replay ---
    calls = {"n": 0}
    async def flaky_midstream():
        calls["n"] += 1
        yield "data: chunk-A\n\n"
        yield "data: chunk-B\n\n"
        raise httpx.ReadTimeout("boom mid-stream")

    emitted_errors.clear()
    mgr = SSEConnectionManager(max_retries=3, retry_delay=0.01)
    out = [c async for c in mgr.stream_with_retry(flaky_midstream)]

    check("mid-stream failure does not re-invoke upstream", calls["n"] == 1,
          f"upstream called {calls['n']}x -> response would be duplicated")
    payload = "".join(out)
    check("client receives each chunk exactly once",
          payload.count("chunk-A") == 1 and payload.count("chunk-B") == 1,
          f"chunk-A x{payload.count('chunk-A')}, chunk-B x{payload.count('chunk-B')}")
    check("an explicit interruption error is surfaced",
          any(k == "stream_interrupted" for k, _ in emitted_errors),
          f"errors={emitted_errors}")

    # --- Case 2: failure BEFORE any output -> retry is still allowed ---
    calls2 = {"n": 0}
    async def fails_then_works():
        calls2["n"] += 1
        if calls2["n"] == 1:
            raise httpx.ConnectError("cannot connect")
        yield "data: recovered\n\n"
        return

    emitted_errors.clear()
    mgr2 = SSEConnectionManager(max_retries=3, retry_delay=0.01)
    out2 = "".join([c async for c in mgr2.stream_with_retry(fails_then_works)])
    check("pre-output failure still retries and recovers",
          calls2["n"] == 2 and "recovered" in out2,
          f"calls={calls2['n']}, out={out2!r}")

    # --- Case 3: clean stream is untouched ---
    async def clean():
        yield "data: one\n\n"
        yield "data: [DONE]\n\n"
    out3 = "".join([c async for c in SSEConnectionManager(2, 0.01).stream_with_retry(clean)])
    check("healthy stream passes through unchanged", out3 == "data: one\n\ndata: [DONE]\n\n", repr(out3))

asyncio.run(main())
print(f"\n{passed} passed, {failed} failed\n")
sys.exit(1 if failed else 0)
