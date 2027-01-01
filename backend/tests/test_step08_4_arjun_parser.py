"""Step 08.4 — Captured AWS Arjun PCM & Provider Event Parser Regression Tests."""
from __future__ import annotations

import math
import struct
from pathlib import Path

from app.services.voice.bedrock_streaming import BedrockNovaSonicParser
from app.services.voice.base import VoiceEventType

ARJUN_PCM_PATH = Path(__file__).resolve().parents[1] / "storage" / "audio_fixtures" / "live_s2_arjun_24k.pcm"


def test_captured_aws_arjun_pcm_is_dynamic_speech_not_tone():
    assert ARJUN_PCM_PATH.is_file(), "Expected captured AWS Arjun PCM fixture"
    pcm = ARJUN_PCM_PATH.read_bytes()
    assert len(pcm) == 576000  # exactly 12.00 s @ 24 kHz mono s16le
    samples = struct.unpack("<" + "h" * (len(pcm) // 2), pcm)
    win = 1200  # 50 ms
    rms_vals = [
        math.sqrt(sum(s * s for s in samples[i : i + win]) / win) / 32768.0
        for i in range(0, len(samples) - win, win)
    ]
    speech_ratio = sum(1 for r in rms_vals if r >= 0.015) / len(rms_vals)
    peak = max(abs(s) for s in samples) / 32768.0
    assert 0.30 <= speech_ratio <= 0.95
    assert 0.15 <= peak < 0.99  # genuine headroom, zero clipping


def test_parser_handles_assistant_text_and_hindi_unicode_and_partial_turn():
    parser = BedrockNovaSonicParser()
    roles: dict = {}
    bufs: dict = {}

    # 1. Final assistant turn in Hindi Devanagari
    parser.parse_event(
        {"event": {"contentStart": {"role": "ASSISTANT", "type": "TEXT", "contentName": "a1"}}},
        "s1",
        transcript_buffers=bufs,
        content_roles=roles,
    )
    ev_delta = parser.parse_event(
        {"event": {"textOutput": {"role": "ASSISTANT", "content": "एयर सस्पेंशन की जांच करें।", "contentName": "a1"}}},
        "s1",
        transcript_buffers=bufs,
        content_roles=roles,
    )
    assert ev_delta is not None and ev_delta.event_type == VoiceEventType.TRANSCRIPT_DELTA
    assert "एयर सस्पेंशन" in ev_delta.transcript_payload.delta

    ev_end = parser.parse_event(
        {"event": {"contentEnd": {"type": "TEXT", "contentName": "a1", "stopReason": "END_TURN"}}},
        "s1",
        transcript_buffers=bufs,
        content_roles=roles,
    )
    assert ev_end is not None and ev_end.transcript_payload.is_final is True
    assert "एयर सस्पेंशन" in ev_end.transcript_payload.delta

    # 2. Speculative/partial assistant block is suppressed when no contentName or marked speculative
    roles["__active__"] = "__speculative__"
    ev_spec = parser.parse_event(
        {"event": {"contentEnd": {"type": "TEXT", "stopReason": "PARTIAL_TURN"}}},
        "s1",
        transcript_buffers=bufs,
        content_roles=roles,
    )
    assert ev_spec is None
