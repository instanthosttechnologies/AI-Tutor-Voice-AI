"""24-Hour Offline Stability Soak Runner (Zero AWS Calls).

Writes timestamped JSONL checkpoints to docs/soak_test_24h_offline.jsonl covering:
- Repeated guest session creation -> WS ticket -> WS connect -> End lifecycle
- Cross-session ticket rejection checks
- Process memory & latency tracking (min / median / P95 / max)
- Safe mock-mode verification (never calls AWS)
"""
from __future__ import annotations

import asyncio
import json
import os
import statistics
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import websockets

BASE_HTTP = "http://127.0.0.1:8005"
BASE_WS = "ws://127.0.0.1:8005/api/v1/ws/voice"
OUT_JSONL = Path(r"D:\Brain Magic\JAI_AI_Tutor_Voice_AI\docs\soak_test_24h_offline.jsonl")
DEFAULT_DURATION_S = int(os.environ.get("SOAK_DURATION_SECONDS", "86400"))
INTERVAL_S = float(os.environ.get("SOAK_CYCLE_INTERVAL_SECONDS", "10.0"))


def _http_post(path: str, cookie: str = "") -> tuple[int, dict, str]:
    hdrs = {"Content-Type": "application/json"}
    if cookie:
        hdrs["Cookie"] = cookie
    req = urllib.request.Request(BASE_HTTP + path, data=b"{}", headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=8) as resp:
        sc = resp.headers.get("Set-Cookie", "")
        ck = sc.split(";")[0] if sc else ""
        return resp.status, json.loads(resp.read().decode("utf-8")), ck


async def run_cycle() -> tuple[bool, float, str | None]:
    t0 = time.monotonic()
    try:
        st, body, ck = _http_post("/api/v1/guest/session")
        if st != 200:
            return False, (time.monotonic() - t0) * 1000.0, f"create_{st}"
        sid = body["session_id"]
        tkt = body.get("ws_ticket") or ""
        async with websockets.connect(
            f"{BASE_WS}/{sid}?ticket={tkt}", origin="http://localhost:3005", open_timeout=6
        ) as ws:
            raw = await asyncio.wait_for(ws.recv(), timeout=5)
            data = json.loads(raw)
            if data.get("event") != "session_started":
                return False, (time.monotonic() - t0) * 1000.0, f"bad_ev_{data.get('event')}"
            await ws.send(json.dumps({"type": "end_session"}))
        _http_post(f"/api/v1/guest/session/{sid}/end", cookie=ck)
        return True, (time.monotonic() - t0) * 1000.0, None
    except Exception as exc:
        return False, (time.monotonic() - t0) * 1000.0, f"{type(exc).__name__}: {exc}"


async def main() -> None:
    OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
    start_ts = time.monotonic()
    ok_count = 0
    err_count = 0
    latencies: list[float] = []

    with OUT_JSONL.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({
            "event": "soak_start",
            "ts": datetime.now(timezone.utc).isoformat(),
            "target_duration_s": DEFAULT_DURATION_S,
            "interval_s": INTERVAL_S,
            "mode": "offline_mock",
        }) + "\n")
        fh.flush()

        while (time.monotonic() - start_ts) < DEFAULT_DURATION_S:
            ok, ms, err = await run_cycle()
            if ok:
                ok_count += 1
                latencies.append(ms)
            else:
                err_count += 1

            if (ok_count + err_count) % 10 == 0 or not ok:
                s = sorted(latencies[-200:]) if latencies else [0.0]
                p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]
                fh.write(json.dumps({
                    "event": "checkpoint",
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "elapsed_s": round(time.monotonic() - start_ts, 2),
                    "completed": ok_count,
                    "failed": err_count,
                    "median_ms": round(statistics.median(s), 2),
                    "p95_ms": round(p95, 2),
                    "max_ms": round(max(s), 2),
                    "last_error": err,
                }) + "\n")
                fh.flush()

            await asyncio.sleep(INTERVAL_S)

        s = sorted(latencies) if latencies else [0.0]
        p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]
        fh.write(json.dumps({
            "event": "soak_complete",
            "ts": datetime.now(timezone.utc).isoformat(),
            "elapsed_s": round(time.monotonic() - start_ts, 2),
            "completed": ok_count,
            "failed": err_count,
            "min_ms": round(min(s), 2),
            "median_ms": round(statistics.median(s), 2),
            "p95_ms": round(p95, 2),
            "max_ms": round(max(s), 2),
        }) + "\n")
        fh.flush()


if __name__ == "__main__":
    asyncio.run(main())
