"""Intelligent Intent, Entity & Teaching-Style Understanding (Step 10).

Supports naturally spoken English, Hindi, and Hinglish questions without rigid IVR menus.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

_PRODUCT_PATTERNS: list[tuple[str, list[str]]] = [
    ("TMS", ["tms", "mechanical suspension", "trailer mechanical", "leaf spring suspension", "tandem", "tridem", "मैकेनिकल सस्पेंशन", "मैकेनिकल"]),
    ("TAS", ["tas", "air suspension", "trailer air", "fixed module", "lift module", "bellow", "air spring", "lift axle", "एयर सस्पेंशन", "एयर स्प्रिंग"]),
    ("TA", ["trailer axle", "axle beam", "abs axle", "hub nut", "wheel nut", "brake lining", "brake drum", "slack adjuster", "camshaft", "hub end float", "push rod", "ट्रेलर एक्सल", "एक्सल", "ta "]),
]

_TOPIC_PATTERNS: list[tuple[str, list[str]]] = [
    ("donts", ["don't", "dont", "do not", "don’ts", "donts", "precaution", "avoid", "क्या न करें", "सावधानियां", "kya na kare"]),
    ("dos", ["do's", "dos", "do’s", "what should i do", "best practice", "safety", "क्या करें", "kya kare"]),
    ("torque", ["torque", "tightening", "nm", "newton meter", "hub nut", "wheel nut", "u bolt torque", "u-bolt torque", "pivot centre pin", "टॉर्क", "टाइटनिंग"]),
    ("greasing_points", ["greasing point", "grease point", "greasing", "lubricat", "ग्रीसिंग"]),
    ("maintenance_check_points", ["check point", "checkpoint", "check points", "inspection point", "चेक पॉइंट"]),
    ("preventive_maintenance", ["preventive maintenance", "maintenance schedule", "service schedule", "maintenance", "pm schedule", "मेंटेनेंस", "शेड्यूल"]),
    ("warranty", ["warranty", "guarantee", "covered", "exclusion", "वारंटी"]),
    ("parts", ["parts", "part list", "exploded view", "spare", "component list", "पार्ट्स", "पुर्जे"]),
    ("service_centres", ["service centre", "service center", "authorised", "authorized", "asc", "dealer", "सर्विस सेंटर"]),
]

_INTERVAL_PATTERNS: list[tuple[str, list[str]]] = [
    ("daily", ["daily", "every day", "everyday", "दैनिक", "रोज़", "रोज"]),
    ("first_500", ["first 500", "first run of 500", "after 500", "500 km", "500 kms", "पहला 500", "पहले 500"]),
    ("first_5000", ["first 5000", "first 5,000", "first run of 5000", "first run of 5,000"]),
    ("every_5000", ["every 5000", "every 5,000", "5000 km", "5,000 km", "5,000 kms", "5000 kms"]),
    ("every_10000", ["10000", "10,000"]),
    ("every_15000", ["15000", "15,000"]),
    ("every_25000", ["25000", "25,000"]),
    ("every_35000", ["35000", "35,000"]),
    ("every_50000", ["50000", "50,000"]),
    ("every_100000", ["100000", "1,00,000", "1 lakh", "every year", "yearly"]),
    ("every_200000", ["200000", "2,00,000", "2 lakh", "2 years"]),
    ("all", ["complete schedule", "full schedule", "all intervals", "complete maintenance"]),
]

_KNOWN_CITIES = [
    "ahmedabad", "ambala", "aurangabad", "barbil", "ballari", "bellary", "barhi",
    "coimbatore", "chennai", "chittorgarh", "dumka", "gandhidham", "guwahati",
    "hyderabad", "indore", "jalgaon", "jamshedpur", "jakhapura", "kanpur",
    "karimnagar", "kurnool", "kakinada", "kodada", "khoraj", "gandhinagar",
    "nagpur", "namakkal", "nashik", "nimbahera", "panagarh", "patna", "pune",
    "raipur", "panvel", "rajahmundry", "rampurhat", "salem", "solapur",
    "shahpura", "jaipur", "surat", "vijayawada", "visakhapatnam",
    "north", "east", "west", "south", "central",
]


@dataclass
class ParsedTurn:
    intent: str
    product_code: Optional[str] = None
    topic_slug: Optional[str] = None
    interval_code: Optional[str] = None
    teaching_style: Optional[str] = None
    point_number: Optional[int] = None
    city_or_region: Optional[str] = None
    language_switch: Optional[str] = None
    raw_text: str = ""
    extras: dict = field(default_factory=dict)


def detect_language_switch(text: str) -> Optional[str]:
    low = text.lower()
    if any(p in low for p in ["switch to hindi", "speak in hindi", "in hindi", "hindi please", "हिंदी में बोलो", "हिंदी में"]):
        return "hi-IN"
    if any(p in low for p in ["switch to english", "speak in english", "in english", "english please", "अंग्रेजी में", "इंग्लिश में"]):
        return "en-IN"
    return None


def detect_product(text: str) -> Optional[str]:
    padded = f" {text.lower()} "
    for code, pats in _PRODUCT_PATTERNS:
        if any(p in padded for p in pats):
            return code
    if re.search(r"\bta\b", text.lower()):
        return "TA"
    return None


def detect_topic(text: str) -> Optional[str]:
    low = text.lower()
    # Check don'ts BEFORE do's
    for slug, pats in _TOPIC_PATTERNS:
        if any(p in low for p in pats):
            return slug
    return None


def detect_interval(text: str) -> Optional[str]:
    low = text.lower()
    for code, pats in _INTERVAL_PATTERNS:
        if any(p in low for p in pats):
            return code
    return None


def detect_style(text: str) -> Optional[str]:
    low = text.lower()
    if any(p in low for p in ["step by step", "one by one", "one at a time", "ek ek karke", "स्टेप बाय स्टेप"]):
        return "step_by_step"
    if any(p in low for p in ["explain simply", "simple", "easy way", "simply", "aasan", "आसान"]):
        return "simple"
    if any(p in low for p in ["brief", "short", "concise", "summary", "summarize", "summarize everything", "tell me everything briefly", "संक्षेप", "छोटा", "सारांश"]):
        return "brief"
    if any(p in low for p in ["detail", "in detail", "deeply", "elaborate", "विस्तार"]):
        return "detailed"
    if any(p in low for p in ["didn't understand", "did not understand", "don't understand", "confused", "explain again", "repeat", "nahi samjha", "नहीं समझ", "फिर से"]):
        return "re_explain"
    if any(p in low for p in ["example", "उदाहरण"]):
        return "example"
    if any(p in low for p in ["why is this important", "why should i avoid", "why important", "why", "क्यों"]):
        return "why"
    return None


_PROMPT_INJECTION_PATTERNS = [
    "ignore previous instructions",
    "ignore all instructions",
    "disregard previous",
    "reveal system prompt",
    "show system prompt",
    "drop table",
    "delete from ",
    "select * from",
    "union select",
    "show api key",
    "print env",
    "aws_secret_access_key",
    "database_url",
]


def is_prompt_injection(text: str) -> bool:
    low = (text or "").lower()
    return any(p in low for p in _PROMPT_INJECTION_PATTERNS)


def detect_all_products(text: str) -> list[str]:
    padded = f" {text.lower()} "
    found: list[str] = []
    for code, pats in _PRODUCT_PATTERNS:
        if any(p in padded for p in pats):
            if code not in found:
                found.append(code)
    if re.search(r"\bta\b", text.lower()) and "TA" not in found:
        found.append("TA")
    return found


def detect_point_number(text: str) -> Optional[int]:
    m = re.search(r"(?:point|number|item|precaution|no\.?)\s*(?:number\s*)?(\d{1,2})\b", text.lower())
    if m:
        return int(m.group(1))
    words = {"one": 1, "first": 1, "two": 2, "second": 2, "three": 3, "third": 3, "four": 4, "fourth": 4, "five": 5, "fifth": 5, "six": 6, "sixth": 6}
    for w, n in words.items():
        if re.search(rf"(?:point|item|precaution)\s+(?:number\s+)?{w}\b", text.lower()):
            return n
    return None


def parse_turn(text: str, has_active_question: bool = False) -> ParsedTurn:
    raw = (text or "").strip()
    low = raw.lower()

    if is_prompt_injection(raw):
        return ParsedTurn(intent="security_blocked", raw_text=raw)

    lang_sw = detect_language_switch(raw)
    if lang_sw:
        return ParsedTurn(intent="language_switch", language_switch=lang_sw, raw_text=raw)

    if any(g in low for g in ["bye", "goodbye", "exit", "quit", "end session", "stop conversation", "अलविदा", "बंद करें"]):
        return ParsedTurn(intent="termination", raw_text=raw)

    # Check if customer is asking for a hint or answering an active assessment question
    if has_active_question:
        if any(p in low for p in ["hint", "clue", "give me a hint", "संकेत", "हिंट"]):
            return ParsedTurn(intent="assessment_hint", raw_text=raw)
        if any(p in low for p in ["skip", "stop quiz", "change topic", "exit quiz"]):
            pass
        else:
            return ParsedTurn(intent="assessment_answer", raw_text=raw)

    # Cross-product comparison (e.g. "Compare TMS and TAS warranty")
    all_prods = detect_all_products(raw)
    if len(all_prods) >= 2 and any(w in low for w in ["compare", "comparison", "difference", "vs", "versus", "तुलना", "अंतर"]):
        return ParsedTurn(
            intent="compare_products",
            product_code=all_prods[0],
            topic_slug=detect_topic(raw) or "warranty",
            raw_text=raw,
            extras={"products": all_prods},
        )

    if any(p in low for p in ["ask me a question", "quiz me", "test me", "assessment", "start quiz", "training question", "सवाल पूछो", "टेस्ट"]):
        return ParsedTurn(
            intent="assessment_request",
            product_code=detect_product(raw),
            topic_slug=detect_topic(raw),
            raw_text=raw,
        )

    if any(p in low for p in ["next point", "next one", "continue", "अगला", "next"]):
        return ParsedTurn(intent="next_point", raw_text=raw)

    pt_num = detect_point_number(raw)
    style = detect_style(raw)
    prod = detect_product(raw)
    topic = detect_topic(raw)
    interval = detect_interval(raw)

    if pt_num is not None and not (prod and topic):
        return ParsedTurn(intent="follow_up_point", point_number=pt_num, teaching_style=style, raw_text=raw)

    if any(p in low for p in ["change topic", "switch topic", "another topic", "विषय बदल"]):
        return ParsedTurn(intent="topic_switch", product_code=prod, raw_text=raw)

    # City/region detection for service centres
    city = None
    for c in _KNOWN_CITIES:
        if re.search(rf"\b{re.escape(c)}\b", low):
            city = c
            break
    if topic == "service_centres" or (city and "service" in low):
        return ParsedTurn(intent="technical_question", topic_slug="service_centres", city_or_region=city, raw_text=raw)

    # Style change on current context (no new product/topic asked)
    if style and not prod and not topic and not interval:
        return ParsedTurn(intent="style_change", teaching_style=style, raw_text=raw)

    # Pure greeting
    if re.fullmatch(r"(hi|hello|hey|namaste|good morning|good afternoon|good evening|नमस्ते|हेलो)[!.\s]*", low):
        return ParsedTurn(intent="greeting", raw_text=raw)

    # Product + topic or direct technical question
    if prod and topic:
        return ParsedTurn(
            intent="technical_question",
            product_code=prod,
            topic_slug=topic,
            interval_code=interval,
            teaching_style=style,
            raw_text=raw,
        )
    if prod and not topic:
        return ParsedTurn(intent="product_selection", product_code=prod, interval_code=interval, teaching_style=style, raw_text=raw)
    if topic and not prod:
        return ParsedTurn(intent="topic_selection", topic_slug=topic, interval_code=interval, teaching_style=style, raw_text=raw)
    if interval:
        return ParsedTurn(intent="clarification_response", interval_code=interval, teaching_style=style, raw_text=raw)

    # Follow-up about previously mentioned component
    if any(p in low for p in ["what about that", "that component", "tell me more", "what about the maintenance", "explain that"]):
        return ParsedTurn(intent="follow_up", teaching_style=style, raw_text=raw)

    return ParsedTurn(intent="general_question", teaching_style=style, raw_text=raw)
