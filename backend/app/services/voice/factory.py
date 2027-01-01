"""Mock & Real Amazon Nova Sonic Voice Driver Factory.

Enforces strict safety latches reused from Real Estate Voice AI:
- Defaults to MockTutorVoiceDriver (USE_MOCK_VOICE=True) with zero cloud cost.
- Live Amazon Nova Sonic requires BOTH USE_MOCK_VOICE=False AND LIVE_TEST_APPROVED=True,
  and returns the real AmazonNovaSonicDriver wired to BedrockSDKStreamTransport.
"""
import asyncio
import logging
import math
import struct
from typing import Any, AsyncIterator, Callable, Dict, List, Optional

from app.core.config import settings
from app.services.voice.base import AudioFormat, VoiceDriver, VoiceServerEvent

logger = logging.getLogger("voice_driver_factory")


class MockTutorVoiceDriver(VoiceDriver):
    """Offline dev/test voice driver implementing the full VoiceDriver contract."""

    def __init__(self, model_id: str = "amazon.nova-2-5-sonic"):
        self._model_id = model_id
        self._queues: Dict[str, asyncio.Queue] = {}

    @property
    def provider_name(self) -> str:
        return "mock"

    @property
    def model_id(self) -> str:
        return self._model_id

    def synthesize_tone_pcm(self, duration_ms: int = 300, sample_rate: int = 24000, freq: float = 420.0) -> bytes:
        n_samples = int(sample_rate * (duration_ms / 1000.0))
        fade = max(1, int(sample_rate * 0.04))
        buf = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            env = min(1.0, i / fade, (n_samples - i) / fade)
            w = 0.6 * math.sin(2 * math.pi * freq * t) + 0.25 * math.sin(2 * math.pi * freq * 1.5 * t)
            buf.extend(struct.pack("<h", int(max(-32768, min(32767, w * env * 9000)))))
        return bytes(buf)

    async def start_session(
        self,
        session_id: str,
        prompt_preamble: str,
        tools: List[Dict[str, Any]],
        audio_format: AudioFormat = AudioFormat.PCM_24KHZ_16BIT_MONO,
        max_duration: Optional[int] = None,
        preamble_callback: Optional[Callable[[], str]] = None,
        customer_name: Optional[str] = None,
        voice_id: Optional[str] = None,
        language: Optional[str] = None,
    ) -> None:
        self._queues[session_id] = asyncio.Queue()

    async def send_audio_chunk(self, session_id: str, audio_bytes: bytes) -> None:
        return None

    async def send_text_input(self, session_id: str, text: str) -> None:
        return None

    async def send_tool_result(
        self,
        session_id: str,
        tool_use_id: str,
        result: Dict[str, Any],
        is_error: bool = False,
    ) -> None:
        return None

    async def interrupt(self, session_id: str) -> None:
        return None

    async def end_session(self, session_id: str) -> None:
        self._queues.pop(session_id, None)

    async def receive_events(self, session_id: str) -> AsyncIterator[VoiceServerEvent]:
        q = self._queues.get(session_id)
        if not q:
            return
        while True:
            ev = await q.get()
            yield ev


def get_voice_driver(override_mock: Optional[bool] = None) -> VoiceDriver:
    use_mock = settings.USE_MOCK_VOICE if override_mock is None else override_mock
    if use_mock:
        logger.info("Initializing MockTutorVoiceDriver (zero-cost offline mode).")
        return MockTutorVoiceDriver(model_id=settings.BEDROCK_MODEL_ID)

    if override_mock is None and not getattr(settings, "LIVE_TEST_APPROVED", False):
        raise PermissionError(
            "Live Amazon Nova Sonic streaming is blocked: LIVE_TEST_APPROVED is False. "
            "Set LIVE_TEST_APPROVED=True with authorized AWS credentials to enable live streaming."
        )

    # Hard persistent safeguard gate: reject live driver if acceptance run is unauthorized/exhausted
    import os
    policy_mode = str(getattr(settings, "VOICE_POLICY_MODE", "acceptance")).strip().lower()
    if override_mock is None and policy_mode == "continuous":
        from app.services.voice.operating_policy import OperatingPolicyError, get_operating_policy
        if not bool(getattr(settings, "OPERATING_POLICY_ENABLED", False)):
            raise OperatingPolicyError(
                "Continuous live operating policy is disabled (OPERATING_POLICY_ENABLED=False)."
            )
        get_operating_policy()
    else:
        from app.db.session import SessionLocal
        from app.services.voice.persistent_safeguards import (
            DEFAULT_RUN_ID,
            LiveSafeguardError,
            is_effective_mock_mode,
        )
        active_run_id = os.environ.get("LIVE_ACCEPTANCE_RUN_ID") or DEFAULT_RUN_ID
        db = SessionLocal()
        try:
            if override_mock is None and is_effective_mock_mode(db, run_id=active_run_id):
                raise LiveSafeguardError(
                    f"Live Amazon Nova Sonic streaming blocked by persistent acceptance safeguards "
                    f"(run_id='{active_run_id}' is not authorized or is exhausted in PostgreSQL)."
                )
        finally:
            db.close()

    from app.services.voice.nova_sonic_driver import AmazonNovaSonicDriver

    logger.info(
        "Initializing real AmazonNovaSonicDriver (%s) in region %s.",
        settings.BEDROCK_MODEL_ID,
        settings.AWS_REGION,
    )
    return AmazonNovaSonicDriver(
        model_id=settings.BEDROCK_MODEL_ID,
        region_name=settings.AWS_REGION,
        profile_name=settings.AWS_PROFILE,
    )
