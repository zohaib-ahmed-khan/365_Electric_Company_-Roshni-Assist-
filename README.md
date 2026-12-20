# ⚡ Roshni Assist — 365 Electric Company AI Customer Support Assistant

<p align="center">
  <strong>Enterprise-Grade Multi-Route SQL + Policy RAG + Outage Intelligence Assistant</strong><br />
  Deterministic Billing Reconciliation • Read-Only SQL Server Scoping • Grounded ChromaDB RAG • Safety & Escalation Overrides
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11-blue?logo=python&logoColor=white" alt="Python 3.11" />
  <img src="https://img.shields.io/badge/UI-Streamlit-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit" />
  <img src="https://img.shields.io/badge/Database-SQL%20Server%20(Read--Only)-CC2927?logo=microsoftsqlserver&logoColor=white" alt="SQL Server" />
  <img src="https://img.shields.io/badge/Vector%20Store-ChromaDB-orange" alt="ChromaDB" />
  <img src="https://img.shields.io/badge/Evaluation-35%2F35%20PASS-brightgreen" alt="35/35 Pass" />
  <img src="https://img.shields.io/badge/Reference%20Clock-2026--08--27%2014%3A00-informational" alt="Snapshot Clock" />
</p>

---

## 📌 Overview

**Roshni Assist** is a full-stack AI customer support assistant built for **365 Electric Company (Karachi)**. It answers customer billing, payment, tariff slab, policy, complaint, and outage inquiries by combining **read-only parameterized SQL Server lookups** with **grounded policy retrieval (RAG)** over the official 365 Electric knowledge base.

Rather than relying on free-form LLM guessing, Roshni Assist enforces strict **account scoping**, a **fixed reference snapshot clock (`2026-08-27 14:00:00`)**, **deterministic escalation rules**, and **zero-tolerance anti-hallucination guardrails**.

### Key Highlights
- **35/35 Evaluation Suite Pass Rate** across SQL lookups, Policy RAG, Outage disambiguation, Multi-Route synthesis, Multi-Turn follow-ups, Refusals, and Safety Emergencies.
- **Strict Customer Isolation:** All customer-specific queries bind exclusively to the active UI-selected account (`@account_number`). Cross-account requests are blocked prior to routing.
- **Read-Only Database Security:** Connects via `roshni_readonly` (`db_datareader` only) with application-level `SELECT`-only enforcement.
- **Grounded Citations & Guardrails:** Policy answers cite exact Markdown source files (`01-tariff-structure.md`–`08-safety.md`). Unsupported/out-of-scope queries return `insufficient_evidence`.
- **Priority Safety & Escalation Layer:** Immediate `CRITICAL` safety hazard overrides (`08-safety.md`) and rule-based department/priority escalations (`06-complaints-escalation.md`).

---

## 🧭 Chosen Architecture

```text
User (Streamlit UI — Dark-Mode 3D Glassmorphism)
        │
        ▼
[Pre-Route Guard & Session Scope Lock]
  • Requires active selected_account
  • Blocks cross-account & write/delete requests
  • Detects immediate electrical hazards -> CRITICAL Safety Override (08-safety.md)
        │
        ▼
[conversation_manager.py]
  • Multi-turn follow-up rewriting ("and July?", "and June?")
  • Ambiguous area clarification ("Clifton" -> "Clifton Block 2" / "Block 8")
  • Topic-shift detection & independent sentiment/escalation scoring
        │
        ▼
[roshni_agent.py — Multi-Route Dispatcher]
  ├── Route 1: sql_account_lookup  ──► db_helper.py ──► SQL Server (RoshniAssist, roshni_readonly)
  ├── Route 2: policy_rag          ──► ChromaDB (all-MiniLM-L6-v2, top_k=4, threshold=0.35)
  └── Route 3: outage_lookup       ──► Area/Feeder Snapshot Engine @ 2026-08-27 14:00:00
        │
        ▼
[Grounded Synthesis & Verification Layer]
  • Combines DB facts + policy rules (multi-route)
  • Enforces carry-forward arrears rule (never SUM(arrears))
  • Appends exact policy sources & telemetry evidence drawer

```

### Why This Architecture?

| Component | Choice | Justification |
| --- | --- | --- |
| **Database** | SQL Server (`roshni_readonly`) | Engine-level read-only security (`db_datareader`), strict FK integrity, exact `VARCHAR` account preservation with leading zeroes. |
| **Vector Store** | ChromaDB (Persistent) | Lightweight local persistence (`./chroma_policy_db`) with deterministic cosine similarity thresholding (`0.35`). |
| **Embeddings** | `all-MiniLM-L6-v2` | Fast local CPU inference with zero external embedding API latency or cost. |
| **LLM Inference** | Groq Cloud API | Low-latency grounded synthesis with automatic rate-limit resilience and fallback handling. |
| **Frontend** | Streamlit | Rapid interactive session state management, account lock guard, telemetry drawer, and rich visualization support. |

---

## 📁 Repository Structure

```text
roshni-assist/
├── app.py                        # Streamlit UI, account lock, telemetry drawer, and UI enhancements
├── roshni_agent.py               # Multi-route orchestrator, grounded synthesis & safety priority
├── conversation_manager.py       # Follow-up rewriting, clarification, sentiment & escalation rules
├── db_helper.py                  # Parameterized read-only SQL Server helpers (SELECT-only)
├── build_policy_index.py         # Script to build/refresh the ChromaDB policy vector index
├── run_eval_27_plus_5.py         # Automated 35-query evaluation harness
├── week1_12_queries.sql          # Verified 12 read-only SQL checkpoint queries
├── knowledge_base/               # 8 official 365 Electric policy Markdown files
│   ├── 01-tariff-structure.md
│   ├── 02-understanding-your-bill.md
│   ├── 03-billing-disputes.md
│   ├── 04-payments.md
│   ├── 05-outages.md
│   ├── 06-complaints-escalation.md
│   ├── 07-new-connection.md
│   └── 08-safety.md
├── data/                         # Unchanged original source CSVs (500 customers, 5,936 bills, etc.)
├── chroma_policy_db/             # Persistent ChromaDB vector store (`roshni_policies`)
├── evaluation_results.md         # Full 35/35 evaluation report (routes, evidence, status)
├── evaluation_results.json       # Machine-readable 35/35 evaluation output
├── FAILURE_ANALYSIS.md           # ~1-page root-cause analysis, fixes & remaining limitations
├── week1_report.md               # Checkpoint 1: DB counts, read-only login, 12 queries, DQ log
├── week2_report.md               # Checkpoint 2: RAG retrieval, 10 policy + out-of-scope checks
├── week3_report.md               # Checkpoint 3: Multi-route verification (7 cases)
├── week4_report.md               # Checkpoint 4: End-to-end verification matrix (7/7 PASS)
├── requirements.txt              # Python dependencies
├── .env.example                  # Environment variable template (no live secrets)
└── README.md

```

---

## ✨ Optional UI & Accessibility Enhancements

In addition to all core capstone requirements, the Streamlit interface (`app.py`) includes optional usability features layered cleanly on top of the grounded backend (without altering SQL scoping, snapshot rules, or evaluation logic):

1. **Voice Input:** Hands-free speech-to-text query submission for improved accessibility.
2. **Voice Reply Audio (TTS):** Text-to-speech playback of assistant responses.
3. **Urdu / Roman Urdu Support:** Localized response presentation while strictly preserving grounded database figures and policy rules.
4. **Bill Download:** Exportable customer bill summary directly from the active session.
5. **Unit & Monthly Payable Charts:** Interactive visual breakdown of monthly electricity consumption (kWh) and payable amounts (PKR).

---

## ⚙️ Fresh-Start Setup Guide

### 1. Prerequisites

* **Python 3.11+**
* **Microsoft SQL Server** (Express/Developer) with Mixed Mode Authentication enabled
* **ODBC Driver 17 or 18 for SQL Server**
* **Groq API Key** (free tier or paid)

### 2. Clone & Install Dependencies

```bash
git clone [https://github.com/](https://github.com/)<https://github.com/zohaib-ahmed-khan/365_Electric_Company_-Roshni-Assist-.git
cd roshni-assist

python -m venv venv
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt

```

### 3. Configure Environment Variables

Copy `.env.example` to `.env` and populate your credentials (never commit live keys):

```env
# SQL Server (Read-Only Account)
SQL_SERVER=localhost\SQLEXPRESS
SQL_DATABASE=RoshniAssist
SQL_USERNAME=roshni_readonly
SQL_PASSWORD=your_secure_readonly_password
SQL_DRIVER=ODBC Driver 17 for SQL Server

# LLM Inference
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
GROQ_FALLBACK_MODEL=openai/gpt-oss-20b

# RAG & Reference Clock
CHROMA_DB_PATH=./chroma_policy_db
CHROMA_COLLECTION=roshni_policies
EMBEDDING_MODEL=all-MiniLM-L6-v2
RAG_TOP_K=4
RAG_SIMILARITY_THRESHOLD=0.35
REFERENCE_SNAPSHOT_TIME=2026-08-27 14:00:00

```

### 4. SQL Server Database & Read-Only User Setup

1. Create the `RoshniAssist` database and load the **unchanged** CSVs from `data/` into the 6 tables (`dbo.customers`, `dbo.bills`, `dbo.payments`, `dbo.complaints`, `dbo.outages`, `dbo.tariff_slabs`) preserving `account_number` as `VARCHAR`.
2. Create the dedicated read-only SQL login (`roshni_readonly`):

```sql
CREATE LOGIN roshni_readonly WITH PASSWORD = 'your_secure_readonly_password';
USE RoshniAssist;
CREATE USER roshni_readonly FOR LOGIN roshni_readonly;
ALTER ROLE db_datareader ADD MEMBER roshni_readonly;

```

3. Verify write statements (`DELETE`/`UPDATE`/`INSERT`) are denied at the database engine level (`Msg 229`).

### 5. Build the Policy Vector Index (Fresh Start)

```bash
python build_policy_index.py

```

---

## ▶️ Fresh-Start Run Command

```bash
streamlit run app.py

```

Then open `http://localhost:8501` in your browser, select a customer account in the sidebar to unlock the chat, and verify the visible fixed snapshot clock (`2026-08-27 14:00:00`).

To re-run the full automated 35-query evaluation harness:

```bash
python run_eval_27_plus_5.py

```

---

## ✅ Verification & 📊 Evaluation Summary

| Milestone | Scope | Result |
| --- | --- | --- |
| **Week 1** | DB row counts (6/6 tables), `roshni_readonly`, 12 SQL queries, DQ log | **Verified** |
| **Week 2** | ChromaDB RAG (`top_k=4`, threshold `0.35`), 10 policy + out-of-scope checks | **Verified** |
| **Week 3** | Multi-route agent (`SQL`, `RAG`, `Outage`, ambiguity, insufficient evidence) | **7/7 Cases Verified** |
| **Week 4** | End-to-end UI, chat guard, follow-ups, escalation, safety override, reset | **7/7 PASS** |
| **Final Suite** | 27 base tests + 8 extra checks (`evaluation_results.md`) | **35/35 PASS** |

---

## ⚠️ Data-Quality Notes & Known Limitations

All source CSVs in `data/` remain **completely unchanged**. Known dataset constraints handled transparently by the assistant:

* **Fixed Reference Snapshot (`2026-08-27 14:00:00`):** All overdue bills, open complaints, and active/upcoming outages are evaluated strictly against this timestamp.
* **Post-Snapshot Complaint Resolutions:** 6 complaints marked `Resolved` have `resolved_date > 2026-08-27 14:00:00`; treated as unresolved at the snapshot without guessing prior state.
* **Carry-Forward Arrears:** `dbo.bills.arrears` is a carry-forward snapshot, never an additive debt (`SUM(arrears)` is strictly prohibited).
* **Protected Tariff Timing Conflict:** Policy (`01-tariff-structure.md`) requires 6 consecutive months `<= 200` units to regain protected pricing; synthetic billing rows occasionally revert earlier. The assistant reports recorded bill charges and flags the policy conflict.
* **FPA & Payment Timestamps:** Synthetic bills apply FPA to current-month units rather than prior-month consumption, and payment records lack bank clearing timestamps.

## ⚠️ Limitations & Dataset Constraints

All original source CSVs in `data/` remain **completely unchanged**, and the assistant surfaces data boundaries rather than guessing missing or conflicting values:

- **Fixed Reference Snapshot (`2026-08-27 14:00:00`):** Outage states, open complaints, and bill statuses are frozen to this reference timestamp rather than live real-time utility feeds.
- **Post-Snapshot Complaint Resolutions:** 6 complaints marked `'Resolved'` have `resolved_date > 2026-08-27 14:00:00`; they are treated as unresolved at the snapshot without guessing prior intermediate states.
- **Carry-Forward Arrears vs. Additive Debt:** `dbo.bills.arrears` reflects a carry-forward balance rather than independent monthly debt rows—summing `arrears` (`SUM(arrears)`) is strictly avoided.
- **Protected Tariff / 200-Unit Conflict:** Policy (`01-tariff-structure.md`) specifies 6 consecutive months of `<= 200` units to regain protected slab treatment, whereas certain synthetic billing rows revert earlier; actual recorded bill figures are shown alongside the policy note.
- **FPA & Payment Metadata Gaps:** Synthetic bills compute FPA against current-month units (policy describes prior-month consumption linkage), and payment records do not include bank clearing timestamps.
- **Local Single-Host Setup:** Designed for local/single-machine SQL Server and ChromaDB execution with external Groq API calls (subject to rate limits/fallbacks).

---

## 🔭 Future Scope & Roadmap

- **Live Utility & Feeder Telemetry Integration:** Connect read-only outage and billing views to live utility/SCADA feeds and dynamic system time instead of a static snapshot.
- **Automated Tariff-Conflict Audit View:** Add a dedicated SQL view or reconciliation check to flag synthetic billing rows that diverge from the 6-month protected-tariff rule.
- **Role-Based Auth & Multi-Tenant Session Store:** Replace sidebar account selection with authenticated customer/agent sessions and server-side conversation state.
- **Expanded Policy & Multilingual Evaluation:** Grow the evaluation suite beyond 35 queries to cover edge-case multi-turn chains, Urdu/Roman Urdu phrasing variations, and voice/TTS latency benchmarks.
- **Dockerized Deployment:** Package the Streamlit app, ChromaDB index, and dependency checks into a single container workflow for reproducible deployment.

---

## 👤 Author

**Zohaib Ahmed Khan**

Data Science & AI Engineering

*365 Electric Company Capstone — Roshni Assist*

```
