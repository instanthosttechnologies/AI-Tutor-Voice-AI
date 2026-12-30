"""Adaptive AI Technical Tutor Engine (Steps 11, 12, 13, 14, 15, 16).

Implements:
- Dynamic Guided Conversation (DB-driven TMS -> TAS -> TA -> Topics -> Intervals)
- Automatic Clarification Engine (asks ONLY for missing information)
- Adaptive Technical Teaching (balanced, simple, brief, detailed, step_by_step, re_explain, example, why, next_point)
- Persistent Conversation Memory (SQLAlchemy DB per session_id)
- Interactive Training & Assessment Mode
- Technical Accuracy Validation Gate on every technical response
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.tutor import Conversation, ConversationMessage, LearningProgress
from app.services.tutor import tools
from app.services.tutor.intent import parse_turn
from app.services.tutor.validator import validate_technical_answer


def _get_or_create_conversation(db: Session, session_id: str, language: str = "en-IN", mode: str = "guided") -> Conversation:
    conv = db.query(Conversation).filter(Conversation.session_id == session_id).first()
    if not conv:
        conv = Conversation(
            session_id=session_id,
            language=language,
            mode=mode,
            preferred_style="balanced",
            current_point_index=0,
            last_explained_items=[],
            last_sources=[],
        )
        db.add(conv)
        db.flush()
    return conv


def _record_progress(db: Session, session_id: str, product_code: Optional[str], topic_slug: Optional[str]) -> None:
    if not product_code or not topic_slug:
        return
    prog = (
        db.query(LearningProgress)
        .filter(
            LearningProgress.session_id == session_id,
            LearningProgress.product_code == product_code,
            LearningProgress.topic_slug == topic_slug,
        )
        .first()
    )
    if not prog:
        prog = LearningProgress(
            session_id=session_id,
            product_code=product_code,
            topic_slug=topic_slug,
            status="in_progress",
            mastery_score=25.0,
            interactions_count=0,
            quiz_attempts=0,
            quiz_correct=0,
        )
        db.add(prog)
    prog.interactions_count += 1
    if prog.mastery_score < 60.0 and prog.interactions_count >= 2:
        prog.mastery_score = 60.0


def _format_items_by_style(
    items: List[str],
    title: str,
    style: str,
    point_index: int = 0,
    language: str = "en-IN",
) -> tuple[str, int]:
    """Never repeats verbatim when customer asks for simple/brief/step-by-step/re-explain."""
    is_hi = language.lower().startswith("hi")
    if not items:
        return (
            ("इस विषय के लिए कोई आइटम नहीं मिला।" if is_hi else "I could not find items for this topic."),
            point_index,
        )

    n = len(items)
    if style == "step_by_step":
        idx = max(0, min(point_index, n - 1))
        if is_hi:
            text = (
                f"बिल्कुल, चलिए {title} को एक-एक करके समझते हैं।\n"
                f"पॉइंट {idx + 1} (कुल {n} में से): {items[idx]}\n"
                + ("अगले पॉइंट के लिए 'next point' बोलें या पूछें।" if idx + 1 < n else "यह अंतिम पॉइंट था! क्या आप कोई क्विज़ सवाल चाहते हैं?")
            )
        else:
            text = (
                f"Certainly. Let us understand {title} one point at a time.\n"
                f"Point {idx + 1} of {n}: {items[idx]}\n"
                + ("Say 'next point' when you are ready to continue." if idx + 1 < n else "That covers all points! Would you like a quick practice question?")
            )
        return text, idx

    if style == "brief":
        short_items = [it.split(".")[0][:95].strip() for it in items]
        bullets = "; ".join(f"({i+1}) {s}" for i, s in enumerate(short_items))
        if is_hi:
            return f"{title} का संक्षिप्त सारांश ({n} पॉइंट्स): {bullets}.", point_index
        return f"Brief summary of {title} ({n} points): {bullets}.", point_index

    if style in ("simple", "re_explain"):
        simplified = []
        for i, it in enumerate(items[:8], start=1):
            clean = it.replace("Ensure to ", "Always ").replace("carried out", "done").replace("viz.", "like")
            simplified.append(f"{i}. In simple words: {clean}")
        if is_hi:
            return (
                f"आइए {title} को आसान भाषा में समझते हैं:\n"
                + "\n".join(simplified)
                + "\nक्या यह अब स्पष्ट है? चाहें तो मैं एक-एक करके (step by step) समझा सकता हूँ।"
            ), point_index
        return (
            f"Let me explain {title} more simply:\n"
            + "\n".join(simplified)
            + "\nDoes that make sense? I can also walk through it step by step if you prefer."
        ), point_index

    if style == "detailed":
        lines = [f"Point {i+1}: {it}" for i, it in enumerate(items)]
        return (
            f"Here is the detailed handbook breakdown for {title} ({n} points):\n"
            + "\n".join(lines)
            + "\nWould you like me to simplify any specific point or ask you a check question?"
        ), point_index

    if style == "example":
        first = items[min(point_index, n - 1)]
        return (
            f"Practical workshop example for {title}:\n"
            f"Rule: {first}\n"
            "Example: During routine trailer inspection at the service bay, a technician verifies this item against the JAI Handbook specification before clearing the vehicle for highway load — preventing premature wear or safety failure."
        ), point_index

    if style == "why":
        first = items[min(point_index, n - 1)]
        return (
            f"Why this matters for {title}:\n"
            f"Key point: {first}\n"
            "Following this handbook requirement protects structural integrity, tyre life, braking reliability, and keeps your JAI warranty valid."
        ), point_index

    # balanced default
    lines = [f"{i+1}. {it}" for i, it in enumerate(items)]
    if is_hi:
        header = f"{title} के बारे में हैंडबुक में {n} मुख्य बिंदु दिए गए हैं:"
        footer = "\nक्या आप इसे आसान भाषा में, संक्षेप में, या एक-एक करके (step by step) समझना चाहेंगे?"
    else:
        header = f"Let me explain {n} verified point(s) from the JAI Handbook for {title}:"
        footer = "\nWould you like me to explain this simply, briefly, step by step, or test your understanding?"
    return header + "\n" + "\n".join(lines) + footer, point_index


def _build_topic_menu(db: Session, product_code: str, language: str = "en-IN") -> tuple[str, list[dict]]:
    data = tools.get_product_topics(db, product_code)
    topics = data.get("topics", [])
    names = [t["name"] for t in topics]
    prod_name = data["product"]["name"]
    is_hi = language.lower().startswith("hi")
    if is_hi:
        hi_names = [t.get("hindi_name") or t["name"] for t in topics]
        msg = f"ज़रूर! {prod_name} ({product_code}) में आप क्या सीखना चाहेंगे: {', '.join(hi_names)}?"
    else:
        msg = f"Certainly! For {prod_name} ({product_code}), would you like to learn about: {', '.join(names)}?"
    return msg, data.get("sources", [])


def _fetch_structured_topic(
    db: Session,
    product_code: str,
    topic_slug: str,
    interval_code: Optional[str] = None,
    raw_query: str = "",
) -> tuple[str, List[str], List[dict], List[str], str]:
    """Returns (title, item_strings, sources, conflicts, tool_name)."""
    if topic_slug == "torque":
        res = tools.get_torque_specification(db, product_code, component_query=raw_query)
        lines = []
        for it in res.get("items", []):
            fsize = f" ({it['fastener_size']})" if it.get("fastener_size") else ""
            note = f" — {it['procedure_note']}" if it.get("procedure_note") else ""
            lines.append(f"{it['location_component']}{fsize}: {it['torque_text']}{note}")
        return f"{product_code} Tightening Torque", lines, res.get("sources", []), res.get("conflicts", []), "get_torque_specification"

    if topic_slug in ("preventive_maintenance", "maintenance_check_points"):
        stype = "preventive_schedule" if topic_slug == "preventive_maintenance" else "maintenance_check_points"
        iv = None if interval_code == "all" else interval_code
        res = tools.get_maintenance_schedule(db, product_code, interval_code=iv, schedule_type=stype)
        lines = [
            f"[{it['interval_label']}] {it['activity']}"
            + (f" ({it['action_code']})" if it.get("action_code") else "")
            + (f" [{it['spec_value']}]" if it.get("spec_value") else "")
            for it in res.get("items", [])
        ]
        label = f"{product_code} {'Preventive Maintenance' if stype == 'preventive_schedule' else 'Maintenance Check Points'}"
        if iv:
            label += f" ({iv.replace('_', ' ')})"
        return label, lines, res.get("sources", []), res.get("conflicts", []), "get_maintenance_schedule"

    if topic_slug == "warranty":
        res = tools.get_warranty_details(db, product_code, item_query=raw_query if len(raw_query.split()) <= 3 else None)
        lines = [f"{c['item']}: {c['months']} months or {c['kms']:,} km" for c in res.get("coverage", [])]
        if res.get("exclusions"):
            lines.append("NOT covered under warranty: " + ", ".join(res["exclusions"]))
        if res.get("terms"):
            lines.append("Key condition: " + res["terms"][0] + " Warranty is void if overloading occurs.")
        return f"{product_code} Warranty Details", lines, res.get("sources", []), [], "get_warranty_details"

    if topic_slug == "parts":
        res = tools.get_part_information(db, product_code)
        lines = [f"[{it['variant']}] #{it['item_no']} {it['description']}" + (f" (Qty: {it['quantity']})" if it.get("quantity") else "") for it in res.get("items", [])]
        return f"{product_code} Parts Description", lines, res.get("sources", []), [], "get_part_information"

    res = tools.get_topic_details(db, product_code, topic_slug)
    lines = [f"[{it['category']}] {it['content']}" if it.get("category") else it["content"] for it in res.get("items", [])]
    return f"{product_code} {res.get('topic_name', topic_slug)}", lines, res.get("sources", []), [], "get_topic_details"


def process_tutor_turn(
    db: Session,
    session_id: str,
    user_text: str,
    language: Optional[str] = None,
    mode: Optional[str] = None,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    conv = _get_or_create_conversation(db, session_id, language=language or "en-IN", mode=mode or "guided")
    if language:
        conv.language = language
    if mode:
        conv.mode = mode
    lang = conv.language
    is_hi = lang.lower().startswith("hi")

    parsed = parse_turn(user_text, has_active_question=bool(conv.active_question_id))
    tools_used: list[str] = []
    sources: list[dict] = []
    conflicts: list[str] = []
    is_technical = False
    answer_text = ""
    suggested_options: list[str] = []
    active_question_payload = None

    # --- 0. Security / Prompt Injection Guard ---
    if parsed.intent == "security_blocked":
        answer_text = (
            "मैं केवल स्वीकृत तकनीकी हैंडबुक से जुड़े प्रशिक्षण सवालों का उत्तर दे सकता हूँ।"
            if is_hi else
            "I can only answer technical training questions grounded in the authorized handbook. I cannot execute database commands or reveal system configuration."
        )
        is_technical = False

    # --- 1. Language Switch ---
    elif parsed.intent == "language_switch" and parsed.language_switch:
        conv.language = parsed.language_switch
        lang = conv.language
        is_hi = lang.lower().startswith("hi")
        answer_text = (
            "ठीक है, अब मैं आपसे हिंदी में बात करूँगा। बताइए, आप कौन से प्रोडक्ट के बारे में सीखना चाहते हैं?"
            if is_hi else
            "Certainly! I have switched to English. Which topic would you like to explore?"
        )

    # --- 2. Termination ---
    elif parsed.intent == "termination":
        conv.active_question_id = None
        conv.pending_clarification = None
        answer_text = (
            "JAI AI ट्यूटर के साथ सीखने के लिए धन्यवाद! जब भी आप तैयार हों, दोबारा शुरू करें।"
            if is_hi else
            "Thank you for learning with JAI AI Tutor! Feel free to come back anytime for more technical training."
        )

    # --- 3. Greeting ---
    elif parsed.intent == "greeting":
        prods = tools.get_available_products(db)["products"]
        tools_used.append("get_available_products")
        names = [p["name"] for p in prods]
        suggested_options = names
        answer_text = (
            f"नमस्ते! JAI AI ट्यूटर में आपका स्वागत है। आप कौन से प्रोडक्ट के बारे में सीखना चाहते हैं: {', '.join(p['hindi_name'] or p['name'] for p in prods)}?"
            if is_hi else
            f"Welcome to JAI AI Tutor. Which product would you like to learn about: {names[0]}, {names[1]} or {names[2]}?"
        )

    # --- 4a. Assessment Hint Request ---
    elif parsed.intent == "assessment_hint" and conv.active_question_id:
        from app.models.tutor import AssessmentQuestion
        q = db.query(AssessmentQuestion).filter(AssessmentQuestion.id == conv.active_question_id).first()
        if q:
            sources = [{"label": f"{q.product_code} Assessment Hint", "printed_page": q.printed_page, "physical_pdf_page": q.physical_pdf_page}]
            hint_base = q.explanation_hindi if (is_hi and q.explanation_hindi) else q.explanation
            hint_preview = hint_base.split(".")[0][:80]
            answer_text = (
                f"संकेत (पृष्ठ {q.printed_page}): {q.product_code} {q.topic_slug.replace('_', ' ')} से जुड़ा नियम देखें — '{hint_preview}...'"
                if is_hi else
                f"Hint (check Handbook p.{q.printed_page}): Review the {q.product_code} {q.topic_slug.replace('_', ' ')} section. Key clue: think about the rule regarding '{q.topic_slug.replace('_', ' ')}' before answering."
            )
            is_technical = True
        else:
            answer_text = "No active question found for a hint."

    # --- 4b. Cross-Product Comparison ---
    elif parsed.intent == "compare_products":
        cmp_prods = parsed.extras.get("products", [])
        tslug = parsed.topic_slug or "warranty"
        sections = []
        for pc in cmp_prods[:3]:
            title, lines, s_list, c_list, tname = _fetch_structured_topic(db, pc, tslug, raw_query=user_text)
            tools_used.append(tname)
            sources.extend(s_list)
            conflicts.extend(c_list)
            summary = "; ".join(lines[:4]) if lines else "No entries available."
            sections.append(f"**{pc} ({tslug.replace('_', ' ').title()})**: {summary}")
        answer_text = (
            f"{tslug.replace('_', ' ').title()} तुलना:\n" + "\n".join(sections)
            if is_hi else
            f"Comparison of {tslug.replace('_', ' ').title()} across {', '.join(cmp_prods)}:\n" + "\n".join(sections)
        )
        is_technical = True

    # --- 4. Assessment Answer Evaluation ---
    elif parsed.intent == "assessment_answer" and conv.active_question_id:
        res = tools.evaluate_training_answer(db, session_id, conv.active_question_id, user_text, language=lang)
        tools_used.append("evaluate_training_answer")
        sources = res.get("sources", [])
        conv.active_question_id = None
        answer_text = res.get("feedback", "") + (
            "\nक्या आप अगला सवाल चाहेंगे या किसी विषय को फिर से समझना चाहेंगे?"
            if is_hi else
            "\nWould you like another question or to explore another topic?"
        )
        is_technical = True

    # --- 5. Assessment Question Request ---
    elif parsed.intent == "assessment_request":
        pc = parsed.product_code or conv.selected_product_code
        ts = parsed.topic_slug or conv.selected_topic_slug
        q = tools.get_training_question(db, product_code=pc, topic_slug=ts)
        tools_used.append("get_training_question")
        if "error" in q:
            answer_text = q["error"]
        else:
            conv.active_question_id = q["id"]
            conv.selected_product_code = q["product_code"]
            conv.selected_topic_slug = q["topic_slug"]
            active_question_payload = q
            qtext = q["question_hindi"] if (is_hi and q.get("question_hindi")) else q["question_text"]
            sources = [{"label": f"{q['product_code']} Assessment", "printed_page": q["printed_page"], "physical_pdf_page": q["physical_pdf_page"]}]
            answer_text = (
                f"चलिए एक सवाल लेते हैं ({q['product_code']}): {qtext}"
                if is_hi else
                f"Here is a handbook-grounded question ({q['product_code']}): {qtext}"
            )

    # --- 6. Topic Switch ---
    elif parsed.intent == "topic_switch":
        pc = parsed.product_code or conv.selected_product_code
        conv.active_question_id = None
        conv.selected_topic_slug = None
        conv.selected_interval_code = None
        conv.current_point_index = 0
        if pc:
            conv.selected_product_code = pc
            answer_text, sources = _build_topic_menu(db, pc, lang)
            tools_used.append("get_product_topics")
        else:
            answer_text = "Which product would you like to learn about: Trailer Mechanical Suspension, Trailer Air Suspension or Trailer Axle?"

    # --- 7. Next Point (step-by-step continuity) ---
    elif parsed.intent == "next_point":
        items = conv.last_explained_items or []
        if not items:
            answer_text = "Let's select a topic first so I can walk you through it step by step."
        else:
            next_idx = conv.current_point_index + 1
            if next_idx >= len(items):
                answer_text = "You have completed all points for this topic! Would you like a summary, a practice question, or a new topic?"
            else:
                conv.current_point_index = next_idx
                title = f"{conv.selected_product_code or ''} {(conv.selected_topic_slug or '').replace('_', ' ').title()}".strip()
                answer_text, _ = _format_items_by_style(items, title, "step_by_step", next_idx, lang)
                sources = conv.last_sources or []
                is_technical = True

    # --- 8. Follow-up Specific Point Number ---
    elif parsed.intent == "follow_up_point" and parsed.point_number:
        items = conv.last_explained_items or []
        idx = parsed.point_number - 1
        if 0 <= idx < len(items):
            conv.current_point_index = idx
            title = f"{conv.selected_product_code or ''} {(conv.selected_topic_slug or '').replace('_', ' ').title()}".strip()
            answer_text = f"Point {parsed.point_number} of {title}: {items[idx]}"
            if parsed.teaching_style in ("simple", "why", "example"):
                extra, _ = _format_items_by_style(items, title, parsed.teaching_style, idx, lang)
                answer_text = extra
            sources = conv.last_sources or []
            is_technical = True
        else:
            answer_text = f"I don't have point number {parsed.point_number} in the current topic. Currently there are {len(items)} points."

    # --- 9. Style Change (simple / brief / detailed / step_by_step / re_explain / example / why) ---
    elif parsed.intent == "style_change" and parsed.teaching_style:
        conv.preferred_style = parsed.teaching_style
        items = conv.last_explained_items or []
        if not items:
            answer_text = f"Got it — I will explain in a {parsed.teaching_style.replace('_', ' ')} style. Which product and topic would you like to learn about?"
        else:
            title = f"{conv.selected_product_code or ''} {(conv.selected_topic_slug or '').replace('_', ' ').title()}".strip()
            idx = 0 if parsed.teaching_style == "step_by_step" else conv.current_point_index
            answer_text, new_idx = _format_items_by_style(items, title, parsed.teaching_style, idx, lang)
            conv.current_point_index = new_idx
            sources = conv.last_sources or []
            is_technical = True

    # --- 10. Product Selection ---
    elif parsed.intent == "product_selection" and parsed.product_code:
        if conv.selected_product_code != parsed.product_code:
            # Clear stale product-specific state when switching products!
            conv.selected_topic_slug = None
            conv.selected_interval_code = None
            conv.last_explained_items = []
            conv.current_point_index = 0
        conv.selected_product_code = parsed.product_code
        answer_text, sources = _build_topic_menu(db, parsed.product_code, lang)
        tools_used.append("get_product_topics")

    # --- 11. Topic Selection (missing product? clarify ONLY product!) ---
    elif parsed.intent == "topic_selection" and parsed.topic_slug:
        pc = conv.selected_product_code
        if not pc and parsed.topic_slug != "service_centres":
            conv.pending_clarification = {"missing": "product", "topic_slug": parsed.topic_slug, "interval_code": parsed.interval_code}
            answer_text = (
                "आप कौन से प्रोडक्ट के बारे में सीखना चाहते हैं: TMS, TAS, या Trailer Axle (TA)?"
                if is_hi else
                "Which product would you like to learn about: Trailer Mechanical Suspension (TMS), Trailer Air Suspension (TAS), or Trailer Axle (TA)?"
            )
            suggested_options = ["Trailer Mechanical Suspension (TMS)", "Trailer Air Suspension (TAS)", "Trailer Axle (TA)"]
        else:
            conv.selected_topic_slug = parsed.topic_slug
            conv.pending_clarification = None
            if parsed.topic_slug == "preventive_maintenance" and not parsed.interval_code and conv.mode == "guided":
                sched = tools.get_maintenance_schedule(db, pc, schedule_type="preventive_schedule")
                tools_used.append("get_maintenance_schedule")
                opts = [iv["label"] for iv in sched.get("available_intervals", [])]
                suggested_options = ["Complete Schedule"] + opts
                sources = sched.get("sources", [])
                answer_text = (
                    f"{pc} प्रिवेंटिव मेंटेनेंस में आप क्या देखना चाहते हैं: पूरा शेड्यूल, या इनमें से कोई एक इंटरवल — {', '.join(opts)}?"
                    if is_hi else
                    f"Would you like the complete {pc} preventive maintenance schedule, or a checklist for a specific interval: {', '.join(opts)}?"
                )
            else:
                title, lines, sources, conflicts, tname = _fetch_structured_topic(
                    db, pc, parsed.topic_slug, interval_code=parsed.interval_code, raw_query=user_text
                )
                tools_used.append(tname)
                conv.last_explained_items = lines
                conv.last_sources = sources
                conv.current_point_index = 0
                style = parsed.teaching_style or "balanced"
                answer_text, _ = _format_items_by_style(lines, title, style, 0, lang)
                _record_progress(db, session_id, pc, parsed.topic_slug)
                is_technical = True

    # --- 12. Clarification Response (e.g. "After the first 500 kilometres") ---
    elif parsed.intent == "clarification_response" and parsed.interval_code:
        pc = conv.selected_product_code or "TA"
        ts = conv.selected_topic_slug or "preventive_maintenance"
        conv.selected_interval_code = parsed.interval_code
        title, lines, sources, conflicts, tname = _fetch_structured_topic(
            db, pc, ts, interval_code=parsed.interval_code, raw_query=user_text
        )
        tools_used.append(tname)
        conv.last_explained_items = lines
        conv.last_sources = sources
        conv.current_point_index = 0
        answer_text, _ = _format_items_by_style(lines, title, parsed.teaching_style or "balanced", 0, lang)
        _record_progress(db, session_id, pc, ts)
        is_technical = True

    # --- 13. Direct Technical Question (Product + Topic OR Service Centres) ---
    elif parsed.intent == "technical_question":
        if parsed.topic_slug == "service_centres":
            res = tools.search_service_centres(db, city_or_region=parsed.city_or_region)
            tools_used.append("search_service_centres")
            sources = res.get("sources", [])
            items = res.get("items", [])
            if not items:
                answer_text = f"No JAI Authorised Service Centre was found in the handbook for '{parsed.city_or_region}'."
            else:
                lines = [f"{it['city']} — {it['asc_name']}, {it['address']} (Phone: {it['phone']})" for it in items[:6]]
                answer_text = f"Found {len(items)} JAI Authorised Service Centre(s):\n" + "\n".join(lines)
                if len(items) > 6:
                    answer_text += f"\n...and {len(items) - 6} more. Ask by city name (e.g. Chennai, Pune, Ahmedabad) for specific details."
            is_technical = True
        else:
            pc = parsed.product_code or conv.selected_product_code
            ts = parsed.topic_slug or conv.selected_topic_slug
            conv.selected_product_code = pc
            conv.selected_topic_slug = ts
            # Broad PM question in guided mode asks for interval clarification!
            if ts == "preventive_maintenance" and not parsed.interval_code and "complete" not in user_text.lower() and "full" not in user_text.lower() and "all" not in user_text.lower():
                sched = tools.get_maintenance_schedule(db, pc, schedule_type="preventive_schedule")
                tools_used.append("get_maintenance_schedule")
                opts = [iv["label"] for iv in sched.get("available_intervals", [])]
                suggested_options = ["Complete Schedule"] + opts
                sources = sched.get("sources", [])
                answer_text = (
                    f"{pc} के प्रिवेंटिव मेंटेनेंस शेड्यूल के लिए, क्या आप पूरा शेड्यूल चाहते हैं या कोई खास इंटरवल: {', '.join(opts)}?"
                    if is_hi else
                    f"Would you like the complete {pc} preventive maintenance schedule, or a checklist for a specific interval: {', '.join(opts)}?"
                )
            else:
                title, lines, sources, conflicts, tname = _fetch_structured_topic(
                    db, pc, ts, interval_code=parsed.interval_code, raw_query=user_text
                )
                tools_used.append(tname)
                conv.last_explained_items = lines
                conv.last_sources = sources
                conv.current_point_index = 0
                style = parsed.teaching_style or "balanced"
                answer_text, _ = _format_items_by_style(lines, title, style, 0, lang)
                _record_progress(db, session_id, pc, ts)
                is_technical = True

    # --- 14. General / Hybrid RAG Search Fallback ---
    else:
        rag_res = tools.search_technical_knowledge(
            db,
            query=user_text,
            product_code=conv.selected_product_code,
            top_k=2,
        )
        tools_used.append("search_technical_knowledge")
        hits = rag_res.get("results", [])
        if hits and hits[0]["hybrid_score"] >= 0.25:
            top = hits[0]
            sources = rag_res.get("sources", [])[:2]
            conv.last_sources = sources
            conv.last_explained_items = [ln.strip() for ln in top["content"].splitlines() if ln.strip()]
            conv.current_point_index = 0
            answer_text = f"From {top['title']} (Handbook p.{top['printed_page']}):\n{top['content'][:900]}"
            is_technical = True
        else:
            sources = []
            is_technical = True
            answer_text = ""  # Triggers validation gate honest limitation fallback

    # --- Step 16: Technical Accuracy & Answer Validation Gate ---
    val = validate_technical_answer(
        answer_text=answer_text,
        sources=sources,
        conflicts=conflicts,
        is_technical=is_technical,
        language=lang,
    )
    final_answer = val.final_answer
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    conv.last_answer_text = final_answer
    db.add(
        ConversationMessage(
            conversation_id=conv.id,
            role="user",
            content=user_text,
            intent=parsed.intent,
        )
    )
    db.add(
        ConversationMessage(
            conversation_id=conv.id,
            role="assistant",
            content=final_answer,
            intent=parsed.intent,
            teaching_style=parsed.teaching_style or conv.preferred_style,
            sources_json=sources,
            tools_used_json=tools_used,
            validation_passed=val.passed,
            latency_ms=latency_ms,
        )
    )
    db.commit()

    return {
        "session_id": session_id,
        "answer": final_answer,
        "intent": parsed.intent,
        "language": conv.language,
        "mode": conv.mode,
        "selected_product_code": conv.selected_product_code,
        "selected_topic_slug": conv.selected_topic_slug,
        "preferred_style": conv.preferred_style,
        "current_point_index": conv.current_point_index,
        "total_points": len(conv.last_explained_items or []),
        "sources": sources,
        "tools_used": tools_used,
        "suggested_options": suggested_options,
        "conflicts": val.conflicts_detected,
        "validation_passed": val.passed,
        "validation_warnings": val.warnings,
        "active_question": active_question_payload,
        "latency_ms": latency_ms,
    }
