"""Step 06.1 Verification: Startup Warm-Up, Origin/Rate-Limit Security & Sustained Concurrent Load."""
from __future__ import annotations

import asyncio
import json
import statistics
import time
import urllib.request
from pathlib import Path

import websockets

HEALTH_URL = "http://127.0.0.1:8005/api/v1/health"
WS_BASE = "ws://127.0.0.1:8005/api/v1/ws/voice"
OUT_JSON = Path(r"D:\Brain Magic\JAI_AI_Tutor_Voice_AI\docs\step06_1_results.json")


def wait_for_health(timeout_s: int = 45) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(HEALTH_URL, timeout=5) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8"))
        except Exception:
            time.sleep(1.0)
    raise RuntimeError("Backend did not become healthy in time.")


def pct(vals: list[float], p: float) -> float:
    s = sorted(vals)
    idx = max(0, min(len(s) - 1, int(len(s) * p) - 1))
    return round(s[idx], 2)


async def query(ws, q: str) -> tuple[bool, float]:
    t0 = time.perf_counter()
    await ws.send(json.dumps({"type": "text_input", "text": q, "language": "en-IN"}))
    got_r = got_a = False
    while True:
        m = json.loads(await asyncio.wait_for(ws.recv(), timeout=20))
        if m.get("event") == "assistant_response":
            got_r = True
        elif m.get("event") == "audio_output":
            got_a = True
            break
        elif m.get("event") == "error":
            break
    return (got_r and got_a), round((time.perf_counter() - t0) * 1000.0, 2)


async def run_sustained(concurrency: int, reqs_per_session: int = 5) -> dict:
    lats: list[float] = []
    errs = 0

    async def worker(wid: int):
        nonlocal errs
        sid = f"s61_load_{concurrency}_{wid}_{int(time.time())}"
        try:
            async with websockets.connect(f"{WS_BASE}/{sid}", close_timeout=5) as ws:
                _ = await asyncio.wait_for(ws.recv(), timeout=10)
                for _ in range(reqs_per_session):
                    ok, dt = await query(ws, "What are the Do's for Air Suspension?")
                    lats.append(dt)
                    if not ok:
                        errs += 1
                await ws.send(json.dumps({"type": "end_session"}))
                _ = await asyncio.wait_for(ws.recv(), timeout=5)
        except Exception:
            errs += 1

    t0 = time.perf_counter()
    await asyncio.gather(*(worker(i) for i in range(concurrency)))
    wall = max(0.001, time.perf_counter() - t0)
    total = concurrency * reqs_per_session
    return {
        "concurrency": concurrency,
        "reqs_per_session": reqs_per_session,
        "total_requests": total,
        "completed": len(lats),
        "errors": errs,
        "wall_s": round(wall, 3),
        "throughput_rps": round(len(lats) / wall, 2),
        "avg_ms": round(statistics.mean(lats), 2) if lats else 0,
        "p50_ms": pct(lats, 0.50) if lats else 0,
        "p95_ms": pct(lats, 0.95) if lats else 0,
        "p99_ms": pct(lats, 0.99) if lats else 0,
        "max_ms": round(max(lats), 2) if lats else 0,
    }


async def main():
    health = wait_for_health()
    print(f"HEALTH: warmed={health.get('embedding_warmed')} warmup_ms={health.get('embedding_warmup_ms')}")

    # 1. Measure VERY FIRST customer query latency after startup warm-up!
    async with websockets.connect(f"{WS_BASE}/s61_first_{int(time.time())}") as ws:
        _ = await asyncio.wait_for(ws.recv(), timeout=10)
        ok1, first_ms = await query(ws, "Tell me about Trailer Mechanical Suspension")
        ok2, second_ms = await query(ws, "What are the Do's for Air Suspension?")
        await ws.send(json.dumps({"type": "end_session"}))
        _ = await asyncio.wait_for(ws.recv(), timeout=5)
    print(f"FIRST_QUERY_MS={first_ms} SECOND_QUERY_MS={second_ms} OK={ok1 and ok2}")

    # 2. Disallowed Origin rejection test
    try:
        async with websockets.connect(
            f"{WS_BASE}/s61_bad_orig_{int(time.time())}",
            additional_headers={"Origin": "https://evil.example"},
        ):
            origin_rejected = False
    except Exception:
        origin_rejected = True

    # 3. Per-connection rate-limit test (send 105 pings rapidly)
    rate_limited = False
    async with websockets.connect(f"{WS_BASE}/s61_rl_{int(time.time())}") as ws:
        _ = await asyncio.wait_for(ws.recv(), timeout=10)
        for _ in range(110):
            await ws.send(json.dumps({"type": "ping"}))
        for _ in range(110):
            m = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
            if m.get("event") == "error" and "Rate limit" in str(m.get("message", "")):
                rate_limited = True
                break
        await ws.send(json.dumps({"type": "end_session"}))
    print(f"ORIGIN_REJECTED={origin_rejected} RATE_LIMITED={rate_limited}")

    # 4. Sustained concurrent load (1, 5, 10, 20 x 5 reqs each = 180 reqs)
    load = [await run_sustained(c, 5) for c in (1, 5, 10, 20)]
    for lr in load:
        print(f"SUSTAINED_{lr['concurrency']}: {lr['completed']}/{lr['total_requests']} err={lr['errors']} rps={lr['throughput_rps']} p50={lr['p50_ms']}ms p95={lr['p95_ms']}ms max={lr['max_ms']}ms")

    res = {
        "health": health,
        "cold_start_comparison": {
            "before_step06_first_query_ms": 16539.75,
            "startup_warmup_ms": health.get("embedding_warmup_ms"),
            "after_first_query_ms": first_ms,
            "after_second_query_ms": second_ms,
        },
        "security": {
            "disallowed_origin_rejected": origin_rejected,
            "rate_limit_enforced": rate_limited,
        },
        "sustained_load_matrix": load,
    }
    OUT_JSON.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(f"SAVED={OUT_JSON}")


if __name__ == "__main__":
    asyncio.run(main())
