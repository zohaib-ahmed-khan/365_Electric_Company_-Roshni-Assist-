# Failure Analysis — Roshni Assist (365 Electric Company)

- **Reference Snapshot Clock:** `2026-08-27 14:00:00`
- **Evaluation Status:** `35/35` routing match and `35/35` `PASS` (`run_eval_27_plus_5.py`) | Week 4 End-to-End: `7/7` Passed (`run_week4_checkpoint.py`)

---

## 1. Key Issues Resolved During Development & 35-Query Evaluation

1. **Routing & Refusal Boundaries (`roshni_agent.py`):** Outage/fault prompts (`T16` Korangi fault, `T20` Orangi 11-hour no power) could misroute to `policy_rag` or `sql_account_lookup`, while general policy queries (`T08` FPA on bill, `T11` half bill, `T12` neighbouring area load shedding) risked SQL/outage routing. Refusal/redirect cases (`T25` pay bill, `T26` customer ID 47 phone number, `T27` delete arrears) also needed an explicit pre-route boundary.
2. **Multi-Turn Follow-Ups & Month/History Limits (`conversation_manager.py` & `roshni_agent.py`):** Area follow-ups (`T23b` `"what about Korangi?"` after Malir) could retain a stale `forced_area`, `"was that more than the month before?"` (`T24b`) missed billing comparison routing, `get_bill(acct, limit=3)` capped six-month consumption (`T05`) at 3 rows, and `extract_billing_month()` returned only one month for June + May comparisons (`T17`).
3. **Read-Only Enforcement, Grounded Citations & Empty/API Edge Cases (`db_helper.py`, `roshni_agent.py`, `app.py`):** Connection-level read-only guards, visible `**Sources:**` citations on policy-grounded answers, empty/unknown account or month handling (`W4-04`, `A01`), LLM rate-limit/timeout fallbacks, and telemetry/quick-turn UI controls required explicit hardening.

---

## 2. Root Causes

- **Keyword & Pre-Route Guard Gaps:** `route_query()` and `extract_area()` lacked outage keywords (`"no power"`, `"fault"`, `"power out"`, `"blackout"`), policy explanation guards, and a dedicated `_detect_refusal_or_redirect()` gate prior to SQL/RAG execution.
- **Session State & Query Extraction Limits:** `rewrite_followup_query()` kept `last_area` even when a new area was named and lacked `"was that"` / `"month before"` rules; `extract_billing_month()` stopped at the first match; and `get_bill()` defaulted to `limit=3`.
- **Missing Connection/Fallback Hardening:** `get_readonly_connection()` lacked explicit read-only connection flags and `_assert_readonly_sql()`, while external Groq calls needed deterministic grounded fallbacks when transient errors occur.

---

## 3. Fixes Applied

- **Refined Routing & Refusal Gate:** Added `_detect_refusal_or_redirect()` (`status="refusal_or_redirect"`, `routes=["refusal_or_redirect"]`), expanded outage/policy guards in `route_query()` and `"about"` handling in `extract_area()`, and attached `**Sources:**` via `_format_policy_sources()` and `_attach_policy_sources()`.
- **Fixed Follow-Ups & Multi-Month Retrieval:** Updated `rewrite_followup_query()` so explicit new areas clear stale `forced_area` and month-over-month prompts rewrite cleanly; added `extract_all_billing_months()`; and supported `limit=6` for six-month consumption queries while maintaining `conv_state` and selected account scope.
- **Hardened DB, Fallbacks & UI:** Added `ApplicationIntent=ReadOnly`, `readonly=True`, `SET TRANSACTION READ ONLY;`, and `_assert_readonly_sql()` in `db_helper.py`; added retry + `_build_deterministic_fallback()` in `roshni_agent.py`; and added `_submit_turn()` quick triggers plus `policy_sources` in the `app.py` telemetry drawer.

---

## 4. Remaining Limitations & Data Boundaries

- **Fixed Snapshot & Untouched Source CSVs:** All original CSV files in `data/` remain completely unchanged, and all billing, complaint, and outage evaluations are frozen to reference timestamp `2026-08-27 14:00:00`.
- **Dataset Conflicts & Arrears Rules:** `dbo.bills.arrears` is a carry-forward balance (`SUM(arrears)` is never used), 6 complaints with `resolved_date > 2026-08-27 14:00:00` are treated as unresolved without guessing prior intermediate states, and synthetic billing rows can show earlier tariff-protection reversions than the 6-month `<= 200` unit rule (`01-tariff-structure.md`).
- **Operational & Runtime Scope:** Relies on external Groq API calls (mitigated via retry and deterministic fallback) and single-session Streamlit state rather than multi-tenant authentication.

---

## Disclaimer & Academic Note

- All customer, billing, payment, complaint, tariff slab, and outage records belong to a synthetic dataset for **365 Electric**; tariff slabs in `01-tariff-structure.md` are teaching approximations and do not reflect a real utility system.