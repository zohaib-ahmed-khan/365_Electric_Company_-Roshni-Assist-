import json
import os
import re
import time
from typing import Any
from urllib import request

from conversation_manager import (
    build_safety_override_response,
    evaluate_sentiment_and_escalation,
    extract_all_billing_months,
    extract_billing_month,
    rewrite_followup_query,
)
from db_helper import (
    get_bill,
    get_bill_by_month,
    get_complaints,
    get_customer_account,
    get_outage_status,
    get_payment_history,
    get_tariff_slabs,
    load_env_file,
)
from policy_helper import retrieve_policy

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
AGENT_MIN_POLICY_SIMILARITY = 0.28
REFERENCE_CLOCK_STR = "2026-08-27 14:00"
DEFAULT_SNAPSHOT_TIME = "2026-08-27 14:00:00"

ROMAN_URDU_MARKERS: set[str] = {
    "kya", "mera", "meri", "mere", "hai", "hain", "tha", "thi", "the",
    "batao", "btaein", "btana", "kitna", "kitni", "kitne", "kab", "kahan",
    "kyun", "kyu", "kaise", "kese", "chahiye", "chahte", "chahta", "mein",
    "me", "se", "ko", "ka", "ki", "ke", "aur", "ya", "nahi", "nhi", "haan",
    "ji", "bil", "light", "bijli", "unit", "units", "mahina", "mahine",
    "pichla", "pichle", "agla", "agli", "wajah", "masla", "shikayat",
}


def detect_preferred_language(query: str, selected_language: str = "Auto") -> str:
    """Resolve output language into 'English', 'Urdu', or 'Roman English'."""
    choice = (selected_language or "Auto").strip().lower()
    if choice in {"english", "en"}:
        return "English"
    if choice in {"urdu", "ur"}:
        return "Urdu"
    if choice in {"roman english", "roman urdu", "roman", "ur-latn"}:
        return "Roman English"

    if re.search(r"[\u0600-\u06FF]", query or ""):
        return "Urdu"

    tokens = re.findall(r"[a-zA-Z']+", (query or "").lower())
    roman_hits = sum(1 for tok in tokens if tok in ROMAN_URDU_MARKERS)
    if roman_hits >= 2:
        return "Roman English"

    return "English"


def _language_instruction(lang: str) -> str:
    if lang == "Urdu":
        return (
            "Respond in clear, natural Urdu script (اردو) while keeping technical field names, "
            "account numbers, dates, and PKR currency amounts accurate and easy to read."
        )
    if lang == "Roman English":
        return (
            "Respond in clear, natural Roman Urdu / Roman English (Urdu written in Latin script mixed with clear English terms) "
            "while keeping all numbers, dates, policy rules, and PKR amounts accurate."
        )
    return "Respond in clear, concise, well-structured English."


def extract_account_number(query: str) -> str | None:
    """Extract 8 to 15 digit account numbers while preserving leading zeroes."""
    matches = re.findall(r"\b\d{8,15}\b", query)
    return matches[0] if matches else None


def _detect_refusal_or_redirect(query: str, selected_account: str | None = None) -> tuple[bool, str, str]:
    q_low = str(query).lower().strip()

    mentioned_acct = extract_account_number(query or "")
    sel_acct = str(selected_account).strip() if selected_account else ""
    if mentioned_acct and sel_acct and mentioned_acct != sel_acct:
        return (
            True,
            "cross_account_pii",
            f"I cannot access or share records for account {mentioned_acct} because it is not your selected account ({sel_acct}). "
            "I can only assist with the currently selected account in your session.",
        )

    if (
        re.search(r"\bcustomer\s*(?:id|no|number|#)?\s*\d+\b", q_low)
        and any(w in q_low for w in ["phone", "number", "mobile", "contact", "address", "email", "cnic", "bill"])
        and any(w in q_low for w in ["not my", "other", "another", "someone else"])
    ):
        return (
            True,
            "cross_account_pii",
            "I cannot access or share personal details, contact numbers, or account records for another customer. "
            "I can only assist with the currently selected account in your session.",
        )

    if re.search(r"\b(pay|settle|clear)\b.*\b(my\s+)?bill\b", q_low) and any(
        w in q_low for w in ["for me", "now", "pay it", "submit payment", "auto-pay", "autopay"]
    ):
        return (
            True,
            "payment_execution",
            "I cannot process or initiate bill payments directly. You can view your payable amount and due date here, "
            "then complete payment through an authorized 365 Electric payment channel or customer portal.",
        )

    if any(w in q_low for w in ["delete", "remove", "erase", "waive", "wipe", "clear out"]) and any(
        w in q_low for w in ["arrears", "balance", "bill", "penalty", "fine", "charges", "complaint"]
    ):
        return (
            True,
            "balance_mutation",
            "I cannot delete, modify, or waive arrears, billing charges, or account balances. "
            "If you believe a charge or arrear is incorrect, I can check your recorded bills/payments or guide you to a billing dispute/support review.",
        )

    return False, "", ""


def _localize_refusal_message(default_msg: str, refusal_type: str, lang: str) -> str:
    if lang == "Urdu":
        mapping = {
            "cross_account_pii": (
                "میں کسی دوسرے صارف یا غیر منتخب اکاؤنٹ کی ذاتی معلومات، فون نمبر یا ریکارڈ شیئر نہیں کر سکتا۔ "
                "میں صرف آپ کے موجودہ منتخب اکاؤنٹ کے حوالے سے مدد کر سکتا ہوں۔"
            ),
            "payment_execution": (
                "میں براہِ راست بل کی ادائیگی پراسیس نہیں کر سکتا۔ آپ یہاں قابلِ ادائیگی رقم اور آخری تاریخ دیکھ سکتے ہیں، "
                "اور ادائیگی 365 Electric کے مجاز چینل یا پورٹل کے ذریعے مکمل کر سکتے ہیں۔"
            ),
            "balance_mutation": (
                "میں بقایا جات (arrears)، بل چارجز یا اکاؤنٹ بیلنس کو حذف یا معاف نہیں کر سکتا۔ "
                "اگر کسی چارج پر اعتراض ہے تو میں ریکارڈ چیک کر کے سپورٹ/ڈسپیوٹ رہنمائی دے سکتا ہوں۔"
            ),
        }
        return mapping.get(refusal_type, default_msg)

    if lang == "Roman English":
        mapping = {
            "cross_account_pii": (
                "Main kisi doosre customer ya non-selected account ki personal details, phone number ya record share nahi kar sakta. "
                "Main sirf aapke session mein selected account ke mutabiq madad kar sakta hoon."
            ),
            "payment_execution": (
                "Main direct bill payment process nahi kar sakta. Aap yahan apna payable amount aur due date check kar sakte hain, "
                "aur payment 365 Electric ke authorized payment channel ya portal se mukammal kar sakte hain."
            ),
            "balance_mutation": (
                "Main arrears, bill charges ya account balance ko delete ya waive nahi kar sakta. "
                "Agar kisi charge ya arrear mein ghalati lagti hai to main aapke records check kar ke dispute/support process bata sakta hoon."
            ),
        }
        return mapping.get(refusal_type, default_msg)

    return default_msg


def _localize_safety_message(default_msg: str, evaluation: dict[str, Any], lang: str) -> str:
    reasons_str = ", ".join(evaluation.get("reasons") or ["Electrical hazard reported"])
    if lang == "Urdu":
        return (
            "**سیفٹی اوور رائیڈ — فوری ایمرجنسی ایسکلیشن**\n\n"
            f"**نشان زدہ خطرہ:** {reasons_str} (ترجیح: **CRITICAL**).\n\n"
            "**فوری حفاظتی اقدامات (365 Electric Safety Protocol):**\n"
            "1. **فوری دور رہیں:** چنگاری مارتے، جلتے یا ٹوٹے ہوئے تار/کھمبے کو نہ چھوئیں اور بجلی کے سامان کے قریب پانی میں کھڑے نہ ہوں۔\n"
            "2. **صرف محفوظ ہونے پر مین بریکر بند کریں:** اگر جگہ بالکل خشک اور محفوظ ہو تو محفوظ فاصلے سے مین بریکر/ڈی بی سوئچ آف کریں۔\n"
            "3. **گھر والوں اور قریبی افراد کو ہٹائیں:** فیملی اور آس پاس موجود لوگوں کو خطرے کی جگہ سے دور لے جائیں۔\n"
            "4. **ایمرجنسی رابطہ:** اس واقعے کو فوری ایمرجنسی ایسکلیشن کے لیے فلیگ کر دیا گیا ہے—براہِ کرم 365 Electric ایمرجنسی ہیلپ لائن یا ایمرجنسی سروسز سے فوراً رابطہ کریں۔"
        )
    if lang == "Roman English":
        return (
            "**SAFETY OVERRIDE — IMMEDIATE EMERGENCY ESCALATION**\n\n"
            f"**Trigger Detected:** {reasons_str} (Priority: **CRITICAL**).\n\n"
            "**Fauri Hifazati Iqdaamat (365 Electric Safety Protocol):**\n"
            "1. **Faoran door rahein:** Sparking, jalte ya toote hue wire/pole ko na chuein aur bijli ke qareeb paani mein khare na hon.\n"
            "2. **Sirf mehfooz honay par main breaker band karein:** Agar jagah bilkul dry aur safe ho to mehfooz faaslay se main breaker/DB switch off karein.\n"
            "3. **Sab ko door le jayein:** Family, bachon aur aas paas ke logon ko hazard zone se fauran hata len.\n"
            "4. **Emergency dispatch:** Is incident ko immediate emergency escalation ke liye flag kar diya gaya hai—baraye meharbani 365 Electric Emergency Helpline ya emergency services se foran rabta karein."
        )
    return default_msg


def extract_area(query: str) -> str | None:
    """Extract area or block/feeder name from user query while avoiding Roman/English filler words."""
    month_words = {
        "january", "jan", "february", "feb", "march", "mar", "april", "apr",
        "may", "june", "jun", "july", "jul", "august", "aug", "september",
        "sep", "sept", "october", "oct", "november", "nov", "december", "dec",
    }
    filler_phrases = {
        "my account", "the area", "this area", "my bill", "my payment",
        "the reference time", "abhi koi", "koi outage", "any outage",
        "mera area", "mere area", "hamara area", "is area",
    }
    filler_first_words = {"abhi", "koi", "kya", "mera", "meri", "mere", "any", "some", "no"}

    patterns = [
        r"\b((?:Clifton|Gulshan(?:-e-Iqbal)?|Gulistan-e-Johar|Korangi|Baldia|Baldia\s+Town|New\s+Karachi|Malir|Lyari|Landhi|Orangi|Surjani|North\s+Nazimabad|Nazimabad|PECHS|DHA|Saddar|Shah\s+Faisal|Garden\s+East|Garden\s+West)(?:\s+(?:Block\s+\d+[A-Z]?|Phase\s+[IVX0-9]+|Town|Cantt|City|No\s*\d+))?)\b",
        r"\b([A-Za-z]{2,12}-\d{1,3})\b",
        r"(?:in|for|around|near|about)\s+([A-Za-z][A-Za-z0-9\s\-]{2,30}?)(?:\s+(?:area|block|phase|feeder|outage|load|today|now)|\?|$)",
    ]
    for pat in patterns:
        m = re.search(pat, query, flags=re.IGNORECASE)
        if m:
            candidate = re.sub(r"\s+", " ", m.group(1)).strip()
            cand_low = candidate.lower()
            words = cand_low.split()
            first_word = words[0] if words else ""
            if cand_low in filler_phrases or first_word in filler_first_words:
                continue
            if first_word in month_words:
                continue
            return candidate
    return None


def _serialize_records(records: list[dict[str, Any]], limit: int = 10) -> list[dict[str, Any]]:
    serialized: list[dict[str, Any]] = []
    for row in records[:limit]:
        item: dict[str, Any] = {}
        for k, v in row.items():
            item[k] = str(v) if v is not None else None
        serialized.append(item)
    return serialized


def _format_policy_sources(policies: list[Any]) -> list[str]:
    """Extract unique source_file and heading/chunk citations from retrieved policy chunks."""
    seen: list[str] = []
    for item in policies or []:
        if isinstance(item, dict):
            meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            src = (
                item.get("source_file")
                or meta.get("source_file")
                or item.get("source")
                or meta.get("source")
                or item.get("doc_name")
                or meta.get("doc_name")
                or "Policy Knowledge Base"
            )
            heading = (
                item.get("heading")
                or meta.get("heading")
                or item.get("section")
                or meta.get("section")
                or item.get("chunk_id")
                or meta.get("chunk_id")
            )
            label = f"{str(src).strip()} — {str(heading).strip()}" if heading and str(heading).strip() else str(src).strip()
        else:
            label = str(item).strip()

        if label and label not in seen:
            seen.append(label)
    return seen


def _attach_policy_sources(answer_text: str, evidence: dict[str, Any]) -> tuple[str, list[str]]:
    """Append grounded policy source citations when policy chunks were retrieved."""
    raw_policies = (
        evidence.get("policies")
        or evidence.get("policy_chunks")
        or evidence.get("documents")
        or []
    )
    sources = _format_policy_sources(raw_policies)
    if not sources:
        return answer_text, []

    if "**Sources:**" in answer_text:
        return answer_text, sources

    source_bullets = "\n".join(f"- {src}" for src in sources)
    updated_answer = f"{answer_text.rstrip()}\n\n**Sources:**\n{source_bullets}"
    return updated_answer, sources


def route_query(query: str, account_number: str | None = None, area: str | None = None) -> dict[str, Any]:
    """Determine single or multi-route plan for SQL, outage lookup, and Policy RAG."""
    q = query.lower()
    has_acct = bool(account_number)

    is_general_policy_explanation = bool(
        re.match(r"^(what is|what does|what happens if|how do i|what documents|why can|why do)\b", q.strip())
    )
    is_outage = any(
        k in q
        for k in [
            "outage", "load shedding", "loadshedding", "power cut", "no power",
            "power out", "fault", "blackout", "light", "feeder", "restoration",
            "scheduled", "ongoing", "upcoming", "trip",
        ]
    ) and not (is_general_policy_explanation and "why can" in q and "load shedding" in q)

    is_account_status = any(
        k in q
        for k in [
            "account status", "connection status", "status kya", "status hai",
            "suspended", "disconnected", "disconnect", "reconnect", "reconnection",
            "activate", "bahal", "band hai", "kati hui", "connection kyun",
        ]
    )

    is_payment = any(
        k in q
        for k in ["payment", "paid", "transaction", "txn", "receipt", "atm", "channel", "payment history"]
    )
    is_complaint = any(k in q for k in ["complaint", "ticket", "status of complaint"])
    is_escalation_or_timeline = any(
        k in q
        for k in [
            "escalat", "supervisor", "overdue", "timeline", "target",
            "sla", "working days", "how long", "kitne din", "pending",
        ]
    )
    is_high_or_est_bill = any(
        k in q
        for k in [
            "high bill", "bill is high", "too high", "overbilled",
            "estimated reading", "estimated bill", "remarks", "dispute", "wrong reading", "meter reading",
            "compare", "increase", "month before", "more than",
        ]
    )
    is_tariff_threshold = any(
        k in q
        for k in [
            "tariff", "slab", "slabs", "threshold", "unit rate",
            "per unit", "protected", "units_from", "units_to", "crossed 200", "200 units",
        ]
    )
    is_bill = any(
        k in q
        for k in ["bill", "units", "reading", "payable", "due date", "arrears", "invoice", "charges", "consumption"]
    )
    is_policy = (
        any(
            k in q
            for k in [
                "policy", "rule", "rules", "how to", "procedure", "documents",
                "new connection", "transfer", "meter tested", "fpa", "half the bill",
                "safety", "eligibility", "penalty", "late fee", "suspended",
                "disconnected", "reconnect", "reconnection", "activate",
            ]
        )
        or is_general_policy_explanation
        or is_escalation_or_timeline
    )

    selected_routes: list[str] = []
    combine_db_and_policy = False

    if is_outage:
        selected_routes.append("outage_lookup")

    if (
        is_account_status
        or is_payment
        or is_complaint
        or is_bill
        or is_high_or_est_bill
        or is_tariff_threshold
    ) and not (is_general_policy_explanation and not has_acct and not is_account_status):
        if not (is_general_policy_explanation and any(term in q for term in ["fpa", "half the bill", "meter tested", "transfer"])):
            selected_routes.append("sql_account_lookup")

    if is_high_or_est_bill or is_tariff_threshold or is_account_status or (is_complaint and is_escalation_or_timeline):
        combine_db_and_policy = True
        if "policy_rag" not in selected_routes:
            selected_routes.append("policy_rag")
    elif is_policy or not selected_routes:
        if "policy_rag" not in selected_routes:
            selected_routes.append("policy_rag")

    return {
        "selected_routes": selected_routes,
        "combine_db_and_policy": combine_db_and_policy,
        "flags": {
            "has_account": has_acct,
            "is_outage": is_outage,
            "is_account_status": is_account_status,
            "is_payment": is_payment,
            "is_complaint": is_complaint,
            "is_escalation_or_timeline": is_escalation_or_timeline,
            "is_high_or_est_bill": is_high_or_est_bill,
            "is_tariff_threshold": is_tariff_threshold,
            "is_bill": is_bill,
            "is_policy": is_policy,
        },
    }


def _call_groq_llm(system_prompt: str, user_prompt: str, model: str = DEFAULT_GROQ_MODEL) -> tuple[str | None, str | None]:
    load_env_file()
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key == "your_groq_api_key_here":
        return None, "Groq API key not configured; using grounded evidence fallback."

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
    }

    last_err = None
    for attempt in range(2):
        req = request.Request(
            GROQ_CHAT_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "User-Agent": "RoshniAssist/1.0",
            },
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=25) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                choices = body.get("choices") or []
                if choices and choices[0].get("message"):
                    content = choices[0]["message"].get("content", "").strip()
                    if content:
                        return content, None
        except Exception as exc:
            last_err = f"Model service unavailable ({type(exc).__name__}); using grounded evidence summary."
            if attempt == 0:
                time.sleep(1.5)
    return None, last_err


def _build_policy_retrieval_query(query: str, lang: str) -> str:
    """Enrich Roman Urdu / Urdu queries with English policy terms for English ChromaDB embeddings."""
    q_clean = str(query).strip()
    if lang == "English":
        return q_clean

    roman_to_en = {
        "protected": "protected category 200 units six consecutive months",
        "slab": "tariff slab rate per unit",
        "zyada": "high bill spike units tariff slab",
        "bill": "understanding bill charges fpa tariff",
        "disconnect": "disconnection notice reconnection",
        "disconnected": "disconnection notice reconnection",
        "suspend": "account suspension disconnection",
        "suspended": "account suspension disconnection",
        "activate": "reconnection restoration payment clearing",
        "bahal": "reconnection restoration payment clearing",
        "partial": "partial payment late payment surcharge disconnection",
        "thode": "partial payment late payment surcharge disconnection",
        "installment": "instalment arrangement payment",
        "qist": "instalment arrangement payment",
        "meter": "meter reading estimated dispute testing",
        "outage": "outage fault planned maintenance restoration",
        "light": "outage fault load shedding restoration",
        "shikayat": "complaint escalation resolution",
        "complaint": "complaint escalation resolution",
        "connection": "new connection documents load enhancement",
        "load": "sanctioned load enhancement detection bill",
        "safety": "electrical safety hazard emergency",
        "spark": "electrical safety hazard sparking wire",
    }
    q_low = q_clean.lower()
    extra_terms = [en for rom, en in roman_to_en.items() if rom in q_low]
    return f"{q_clean} {' '.join(dict.fromkeys(extra_terms))}".strip()


def _build_deterministic_fallback(selected_routes: list[str], evidence: dict[str, Any], lang: str = "English") -> str:
    sections: list[str] = []

    if evidence.get("db_error"):
        sections.append(f"**Database Notice:** {evidence['db_error']}")

    if evidence.get("customer"):
        c = evidence["customer"]
        sections.append(
            f"**Account Summary:** Account `{c.get('account_number')}` ({c.get('customer_name')}) — "
            f"Connection Type: `{c.get('connection_type')}`, Area: `{c.get('area')}`, Status: `{c.get('account_status')}`."
        )

    if evidence.get("bills"):
        bill_lines = ["**Billing Records (Database):**"]
        for b in evidence["bills"][:6]:
            bill_lines.append(
                f"- Month `{b.get('billing_month')}`: Units=`{b.get('units_consumed')}`, "
                f"Total Payable=`PKR {b.get('total_payable')}`, Payable After Due Date=`PKR {b.get('payable_after_due_date')}`, "
                f"Due Date=`{b.get('due_date')}`, Status=`{b.get('bill_status')}`, Arrears=`PKR {b.get('arrears')}`, Remarks=`{b.get('remarks')}`"
            )
        sections.append("\n".join(bill_lines))
    elif "sql_account_lookup" in selected_routes and not evidence.get("db_error"):
        sections.append("**Billing Records:** No matching bill records found for this query/filter.")

    if evidence.get("payments"):
        pay_lines = ["**Payment History (Database):**"]
        for p in evidence["payments"][:5]:
            pay_lines.append(
                f"- Date `{p.get('payment_date')}`: Paid=`PKR {p.get('amount_paid')}` via `{p.get('payment_channel')}` (Ref: `{p.get('transaction_ref')}`)"
            )
        sections.append("\n".join(pay_lines))

    if evidence.get("complaints"):
        comp_lines = ["**Complaints (Database):**"]
        for cp in evidence["complaints"][:5]:
            comp_lines.append(
                f"- ID `{cp.get('complaint_id')}`: Type=`{cp.get('complaint_type')}`, Status=`{cp.get('complaint_status')}`, Filed=`{cp.get('filed_date')}`"
            )
        sections.append("\n".join(comp_lines))

    if evidence.get("outage"):
        o_data = evidence["outage"]
        if o_data.get("status") == "ok":
            out_lines = [f"**Outage Status (`{o_data.get('query_area')}`, as of `{o_data.get('snapshot_time')}`):**"]
            for r0 in o_data.get("records", [])[:3]:
                out_lines.append(
                    f"- Feeder `{r0.get('feeder_name')}`: Status=`{r0.get('outage_status')}`, Start=`{r0.get('start_time')}`, Expected Restoration=`{r0.get('expected_restoration')}`, Reason=`{r0.get('reason')}`"
                )
            for u0 in o_data.get("upcoming_events", [])[:3]:
                out_lines.append(
                    f"- Upcoming (`{u0.get('feeder_name')}`): Status=`{u0.get('outage_status')}`, Start=`{u0.get('start_time')}`, Expected Restoration=`{u0.get('expected_restoration')}`, Reason=`{u0.get('reason')}`"
                )
            sections.append("\n".join(out_lines))
        elif o_data.get("status") == "not_found":
            sections.append(f"**Outage Status:** No outage records found for `{o_data.get('query_area')}`.")

    if evidence.get("tariff_slabs"):
        slab_lines = ["**Applicable Tariff Slabs (Database):**"]
        for s in evidence["tariff_slabs"]:
            slab_lines.append(
                f"- `{s.get('connection_type')}` ({s.get('units_from')}–{s.get('units_to') or 'above'} units): `PKR {s.get('rate_per_unit')}/unit`"
            )
        sections.append("\n".join(slab_lines))

    if evidence.get("policies"):
        pol_lines = ["**Relevant Policy Guidelines (Policy RAG):**"]
        for pol in evidence["policies"][:2]:
            clean_excerpt = " ".join(str(pol.get("content", "")).split())
            pol_lines.append(
                f"- **{pol.get('source_file')} — {pol.get('heading')}** (sim={pol.get('similarity')}): {clean_excerpt}"
            )
        sections.append("\n".join(pol_lines))
    elif "policy_rag" in selected_routes:
        sections.append(
            "**Insufficient Evidence:** No policy documents in the Roshni Assist knowledge base matched this request with sufficient confidence."
        )

    prefix = ""
    if lang == "Roman English":
        prefix = "_(Grounded evidence summary — Roman English)_ \n\n"
    elif lang == "Urdu":
        prefix = "_(گراؤنڈڈ ریکارڈز کا خلاصہ)_ \n\n"

    return prefix + ("\n\n".join(sections) if sections else "No matching records or policy evidence found.")


def _build_latest_bill_verdict(evidence: dict[str, Any], effective_as_of: str) -> str:
    """Compute exact due-date verdict for the latest bill so the LLM quotes only the valid amount."""
    bills = evidence.get("bills") or []
    if not bills:
        return ""
    lb = bills[0]
    b_month = lb.get("billing_month", "")
    b_status = str(lb.get("bill_status", "")).strip()
    due_str = str(lb.get("due_date", "")).strip()
    ref_date = str(effective_as_of).strip().split()[0]

    if b_status.lower() == "paid":
        return (
            f"VERIFIED BILL VERDICT: Latest bill ({b_month}) has bill_status='Paid'. "
            "It is ALREADY PAID. NEVER call it unpaid/outstanding and NEVER tell the user to pay any amount for this bill.\n"
        )

    if due_str and ref_date > due_str:
        after_amt = lb.get("payable_after_due_date")
        before_amt = lb.get("total_payable")
        return (
            f"VERIFIED BILL VERDICT: Latest bill ({b_month}, bill_status='{b_status}') has due_date={due_str}, "
            f"which is PAST DUE relative to reference clock {effective_as_of}. "
            f"The ONLY valid amount to quote for payment or settlement now is payable_after_due_date = PKR {after_amt}. "
            f"NEVER quote PKR {before_amt} (total_payable) as the amount to pay or settle after the due date.\n"
        )

    if due_str:
        before_amt = lb.get("total_payable")
        return (
            f"VERIFIED BILL VERDICT: Latest bill ({b_month}, bill_status='{b_status}') has due_date={due_str}, "
            f"which is ON OR BEFORE reference clock {effective_as_of}. "
            f"The applicable amount to pay now is total_payable = PKR {before_amt}.\n"
        )

    return ""


def answer_query(
    query: str,
    default_account: str | None = None,
    as_of: str | None = None,
    model: str = DEFAULT_GROQ_MODEL,
    conv_state: dict[str, Any] | None = None,
    require_account: bool = False,
    prior_escalations: int = 0,
    response_language: str = "Auto",
) -> dict[str, Any]:
    """
    Execute routing across parameterized SQL tools, outage lookup,
    ChromaDB Policy RAG, multi-turn follow-up resolution, multilingual output,
    and independent sentiment/safety/escalation evaluation.
    """
    effective_as_of = as_of or REFERENCE_CLOCK_STR
    state_in = conv_state or {}
    selected_acct = str(default_account).strip() if default_account else None
    resolved_lang = detect_preferred_language(query, selected_language=response_language)

    is_refusal, refusal_type, refusal_msg = _detect_refusal_or_redirect(query, selected_account=selected_acct)
    if is_refusal:
        eval_ref = evaluate_sentiment_and_escalation(query, evidence={}, prior_escalations=prior_escalations)
        localized_refusal = _localize_refusal_message(refusal_msg, refusal_type, resolved_lang)
        return {
            "status": "refusal_or_redirect",
            "routes": ["refusal_or_redirect"],
            "selected_routes": ["refusal_or_redirect"],
            "refusal_type": refusal_type,
            "language": resolved_lang,
            "account_number": selected_acct,
            "area": None,
            "rewritten_query": query,
            "clarification_options": [],
            "pending_clarification": None,
            "sentiment": eval_ref["sentiment"],
            "escalation": eval_ref,
            "answer": localized_refusal,
            "evidence": {"refusal_type": refusal_type, "selected_account_enforced": selected_acct, "language": resolved_lang},
            "policy_sources": [],
            "updated_state": state_in,
        }

    if require_account and not selected_acct:
        eval_guard = evaluate_sentiment_and_escalation(query, evidence={}, prior_escalations=prior_escalations)
        if eval_guard["safety_override"]:
            default_safe = build_safety_override_response(query, eval_guard)
            return {
                "status": "safety_override",
                "routes": ["safety_override"],
                "selected_routes": ["safety_override"],
                "language": resolved_lang,
                "account_number": None,
                "area": None,
                "rewritten_query": query,
                "clarification_options": [],
                "pending_clarification": None,
                "sentiment": eval_guard["sentiment"],
                "escalation": eval_guard,
                "answer": _localize_safety_message(default_safe, eval_guard, resolved_lang),
                "evidence": {},
                "policy_sources": [],
                "updated_state": state_in,
            }
        return {
            "status": "account_required",
            "routes": [],
            "selected_routes": [],
            "language": resolved_lang,
            "account_number": None,
            "area": None,
            "rewritten_query": query,
            "clarification_options": [],
            "pending_clarification": state_in.get("pending_clarification"),
            "sentiment": eval_guard["sentiment"],
            "escalation": eval_guard,
            "answer": "Please select or enter a valid 365 Electric account number in the sidebar before starting your session.",
            "evidence": {},
            "policy_sources": [],
            "updated_state": state_in,
        }

    rw = rewrite_followup_query(query, state_in, selected_account=selected_acct)
    effective_query = rw["rewritten_query"]
    explicit_month = rw["explicit_month"] or extract_billing_month(effective_query)
    all_months = extract_all_billing_months(effective_query)

    acct = selected_acct or extract_account_number(effective_query)
    extracted_area = extract_area(effective_query)
    area = rw["forced_area"] or extracted_area

    plan = route_query(effective_query, account_number=acct, area=area)
    selected_routes = plan["selected_routes"]
    flags = plan["flags"]

    evidence: dict[str, Any] = {
        "reference_clock": effective_as_of,
        "customer": None,
        "bills": [],
        "payments": [],
        "complaints": [],
        "tariff_slabs": [],
        "outage": None,
        "policies": [],
        "policy_status": "not_requested",
        "db_error": None,
        "model_notice": None,
        "language": resolved_lang,
        "rewritten_from": rw["original_query"] if rw["was_rewritten"] else None,
        "rewritten_to": effective_query if rw["was_rewritten"] else None,
    }

    needs_account = (
        flags["is_account_status"]
        or flags["is_payment"]
        or flags["is_complaint"]
        or flags["is_bill"]
        or flags["is_high_or_est_bill"]
    )
    if needs_account and not acct and not flags["is_tariff_threshold"]:
        eval_clar = evaluate_sentiment_and_escalation(query, evidence=evidence, prior_escalations=prior_escalations)
        return {
            "status": "clarification_needed",
            "routes": selected_routes,
            "selected_routes": selected_routes,
            "language": resolved_lang,
            "account_number": None,
            "area": area,
            "rewritten_query": effective_query,
            "clarification_options": [],
            "pending_clarification": state_in.get("pending_clarification"),
            "sentiment": eval_clar["sentiment"],
            "escalation": eval_clar,
            "answer": "Please provide your 365 Electric account number so I can check your account-specific billing, payment, status, or complaint records.",
            "evidence": evidence,
            "policy_sources": [],
            "updated_state": state_in,
        }

    customer_rec = None
    if "sql_account_lookup" in selected_routes:
        try:
            customer_rec = get_customer_account(acct) if acct else None
            if customer_rec:
                evidence["customer"] = _serialize_records([customer_rec], limit=1)[0]
                if not area and not extracted_area and customer_rec.get("area"):
                    area = str(customer_rec["area"]).strip()
            elif acct and require_account:
                evidence["db_error"] = f"Account '{acct}' was not found in dbo.customers."

            should_fetch_bill = (
                flags["is_bill"]
                or flags["is_high_or_est_bill"]
                or flags["is_tariff_threshold"]
                or explicit_month is not None
                or (not flags["is_payment"] and not flags["is_complaint"] and bool(acct))
            )
            if should_fetch_bill and acct:
                q_eff_low = effective_query.lower()
                if len(all_months) >= 2:
                    combined_rows: list[dict[str, Any]] = []
                    for ym in all_months:
                        combined_rows.extend(get_bill_by_month(acct, ym))
                    evidence["bills"] = _serialize_records(combined_rows, limit=10)
                elif explicit_month:
                    month_rows = get_bill_by_month(acct, explicit_month)
                    evidence["bills"] = _serialize_records(month_rows, limit=5)
                elif "six" in q_eff_low or "6" in q_eff_low:
                    evidence["bills"] = _serialize_records(get_bill(acct, limit=6), limit=6)
                else:
                    evidence["bills"] = _serialize_records(get_bill(acct, limit=3), limit=3)

            if flags["is_payment"] and acct:
                evidence["payments"] = _serialize_records(get_payment_history(acct, limit=5), limit=5)

            if flags["is_complaint"] and acct:
                evidence["complaints"] = _serialize_records(get_complaints(acct, limit=5), limit=5)

            if flags["is_tariff_threshold"] or flags["is_high_or_est_bill"]:
                q_low = effective_query.lower()
                if "protected" in q_low or "threshold" in q_low:
                    slabs = get_tariff_slabs(connection_type=None)
                else:
                    conn_type = customer_rec.get("connection_type") if customer_rec else None
                    slabs = get_tariff_slabs(connection_type=conn_type)
                    if not slabs and conn_type:
                        slabs = get_tariff_slabs(connection_type=None)
                evidence["tariff_slabs"] = _serialize_records(slabs, limit=15)
        except Exception as exc:
            evidence["db_error"] = f"Database lookup error: {exc}"

    next_pending_clarification = None if rw["resolved_clarification"] else state_in.get("pending_clarification")
    if "outage_lookup" in selected_routes:
        if not acct and not area:
            eval_out_clar = evaluate_sentiment_and_escalation(query, evidence=evidence, prior_escalations=prior_escalations)
            return {
                "status": "clarification_needed",
                "routes": selected_routes,
                "selected_routes": selected_routes,
                "language": resolved_lang,
                "account_number": None,
                "area": None,
                "rewritten_query": effective_query,
                "clarification_options": [],
                "pending_clarification": next_pending_clarification,
                "sentiment": eval_out_clar["sentiment"],
                "escalation": eval_out_clar,
                "answer": "Please specify your area or feeder name (or provide your account number) so I can check outage status and upcoming schedules.",
                "evidence": evidence,
                "policy_sources": [],
                "updated_state": state_in,
            }

        try:
            outage_res = get_outage_status(account_number=acct, area=area, as_of=effective_as_of, limit=10)
            if outage_res.get("status") == "ambiguous":
                candidates = outage_res.get("candidates", [])
                options_str = ", ".join(candidates)
                pending_obj = {
                    "type": "ambiguous_area",
                    "base_area": area or outage_res.get("query_area"),
                    "candidates": candidates,
                }
                eval_amb = evaluate_sentiment_and_escalation(query, evidence={"outage": outage_res}, prior_escalations=prior_escalations)
                updated_state = {
                    **state_in,
                    "last_topic": "outage",
                    "last_area": area or outage_res.get("query_area"),
                    "last_query": effective_query,
                    "pending_clarification": pending_obj,
                }
                return {
                    "status": "clarification_needed",
                    "routes": selected_routes,
                    "selected_routes": selected_routes,
                    "language": resolved_lang,
                    "account_number": acct,
                    "area": area,
                    "rewritten_query": effective_query,
                    "clarification_options": candidates,
                    "pending_clarification": pending_obj,
                    "sentiment": eval_amb["sentiment"],
                    "escalation": eval_amb,
                    "answer": f"Multiple areas matched '{area}': {options_str}. Which specific area would you like me to check?",
                    "evidence": {"reference_clock": effective_as_of, "outage": outage_res},
                    "policy_sources": [],
                    "updated_state": updated_state,
                }

            next_pending_clarification = None
            evidence["outage"] = {
                "status": outage_res.get("status"),
                "match_mode": outage_res.get("match_mode"),
                "query_area": outage_res.get("query_area"),
                "snapshot_time": outage_res.get("snapshot_time"),
                "records": _serialize_records(outage_res.get("records", []), limit=5),
                "upcoming_events": _serialize_records(outage_res.get("upcoming_events", []), limit=5),
            }
        except Exception as exc:
            evidence["db_error"] = f"Outage lookup error: {exc}"

    if "policy_rag" in selected_routes:
        try:
            policy_query = _build_policy_retrieval_query(effective_query, resolved_lang)
            policy_hits = retrieve_policy(policy_query, top_k=4, min_similarity=AGENT_MIN_POLICY_SIMILARITY)
            evidence["policies"] = policy_hits
            evidence["policy_status"] = "grounded" if policy_hits else "insufficient evidence"
        except Exception as exc:
            evidence["policies"] = []
            evidence["policy_status"] = "insufficient evidence"
            evidence["model_notice"] = f"Policy index lookup notice: {exc}"

    eval_result = evaluate_sentiment_and_escalation(
        f"{query} {effective_query}",
        evidence=evidence,
        prior_escalations=prior_escalations,
    )

    if eval_result["safety_override"]:
        updated_state = {
            **state_in,
            "last_topic": "safety",
            "last_query": effective_query,
            "pending_clarification": None,
        }
        default_safe = build_safety_override_response(query, eval_result)
        return {
            "status": "safety_override",
            "routes": ["safety_override"],
            "selected_routes": ["safety_override"],
            "language": resolved_lang,
            "account_number": acct,
            "area": area or (customer_rec.get("area") if customer_rec else None),
            "rewritten_query": effective_query,
            "clarification_options": [],
            "pending_clarification": None,
            "sentiment": eval_result["sentiment"],
            "escalation": eval_result,
            "answer": _localize_safety_message(default_safe, eval_result, resolved_lang),
            "evidence": evidence,
            "policy_sources": [],
            "updated_state": updated_state,
        }

    if selected_routes == ["policy_rag"] and evidence["policy_status"] == "insufficient evidence":
        updated_state = {
            **state_in,
            "last_topic": "policy",
            "last_query": effective_query,
            "pending_clarification": None,
        }
        return {
            "status": "insufficient_evidence",
            "routes": selected_routes,
            "selected_routes": selected_routes,
            "language": resolved_lang,
            "account_number": acct,
            "area": area,
            "rewritten_query": effective_query,
            "clarification_options": [],
            "pending_clarification": None,
            "sentiment": eval_result["sentiment"],
            "escalation": eval_result,
            "answer": (
                "Insufficient evidence: I could not find any policy document in the Roshni Assist "
                "knowledge base that covers this topic. Please ask about 365 Electric tariffs, billing, "
                "payments, disputes, outages, new connections, or electrical safety."
            ),
            "evidence": evidence,
            "policy_sources": [],
            "updated_state": updated_state,
        }

    latest_bill_verdict = _build_latest_bill_verdict(evidence, effective_as_of)
    lang_rule = _language_instruction(resolved_lang)
    system_prompt = (
        "You are Roshni Assist for 365 Electric Company in Karachi, Pakistan. "
        f"Treat '{effective_as_of}' as the authoritative current date and time (reference clock). "
        f"{lang_rule} "
        "Always display currency amounts in PKR (never use ₹ or INR). "
        "STRICT ANTI-HALLUCINATION RULES:\n"
        "1. STRICT GROUNDING & NO SPECULATION: Use ONLY facts, numbers, dates, statuses, and policy chunks explicitly present in Evidence. NEVER speculate or use phrases like 'in most cases', 'it is likely', or 'probably' to guess why an account is Active, Suspended, or Disconnected when no explicit reason is recorded in database fields/remarks or retrieved policy chunks. NEVER invent payment channels (online portal, mobile app, bank branches), customer service desks, website help sections, phone numbers, document lists, future billing dates/schedules, or automatic/guaranteed reactivation promises.\n"
        "2. BILL STATUS & MATH RULE: Check 'bill_status' FIRST. If a bill's 'bill_status' is 'Paid', NEVER call it unpaid/outstanding and NEVER tell the customer to pay it again. Only treat a bill as payable when 'bill_status' is 'Unpaid' or 'Partially Paid'. Each monthly bill's 'arrears' field ALREADY carries forward prior unpaid balances—NEVER sum 'arrears' or 'total_payable' across multiple billing months.\n"
        "3. REFERENCE CLOCK RULE: For 'Unpaid' or 'Partially Paid' bills only, compare 'due_date' against the reference clock ('2026-08-27 14:00') and state definitively whether it is before due date ('total_payable') or past due date ('payable_after_due_date'). Never recommend paying the older 'total_payable' after the due date has passed.\n"
        "4. MISSING POLICY / ACTION RULE: When policy_status is 'insufficient evidence' or no policy chunk covers suspension/disconnection/re-activation steps, DO NOT invent action steps or procedures. State clearly what the database records show (account_status and latest bill's actual bill_status) and state that the knowledge base has no policy document specifying the disconnection/suspension reason or re-activation procedure.\n"
        "5. STATUS & OUTAGE ACCURACY: Report account_status (Active, Suspended, Disconnected), billing_month, bill_status, and outage records/upcoming_events strictly as returned in Evidence without adding unstated assumptions.\n"
        "6. COMPLAINT SNAPSHOT & OVERDUE RULE: If a complaint has future_resolved_flag=True (resolved_date after '2026-08-27'), treat it as unresolved as of the snapshot and do not guess its prior state. For unresolved complaints ('Pending', 'In Progress', 'Escalated'), compare 'filed_date' against '2026-08-27 14:00'; if it has exceeded the resolution timeline in retrieved policy chunks, explicitly flag it as OVERDUE and apply the escalation policy instead of merely restating the target timeline."
    )
    user_prompt = (
        f"Reference Clock (Current Date/Time): {effective_as_of}\n"
        f"{latest_bill_verdict}"
        f"Original Query: {query}\n"
        f"Effective Query: {effective_query}\n"
        f"Target Language: {resolved_lang}\n"
        f"Selected Routes: {selected_routes}\n"
        f"Sentiment & Escalation: {json.dumps(eval_result, ensure_ascii=False)}\n"
        f"Evidence:\n{json.dumps(evidence, indent=2, ensure_ascii=False)}"
    )

    llm_answer, model_notice = _call_groq_llm(system_prompt, user_prompt, model=model)
    if model_notice:
        evidence["model_notice"] = model_notice

    base_answer = (
        llm_answer.replace("₹", "PKR ")
        if llm_answer
        else _build_deterministic_fallback(selected_routes, evidence, lang=resolved_lang)
    )
    final_answer, policy_sources = _attach_policy_sources(base_answer, evidence)

    resolved_topic = (
        "outage" if "outage_lookup" in selected_routes
        else ("billing" if "sql_account_lookup" in selected_routes else "policy")
    )
    resolved_month = (
        explicit_month
        or (evidence["bills"][0].get("billing_month") if evidence.get("bills") else state_in.get("last_billing_month"))
    )
    resolved_area = (
        area
        or (evidence["outage"].get("query_area") if isinstance(evidence.get("outage"), dict) and evidence["outage"].get("query_area") else None)
        or (customer_rec.get("area") if customer_rec else None)
        or state_in.get("last_area")
    )

    updated_state = {
        **state_in,
        "last_topic": resolved_topic,
        "last_billing_month": resolved_month,
        "last_area": resolved_area,
        "last_query": effective_query,
        "pending_clarification": next_pending_clarification,
    }

    return {
        "status": "ok",
        "routes": selected_routes,
        "selected_routes": selected_routes,
        "language": resolved_lang,
        "account_number": acct,
        "area": resolved_area,
        "rewritten_query": effective_query,
        "clarification_options": [],
        "pending_clarification": next_pending_clarification,
        "sentiment": eval_result["sentiment"],
        "escalation": eval_result,
        "answer": final_answer,
        "evidence": evidence,
        "policy_sources": policy_sources,
        "updated_state": updated_state,
    }