"""Standalone 30-Minute Wall-Clock Local Stability Soak Test (Offline Mock Mode).

Supports both unauthenticated local dev (`AUTH_ENABLED=false`) and authenticated
mode (`AUTH_ENABLED=true`) via environment variables:
  SOAK_EMAIL=<email>
  SOAK_PASSWORD=<password>
  SOAK_API_BASE=http://127.0.0.1:8005/api/v1
  SOAK_WS_BASE=ws://127.0.0.1:8005/api/v1/ws/voice

Zero hardcoded credentials. Zero AWS calls. Zero DB edits.
Writes periodic JSONL records to: docs/soak_test_30min.jsonl
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import time
from pathlib import Path
from typing import Optional

import urllib.request
import urllib.error
import websockets

API_BASE = os.environ.get("SOAK_API_BASE", "http://127.0.0.1:8005/api/v1").rstrip("/")
WS_BASE = os.environ.get("SOAK_WS_BASE", "ws://127.0.0.1:8005/api/v1/ws/voice").rstrip("/")
LOG_FILE = Path(r"D:\Brain Magic\JAI_AI_Tutor_Voice_AI\docs\soak_test_30min.jsonl")
DURATION_S = int(os.environ.get("SOAK_DURATION_S", "1800"))
QUESTIONS = [
    ("What are the Do's for Air Suspension?", "en-IN"),
    ("ट्रेलर एक्सल की जांच कैसे करें?", "hi-IN"),
    ("Preventive maintenance schedule for Mechanical Suspension", "en-IN"),
]


def _log(record: dict) -> None:
    record["ts_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _post_json(url: str, body: dict, bearer: Optional[str] = None) -> dict:
    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _login_if_configured() -> tuple[Optional[str], Optional[str]]:
    email = os.environ.get("SOAK_EMAIL", "").strip()
    password = os.environ.get("SOAK_PASSWORD", "")
    if not email or not password:
        return None, None
    res = _post_json(f"{API_BASE}/auth/login", {"email": email, "password": password})
    return res["access_token"], res["refresh_token"]


def _acquire_ticket(access_token: str, refresh_token: Optional[str], session_id: str) -> tuple[str, str, Optional[str]]:
    try:
        t = _post_json(f"{API_BASE}/auth/ws-ticket", {"session_id": session_id}, bearer=access_token)
        return t["ticket"], access_token, refresh_token
    except urllib.error.HTTPError as exc:
        if exc.code == 401 and refresh_token:
            ref = _post_json(f"{API_BASE}/auth/refresh", {"refresh_token": refresh_token})
            access_token, refresh_token = ref["access_token"], ref["refresh_token"]
            t = _post_json(f"{API_BASE}/auth/ws-ticket", {"session_id": session_id}, bearer=access_token)
            return t["ticket"], access_token, refresh_token
        raise


async def main() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    require_auth = os.environ.get("SOAK_REQUIRE_AUTH", "true").strip().lower() != "false"
    access_token, refresh_token = _login_if_configured()
    auth_mode = bool(access_token)
    if require_auth and not auth_mode:
        raise RuntimeError(
            "Refusing to run unauthenticated soak test: set SOAK_EMAIL and SOAK_PASSWORD "
            "(or set SOAK_REQUIRE_AUTH=false explicitly for legacy local dev)."
        )
    start = time.monotonic()
    cycles = 0
    errors = 0
    _log({"event": "soak_start", "duration_target_s": DURATION_S, "auth_mode": auth_mode})

    try:
        while (time.monotonic() - start) < DURATION_S:
            sid = f"soak_{int(time.time())}_{cycles}"
            t0 = time.perf_counter()
            try:
                ws_url = f"{WS_BASE}/{sid}"
                if auth_mode and access_token:
                    ticket, access_token, refresh_token = _acquire_ticket(access_token, refresh_token, sid)
                    ws_url = f"{ws_url}?ticket={ticket}"
                async with websockets.connect(ws_url, close_timeout=5) as ws:
                    _ = await asyncio.wait_for(ws.recv(), timeout=10)
                    q, lang = QUESTIONS[cycles % len(QUESTIONS)]
                    await ws.send(json.dumps({"type": "text_input", "text": q, "language": lang}))
                    while True:
                        m = json.loads(await asyncio.wait_for(ws.recv(), timeout=20))
                        if m.get("event") in ("audio_output", "error"):
                            break
                    await ws.send(json.dumps({"type": "end_session"}))
                    _ = await asyncio.wait_for(ws.recv(), timeout=5)
                lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                cycles += 1
                if cycles % 10 == 0:
                    _log({
                        "event": "progress",
                        "elapsed_s": round(time.monotonic() - start, 1),
                        "cycles": cycles,
                        "errors": errors,
                        "last_latency_ms": lat_ms,
                    })
            except Exception as exc:
                errors += 1
                _log({"event": "error", "cycle": cycles, "error": str(exc)})
            await asyncio.sleep(5.0)
    finally:
        if auth_mode and access_token:
            try:
                _post_json(f"{API_BASE}/auth/logout", {"refresh_token": refresh_token or ""}, bearer=access_token)
            except Exception:
                pass

    elapsed = round(time.monotonic() - start, 1)
    _log({"event": "soak_complete", "elapsed_s": elapsed, "cycles": cycles, "errors": errors, "auth_mode": auth_mode})
    print(f"SOAK_COMPLETE elapsed_s={elapsed} cycles={cycles} errors={errors} auth_mode={auth_mode} log={LOG_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
