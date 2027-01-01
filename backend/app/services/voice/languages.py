"""Centralized English & Hindi language registry for JAI AI Technical Voice Tutor.
Reuses exact provider locales and voice IDs verified from Real Estate Voice AI.
"""
from dataclasses import dataclass
from typing import Dict, Optional

DEFAULT_LANGUAGE = "en-IN"
# Single officially supported Amazon Nova 2 Sonic polyglot voice for English (en-IN),
# Hindi (hi-IN), and Hinglish code-switching (preserves speaker identity & tone).
UNIFIED_MULTILINGUAL_VOICE_ID = "arjun"
UNIFIED_ALTERNATE_VOICE_ID = "kiara"


@dataclass(frozen=True)
class LanguageConfig:
    locale: str
    display_name: str
    native_label: str
    provider_locale: str
    default_voice_id: str
    alternate_voice_id: str
    greeting: str


LANGUAGE_REGISTRY: Dict[str, LanguageConfig] = {
    "en-IN": LanguageConfig(
        locale="en-IN",
        display_name="English",
        native_label="English",
        provider_locale="en-IN",
        default_voice_id=UNIFIED_MULTILINGUAL_VOICE_ID,
        alternate_voice_id=UNIFIED_ALTERNATE_VOICE_ID,
        greeting=(
            "Welcome to JAI AI Tutor. Which product would you like to learn about: "
            "Trailer Mechanical Suspension, Trailer Air Suspension or Trailer Axle?"
        ),
    ),
    "hi-IN": LanguageConfig(
        locale="hi-IN",
        display_name="Hindi",
        native_label="हिंदी",
        provider_locale="hi-IN",
        default_voice_id=UNIFIED_MULTILINGUAL_VOICE_ID,
        alternate_voice_id=UNIFIED_ALTERNATE_VOICE_ID,
        greeting=(
            "JAI AI ट्यूटर में आपका स्वागत है। आप कौन से प्रोडक्ट के बारे में सीखना चाहते हैं: "
            "ट्रेलर मैकेनिकल सस्पेंशन (TMS), ट्रेलर एयर सस्पेंशन (TAS) या ट्रेलर एक्सल (TA)?"
        ),
    ),
}

_ALIASES = {
    "en": "en-IN",
    "en-in": "en-IN",
    "en-us": "en-IN",
    "english": "en-IN",
    "hi": "hi-IN",
    "hi-in": "hi-IN",
    "hindi": "hi-IN",
    "hinglish": "hi-IN",
}


def resolve_language(language: Optional[str]) -> LanguageConfig:
    raw = str(language or "").strip().lower()
    canonical = _ALIASES.get(raw, DEFAULT_LANGUAGE)
    return LANGUAGE_REGISTRY[canonical]


def list_languages() -> list[dict]:
    return [
        {
            "locale": c.locale,
            "display_name": c.display_name,
            "native_label": c.native_label,
            "default_voice_id": c.default_voice_id,
            "greeting": c.greeting,
        }
        for c in LANGUAGE_REGISTRY.values()
    ]
