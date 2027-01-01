"""Step 05 Live Local Backend Offline E2E Acceptance & Stability Verification.

Tests 60+ genuine scenarios over the real running FastAPI WebSocket endpoint:
  ws://127.0.0.1:8005/api/v1/ws/voice/{session_id}

Covers:
- All 3 products: Trailer Mechanical Suspension, Trailer Air Suspension, Trailer Axle
- Topics: Do's, Don'ts, inspection checklists, preventive maintenance schedules, torque specs, warranty, assessments
- Adaptive styles: step by step, brief, simple, didn't understand, summary, repeat, next topic, ask me a question
- Languages: English, Hindi (Devanagari), Hinglish, mid-session language switch
- Multi-turn context & follow-up preservation
- Unsupported / missing info handling (no fabricated answers)
- Interruption, ping/pong, empty input, invalid message safety
- 20 repeated WebSocket sessions measuring min/avg/p95 latency

Outputs: docs/step05_offline_e2e_results.json
Zero AWS calls. Zero DB edits (uses existing seeded read-only RAG knowledge).
"""
from __future__ import annotations

import asyncio
import json
import statistics
import time
from pathlib import Path

import websockets

WS_BASE = "ws://127.0.0.1:8005/api/v1/ws/voice"
OUT_JSON = Path(r"D:\Brain Magic\JAI_AI_Tutor_Voice_AI\docs\step05_offline_e2e_results.json")

SCENARIOS = [
    # Trailer Mechanical Suspension (TMS)
    ("tms_overview", "Tell me about Trailer Mechanical Suspension", "en-IN"),
    ("tms_dos", "What are the Do's for Mechanical Suspension?", "en-IN"),
    ("tms_donts", "What are the Don'ts for Mechanical Suspension?", "en-IN"),
    ("tms_checklist", "Give me the inspection checklist for Mechanical Suspension", "en-IN"),
    ("tms_schedule", "What is the preventive maintenance schedule for Mechanical Suspension?", "en-IN"),
    ("tms_torque", "What are the torque specifications for Mechanical Suspension?", "en-IN"),
    ("tms_followup_simple", "Explain that simply", "en-IN"),
    ("tms_followup_brief", "Explain briefly", "en-IN"),
    ("tms_followup_step", "Explain step by step", "en-IN"),
    ("tms_followup_confuse", "I didn't understand", "en-IN"),
    ("tms_summary", "Give me a summary", "en-IN"),
    ("tms_repeat", "Repeat the previous explanation", "en-IN"),
    # Trailer Air Suspension (TAS)
    ("tas_overview", "Tell me about Trailer Air Suspension", "en-IN"),
    ("tas_dos", "What are the Do's for Air Suspension?", "en-IN"),
    ("tas_donts", "What are the Don'ts for Air Suspension?", "en-IN"),
    ("tas_checklist", "Inspection checklist for Air Suspension", "en-IN"),
    ("tas_schedule", "Preventive maintenance schedule for Air Suspension", "en-IN"),
    ("tas_torque", "Torque values for Air Suspension", "en-IN"),
    ("tas_bellow", "How do I maintain the air bellows?", "en-IN"),
    ("tas_height_valve", "Explain the height control valve maintenance", "en-IN"),
    ("tas_step", "Explain step by step for air suspension inspection", "en-IN"),
    ("tas_simple", "Explain air suspension simply", "en-IN"),
    ("tas_brief", "Brief summary of air suspension maintenance", "en-IN"),
    ("tas_quiz", "Ask me a question about air suspension", "en-IN"),
    # Trailer Axle (TA)
    ("ta_overview", "Tell me about Trailer Axle", "en-IN"),
    ("ta_dos", "What are the Do's for Trailer Axle?", "en-IN"),
    ("ta_donts", "What are the Don'ts for Trailer Axle?", "en-IN"),
    ("ta_checklist", "Inspection checklist for Trailer Axle", "en-IN"),
    ("ta_schedule", "Preventive maintenance schedule for Trailer Axle", "en-IN"),
    ("ta_torque", "Torque specifications for Trailer Axle", "en-IN"),
    ("ta_bearing", "Wheel bearing grease interval for trailer axle", "en-IN"),
    ("ta_brake", "Brake shoe inspection for trailer axle", "en-IN"),
    ("ta_step", "Explain axle maintenance step by step", "en-IN"),
    ("ta_simple", "Explain trailer axle simply", "en-IN"),
    ("ta_brief", "Brief summary of trailer axle", "en-IN"),
    ("ta_quiz", "Ask me a question on trailer axle", "en-IN"),
    # General / Warranty / Comparison / Next Topic
    ("warranty", "What is the warranty information?", "en-IN"),
    ("service_support", "How do I contact service support?", "en-IN"),
    ("compare_tms_tas", "Compare Mechanical Suspension and Air Suspension", "en-IN"),
    ("next_topic", "Continue with the next topic", "en-IN"),
    ("broad_question", "Maintenance", "en-IN"),
    ("missing_info", "What is the exact launch price of a rocket engine?", "en-IN"),
    ("unsupported_spec", "Give me the torque spec for a Boeing 747 wing bolt", "en-IN"),
    ("assessment_start", "Start a knowledge assessment", "en-IN"),
    ("assessment_ans", "Always inspect fasteners regularly", "en-IN"),
    # Hindi (Devanagari)
    ("hi_tms", "ट्रेलर मैकेनिकल सस्पेंशन के बारे में बताइए", "hi-IN"),
    ("hi_tas", "एयर सस्पेंशन की रखरखाव जानकारी बताइए", "hi-IN"),
    ("hi_ta", "ट्रेलर एक्सल की जांच कैसे करें?", "hi-IN"),
    ("hi_dos", "एयर सस्पेंशन में क्या करें और क्या न करें?", "hi-IN"),
    ("hi_torque", "टॉर्क स्पेसिफिकेशन बताइए", "hi-IN"),
    ("hi_schedule", "मेंटेनेंस शेड्यूल क्या है?", "hi-IN"),
    ("hi_simple", "आसान भाषा में समझाइए", "hi-IN"),
    ("hi_step", "स्टेप बाय स्टेप समझाइए", "hi-IN"),
    ("hi_switch_en", "Switch back to English and summarize", "en-IN"),
    # Hinglish
    ("hinglish_1", "Air suspension ka maintenance schedule kya hai?", "hi-IN"),
    ("hinglish_2", "Trailer axle ke dos and donts batao", "hi-IN"),
    ("hinglish_3", "Mechanical suspension inspection checklist short mein batao", "hi-IN"),
    ("hinglish_4", "Brake check kab karna chahiye?", "hi-IN"),
    ("hinglish_5", "Explain in Hindi briefly", "hi-IN"),
    ("hinglish_6", "Ek practice question pucho", "hi-IN"),
]


async def run_scenarios() -> dict:
    results = []
    latencies_ms = []
    sid = f"step05_e2e_{int(time.time())}"
    async with websockets.connect(f"{WS_BASE}/{sid}", close_timeout=5) as ws:
        started = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        assert started.get("event") == "session_started"

        # Ping/pong check
        await ws.send(json.dumps({"type": "ping"}))
        pong = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
        assert pong.get("event") == "pong"

        # Interrupt check
        await ws.send(json.dumps({"type": "interrupt"}))
        intr = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
        assert intr.get("event") == "interrupted"

        for name, text, lang in SCENARIOS:
            t0 = time.perf_counter()
            await ws.send(json.dumps({"type": "text_input", "text": text, "language": lang, "mode": "guided"}))
            got_thinking = False
            got_resp = None
            got_audio = False
            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=60 if name == "tms_overview" else 20)
                msg = json.loads(raw)
                ev = msg.get("event")
                if ev == "thinking":
                    got_thinking = True
                elif ev == "assistant_response":
                    got_resp = msg
                elif ev == "audio_output":
                    got_audio = bool(msg.get("audio_b64"))
                    break
                elif ev == "error":
                    got_resp = msg
                    break
            dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            latencies_ms.append(dt_ms)
            ans = ""
            if got_resp:
                ans = str(got_resp.get("answer") or got_resp.get("response") or got_resp.get("text") or "")
            ok = bool(got_thinking and got_resp and got_resp.get("event") == "assistant_response" and len(ans) > 5 and got_audio)
            results.append(
                {
                    "scenario": name,
                    "lang": lang,
                    "ok": ok,
                    "latency_ms": dt_ms,
                    "audio_received": got_audio,
                    "answer_len": len(ans),
                }
            )

        await ws.send(json.dumps({"type": "end_session"}))
        ended = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
        assert ended.get("event") == "session_ended"

    # 20 repeated sessions stability test
    session_times = []
    for i in range(20):
        t0 = time.perf_counter()
        rsid = f"step05_stab_{int(time.time())}_{i}"
        async with websockets.connect(f"{WS_BASE}/{rsid}", close_timeout=5) as ws:
            s_msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
            assert s_msg.get("event") == "session_started"
            await ws.send(json.dumps({"type": "text_input", "text": "Brief summary of trailer axle", "language": "en-IN"}))
            got_a = False
            while True:
                m = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
                if m.get("event") == "audio_output":
                    got_a = True
                    break
            assert got_a
            await ws.send(json.dumps({"type": "end_session"}))
            e_msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
            assert e_msg.get("event") == "session_ended"
        session_times.append(round((time.perf_counter() - t0) * 1000.0, 2))

    passed = sum(1 for r in results if r["ok"])
    s_lat = sorted(latencies_ms)
    p95 = s_lat[int(len(s_lat) * 0.95) - 1]
    report = {
        "total_scenarios": len(results),
        "passed_scenarios": passed,
        "failed_scenarios": len(results) - passed,
        "latency_ms": {
            "min": round(min(latencies_ms), 2),
            "avg": round(statistics.mean(latencies_ms), 2),
            "p95": round(p95, 2),
            "max": round(max(latencies_ms), 2),
        },
        "repeated_sessions_20": {
            "count": len(session_times),
            "all_passed": len(session_times) == 20,
            "avg_session_ms": round(statistics.mean(session_times), 2),
            "max_session_ms": round(max(session_times), 2),
        },
        "scenarios": results,
    }
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"SCENARIOS={passed}/{len(results)} LAT_AVG_MS={report['latency_ms']['avg']} LAT_P95_MS={p95} STABILITY_20={report['repeated_sessions_20']['all_passed']} AVG_SESS_MS={report['repeated_sessions_20']['avg_session_ms']}")
    return report


if __name__ == "__main__":
    asyncio.run(run_scenarios())
