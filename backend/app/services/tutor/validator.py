"""Technical Accuracy & Answer Validation Gate (Step 16).

Verifies before any technical answer is spoken or returned:
1. Grounding source references exist for technical claims
2. Safety-critical operations include qualified-personnel caution
3. Conflicting specs (e.g. TMS U-bolt torque 660-700 Nm on p.6 vs 550-600 Nm on p.9) are explicitly surfaced rather than silently merged
4. Out-of-handbook questions never invent fabricated specs
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List
from app.core.config import settings


@dataclass
class ValidationResult:
    passed: bool
    warnings: List[str] = field(default_factory=list)
    conflicts_detected: List[str] = field(default_factory=list)
    safety_note_added: bool = False
    final_answer: str = ""


_SAFETY_KEYWORDS = ("welding", "weld", "lifting", "jack", "brake", "hub nut", "over load", "overloading", "pressurized", "air spring burst")


def validate_technical_answer(
    answer_text: str,
    sources: List[Dict[str, Any]],
    conflicts: List[str] | None = None,
    is_technical: bool = True,
    language: str = "en-IN",
) -> ValidationResult:
    warnings: list[str] = []
    conflicts_list = list(conflicts or [])
    final = (answer_text or "").strip()
    is_hi = language.lower().startswith("hi")

    if not final:
        return ValidationResult(
            passed=False,
            warnings=["Empty answer rejected by validation gate."],
            final_answer=(
                "मुझे क्षमा करें, इस प्रश्न के लिए सत्यापित हैंडबुक जानकारी नहीं मिल पाई।"
                if is_hi else
                "I could not verify an answer for that from the supplied JAI Trailer Handbook."
            ),
        )

    if is_technical and not sources:
        warnings.append("No source reference attached to technical answer.")
        support_ref = f" ({settings.SUPPORT_PHONE})" if getattr(settings, "SUPPORT_PHONE", "") else ""
        hb_name = getattr(settings, "HANDBOOK_DISPLAY_NAME", "Technical Handbook")
        return ValidationResult(
            passed=False,
            warnings=warnings,
            final_answer=(
                f"यह जानकारी उपलब्ध {hb_name} में नहीं है। कृपया सटीक विनिर्देशों के लिए अधिकृत सर्विस सेंटर या सपोर्ट टीम{support_ref} से संपर्क करें।"
                if is_hi else
                f"This information is not available in the supplied {hb_name}. For exact specifications, please verify with an Authorised Service Centre or support team{support_ref}."
            ),
        )

    if conflicts_list:
        joined = " | ".join(conflicts_list)
        if "conflict" not in final.lower() and "discrepancy" not in final.lower() and "note:" not in final.lower() and "अलग" not in final:
            if is_hi:
                final += f"\n\nनोट (विरोधाभासी डेटा): {joined}"
            else:
                final += f"\n\nNote (Specification Discrepancy): {joined}"
        warnings.append("Conflicting handbook specifications surfaced transparently.")

    safety_added = False
    low = final.lower()
    if is_technical and any(k in low for k in _SAFETY_KEYWORDS):
        if "qualified" not in low and "authorized" not in low and "authorised" not in low and "योग्य" not in low:
            if is_hi:
                final += "\n\nसुरक्षा सलाह: वेल्डिंग, लिफ्टिंग और ब्रेकिंग से जुड़े कार्य योग्य तकनीकी कर्मियों से ही कराएं।"
            else:
                final += "\n\nSafety Reminder: For safety-critical welding, lifting, and braking operations, follow approved handbook procedures and verify with qualified technical personnel."
            safety_added = True

    return ValidationResult(
        passed=True,
        warnings=warnings,
        conflicts_detected=conflicts_list,
        safety_note_added=safety_added,
        final_answer=final,
    )
