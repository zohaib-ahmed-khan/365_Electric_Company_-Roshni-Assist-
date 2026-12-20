import re
from typing import Any

MONTH_NAME_TO_NUM: dict[str, str] = {
    "january": "01", "jan": "01", "february": "02", "feb": "02",
    "march": "03", "mar": "03", "april": "04", "apr": "04",
    "may": "05", "june": "06", "jun": "06", "july": "07", "jul": "07",
    "august": "08", "aug": "08", "september": "09", "sep": "09", "sept": "09",
    "october": "10", "oct": "10", "november": "11", "nov": "11",
    "december": "12", "dec": "12",
}

SAFETY_EMERGENCY_KEYWORDS: list[str] = [
    "sparking", "sparks", "live wire", "fallen wire", "broken wire",
    "fallen pole", "electric shock", "electrocut", "fire", "smoke",
    "burning smell", "transformer burst", "transformer explosion",
    "flooding", "water near meter", "water in meter", "short circuit",
]

URGENT_DISTRESS_KEYWORDS: list[str] = [
    "urgent", "emergency", "immediately", "right now", "medical",
    "oxygen", "elderly", "hospital", "stuck", "helpless",
]

FRUSTRATED_KEYWORDS: list[str] = [
    "frustrated", "angry", "ridiculous", "unacceptable", "worst",
    "fed up", "pathetic", "useless", "scam", "overcharged",
    "wrong bill", "again and again", "third time",
    "complaint not resolved", "nobody helps",
]


def extract_billing_month(query: str, default_year: str = "2026") -> str | None:
    m_iso = re.search(r"\b(20\d{2})-(0[1-9]|1[0-2])\b", query)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}"
    q_low = query.lower()
    m_year = re.search(r"\b(20\d{2})\b", q_low)
    year = m_year.group(1) if m_year else default_year
    for name, mm in MONTH_NAME_TO_NUM.items():
        if re.search(rf"\b{re.escape(name)}\b", q_low):
            return f"{year}-{mm}"
    return None


def extract_all_billing_months(query: str, default_year: str = "2026") -> list[str]:
    found: list[str] = []
    for m_iso in re.finditer(r"\b(20\d{2})-(0[1-9]|1[0-2])\b", query):
        ym = f"{m_iso.group(1)}-{m_iso.group(2)}"
        if ym not in found:
            found.append(ym)
    q_low = query.lower()
    m_year = re.search(r"\b(20\d{2})\b", q_low)
    year = m_year.group(1) if m_year else default_year
    for name, mm in MONTH_NAME_TO_NUM.items():
        if re.search(rf"\b{re.escape(name)}\b", q_low):
            ym = f"{year}-{mm}"
            if ym not in found:
                found.append(ym)
    return found


def is_topic_shift(query: str, conv_state: dict[str, Any]) -> bool:
    last_topic = conv_state.get("last_topic")
    if not last_topic:
        return False
    q = query.lower().strip()
    if len(q.split()) <= 8 and re.match(
        r"^(and|what about|how about|why|when|what if|and for|in|was that|were those)\b", q
    ):
        return False
    outage_terms = ["outage", "load shedding", "loadshedding", "power cut", "no power", "fault", "feeder", "restoration", "upcoming"]
    billing_terms = ["bill", "units", "payable", "due date", "slab", "tariff", "estimated", "reading", "payment", "paid", "month before"]
    policy_terms = ["policy", "rule", "rules", "new connection", "cnic", "document", "procedure", "safety"]
    new_topic = None
    if any(t in q for t in outage_terms):
        new_topic = "outage"
    elif any(t in q for t in billing_terms):
        new_topic = "billing"
    elif any(t in q for t in policy_terms):
        new_topic = "policy"
    return bool(new_topic and new_topic != last_topic)


def rewrite_followup_query(
    query: str,
    conv_state: dict[str, Any],
    selected_account: str | None = None,
) -> dict[str, Any]:
    raw_q = str(query).strip()
    q_low = raw_q.lower()
    topic_shifted = is_topic_shift(raw_q, conv_state)
    pending = conv_state.get("pending_clarification")
    explicit_month = extract_billing_month(raw_q)

    if pending and pending.get("type") == "ambiguous_area" and not topic_shifted:
        candidates: list[str] = pending.get("candidates") or []
        base_area = pending.get("base_area") or ""
        matched_candidate = None

        # 1. Exact or substring match
        for cand in candidates:
            if cand.lower() in q_low or q_low in cand.lower():
                matched_candidate = cand
                break

        # 2. Token-overlap match (e.g., "korangi 5" -> "Korangi No 5", "industrial" -> "Korangi Industrial Area")
        if not matched_candidate:
            stop_words = {"no", "number", "area", "block", "phase", "the", "in", "for", "check", "wala", "wali"}
            q_tokens = {t for t in re.findall(r"[a-z0-9]+", q_low) if t not in stop_words}
            best_score = 0
            for cand in candidates:
                c_tokens = {t for t in re.findall(r"[a-z0-9]+", cand.lower()) if t not in stop_words}
                overlap = len(q_tokens & c_tokens)
                if q_tokens and q_tokens.issubset(c_tokens) and overlap > best_score:
                    best_score = overlap
                    matched_candidate = cand

        # 3. Ordinal / index match (e.g., "1", "first", "pehle wala", "2", "second", "doosra")
        if not matched_candidate and candidates:
            if re.search(r"\b(1|first|pehle|pehla)\b", q_low):
                matched_candidate = candidates[0]
            elif len(candidates) >= 2 and re.search(r"\b(2|second|doosre|doosra)\b", q_low):
                matched_candidate = candidates[1]

        # 4. Block number fallback
        if not matched_candidate:
            m_block = re.search(r"\bblock\s*(\d+[a-z]?)\b", q_low)
            if m_block and base_area:
                candidate_guess = f"{base_area} Block {m_block.group(1).upper()}"
                for cand in candidates:
                    if m_block.group(1).lower() in cand.lower():
                        matched_candidate = cand
                        break
                if not matched_candidate:
                    matched_candidate = candidate_guess

        if matched_candidate:
            rewritten = f"What is the current outage status and upcoming schedule in {matched_candidate}?"
            return {
                "original_query": raw_q,
                "rewritten_query": rewritten,
                "was_rewritten": True,
                "resolved_clarification": True,
                "explicit_month": None,
                "topic_shifted": False,
                "forced_area": matched_candidate,
            }

    last_topic = None if topic_shifted else conv_state.get("last_topic")
    last_month = None if topic_shifted else conv_state.get("last_billing_month")
    last_query = None if topic_shifted else conv_state.get("last_query")
    target_month = explicit_month or last_month
    acct_clause = f" for account {selected_account}" if selected_account else ""

    is_elliptical = (
        len(raw_q.split()) <= 8
        and bool(re.match(r"^(and|what about|how about|why|what was|show|check|for|was that|were those)\b", q_low))
    ) or (explicit_month is not None and "bill" not in q_low and "payment" not in q_low)

    if is_elliptical and last_topic:
        if last_topic == "billing":
            if any(w in q_low for w in ["payment", "paid", "transaction", "txn"]):
                rewritten = (
                    f"Show payment history{acct_clause}"
                    + (f" for billing month {target_month}" if target_month else "")
                    + f" (follow-up to: {last_query})."
                )
            elif any(w in q_low for w in ["why", "high", "reason", "estimated", "slab"]):
                rewritten = (
                    f"Explain why the bill is high or if there was an estimated reading{acct_clause}"
                    + (f" in {target_month}" if target_month else "")
                    + " according to billing and tariff policy."
                )
            elif "month before" in q_low or "more than" in q_low or "less than" in q_low:
                rewritten = (
                    f"Compare billing units and charges{acct_clause} across recent billing months "
                    + (f"relative to {target_month}" if target_month else "")
                    + f" (follow-up to: {last_query})."
                )
            elif target_month:
                rewritten = f"Show bill details{acct_clause} for billing month {target_month}."
            else:
                rewritten = f"Show latest bill details{acct_clause} ({raw_q})."

            return {
                "original_query": raw_q,
                "rewritten_query": rewritten,
                "was_rewritten": rewritten != raw_q,
                "resolved_clarification": False,
                "explicit_month": target_month,
                "topic_shifted": topic_shifted,
                "forced_area": None,
            }

        if last_topic == "outage":
            m_new_area = re.search(r"\b(?:in|for|about|around|near)\s+([A-Za-z][A-Za-z0-9\s\-]{2,25}?)\??$", raw_q, flags=re.IGNORECASE)
            explicit_new_area = m_new_area.group(1).strip() if m_new_area else None
            last_area = None if explicit_new_area else conv_state.get("last_area")
            area_part = f" in {last_area}" if last_area else ""
            rewritten = f"Check outage status and upcoming schedule{area_part} ({raw_q})."
            return {
                "original_query": raw_q,
                "rewritten_query": rewritten,
                "was_rewritten": rewritten != raw_q,
                "resolved_clarification": False,
                "explicit_month": None,
                "topic_shifted": topic_shifted,
                "forced_area": last_area,
            }

    return {
        "original_query": raw_q,
        "rewritten_query": raw_q,
        "was_rewritten": False,
        "resolved_clarification": False,
        "explicit_month": explicit_month,
        "topic_shifted": topic_shifted,
        "forced_area": None,
    }


def evaluate_sentiment_and_escalation(
    query: str,
    evidence: dict[str, Any] | None = None,
    prior_escalations: int = 0,
) -> dict[str, Any]:
    q_low = str(query).lower()
    ev = evidence or {}

    matched_safety = [kw for kw in SAFETY_EMERGENCY_KEYWORDS if kw in q_low]
    matched_urgent = [kw for kw in URGENT_DISTRESS_KEYWORDS if kw in q_low]
    matched_frustrated = [kw for kw in FRUSTRATED_KEYWORDS if kw in q_low]

    est_bill_count = sum(1 for b in (ev.get("bills") or []) if "est" in str(b.get("remarks") or "").lower())
    open_complaints = sum(
        1 for cp in (ev.get("complaints") or [])
        if str(cp.get("complaint_status") or "").lower() not in {"", "closed", "resolved"}
    )

    if matched_safety:
        sentiment = "Safety Emergency"
    elif matched_urgent:
        sentiment = "Urgent / Distressed"
    elif matched_frustrated or est_bill_count >= 2:
        sentiment = "Frustrated"
    else:
        sentiment = "Calm"

    safety_override = bool(matched_safety)
    escalation_reasons: list[str] = []

    if safety_override:
        escalation_reasons.append(f"Safety hazard detected: {', '.join(matched_safety)}")
    if est_bill_count >= 3:
        escalation_reasons.append(f"Repeated estimated readings detected ({est_bill_count} bills)")
    if matched_frustrated and open_complaints > 0:
        escalation_reasons.append(f"Customer frustration with {open_complaints} open complaint(s)")
    elif matched_frustrated and any(str(b.get("bill_status") or "").lower() == "unpaid" for b in (ev.get("bills") or [])):
        escalation_reasons.append("Customer frustration with unpaid bill status")
    if matched_urgent and not safety_override:
        escalation_reasons.append(f"Urgent distress indicators: {', '.join(matched_urgent)}")

    if safety_override:
        priority = "CRITICAL"
    elif est_bill_count >= 3 or (matched_frustrated and open_complaints > 0):
        priority = "HIGH"
    elif escalation_reasons:
        priority = "MEDIUM"
    else:
        priority = "NONE"

    return {
        "sentiment": sentiment,
        "safety_override": safety_override,
        "escalate": bool(escalation_reasons),
        "priority": priority,
        "reasons": escalation_reasons,
        "prior_escalation_count": prior_escalations,
    }


def build_safety_override_response(query: str, evaluation: dict[str, Any]) -> str:
    reasons_str = ", ".join(evaluation.get("reasons") or ["Electrical hazard reported"])
    return (
        "**SAFETY OVERRIDE — IMMEDIATE EMERGENCY ESCALATION**\n\n"
        f"**Trigger Detected:** {reasons_str} (Priority: **CRITICAL**).\n\n"
        "**Immediate Safety Precautions (365 Electric Safety Protocol):**\n"
        "1. **Keep clear immediately:** Do not touch, approach, or attempt to move any sparking, burning, or fallen wires/poles, or stand in water near electrical equipment.\n"
        "2. **Shut off power only if completely safe:** If safe and dry to do so, switch off the main breaker/DB switch from a safe distance.\n"
        "3. **Evacuate & alert others:** Move family, bystanders, and pets away from the hazard zone.\n"
        "4. **Emergency dispatch:** This incident has been flagged for **immediate emergency field/control-room escalation**—please contact 365 Electric Emergency Helpline / emergency services immediately."
    )