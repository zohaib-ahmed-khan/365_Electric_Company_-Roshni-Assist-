# Roshni Assist — Week 1 Deliverable & Checkpoint 1 Report

## 1. Database Creation, Table Row Counts & Key Relationships
- **Database:** `RoshniAssist` (SQL Server, Mixed Mode Authentication)
- **Tables Loaded & Reconciled (6/6 — Source CSVs Unchanged):**
  - `dbo.customers`: **500** rows (`account_number` preserved as `VARCHAR` with leading zeroes)
  - `dbo.bills`: **5,936** rows (FK: `customer_id -> dbo.customers.customer_id`)
  - `dbo.payments`: **5,426** rows (FK: `customer_id -> dbo.customers.customer_id`, `bill_id -> dbo.bills.bill_id`)
  - `dbo.complaints`: **514** rows (FK: `customer_id -> dbo.customers.customer_id`)
  - `dbo.outages`: **336** rows (area/feeder outage records)
  - `dbo.tariff_slabs`: **12** rows (slab lookup by `connection_type`, `units_from`, `units_to`)

## 2. Read-Only Login & Application-Controlled Customer Scoping
- **SQL Login:** `roshni_readonly` mapped to `db_datareader` only (`ApplicationIntent=ReadOnly` + SQL statement guard).
- **Security Verification:** `SELECT` queries succeed; write/destructive statements (`DELETE`/`UPDATE`/`INSERT`) fail at both the application guard and database engine levels (`Msg 229: The DELETE permission was denied`).
- **Application Scoping:** Every customer-specific query requires an explicit `@account_number` bind parameter (`WHERE c.account_number = ?`) bound strictly to the active UI-selected account, preventing cross-account data access.

## 3. Fixed Reference Clock
- **Fixed Reference Clock:** `2026-08-27 14:00:00` (27 August 2026, 14:00)
- **Justification:** Standardized across all SQL, complaint, and outage evaluations to ensure deterministic overdue, active-outage, and open-complaint checks regardless of execution time. (Initial exploratory dataset boundary check noted `MAX(due_date) = 2026-08-28`; all final evaluations use `2026-08-27 14:00:00`.)

## 4. Twelve (12) Verified SQL Queries (`week1_12_queries.sql`)
All 12 read-only parameterized queries use **explicit month boundaries** (`>= '2026-08-01' AND < '2026-09-01'`), **chronological (`ASC`) ordering** for history, and **do not sum the `arrears` column**:
- **Q01:** Customer profile & account scoping (`dbo.customers`)
- **Q02:** Explicit August 2026 bill lookup using explicit `issue_date` month boundaries
- **Q03:** Chronological bill & meter reading history (`ASC`)
- **Q04:** Units consumed & tariff slab breakdown (`dbo.tariff_slabs`)
- **Q05:** Due dates & status evaluated against Fixed Reference Clock (`2026-08-27 14:00:00`)
- **Q06:** Latest recorded arrears (carry-forward value from latest bill only — never `SUM(arrears)`)
- **Q07:** Balance calculated after recorded payments (reported separately from latest recorded arrears)
- **Q08:** Chronological payment history (`ASC`)
- **Q09:** Explicit August 2026 payments using explicit `payment_date` boundaries
- **Q10:** Chronological bill-vs-payment reconciliation
- **Q11:** Chronological complaints history (`ASC`)
- **Q12:** Combined chronological customer event timeline (`BILL_ISSUED`, `PAYMENT_RECORDED`, `COMPLAINT_LOGGED` up to `2026-08-27 14:00:00`)

## 5. Inspection of All 8 Policy Documents & Data-Quality Log
### Policy Documents Verified (`knowledge_base/`, 8/8)
1. `01-tariff-structure.md` — Protected vs. unprotected residential & commercial tariff slabs
2. `02-understanding-your-bill.md` — Meter readings, units consumed, energy charges, FPA, taxes
3. `03-billing-disputes.md` — Pre-dispute checks, meter testing, dispute filing rules
4. `04-payments.md` — Payment channels, due dates, late surcharge, disconnection rules
5. `05-outages.md` — Planned vs. unplanned outages, load management, restoration rules
6. `06-complaints-escalation.md` — Departments, priority levels, escalation SLAs
7. `07-new-connection.md` — New connection, load enhancement, name change process
8. `08-safety.md` — Immediate electrical hazards, monsoon & standing water protocols

### Data-Quality Log (Known Conflicts, Snapshot Rules & Missing Fields)
| Finding | Count / Evidence | Interpretation & Handling Rule |
|---|---|---|
| Complaints with `resolved_date > 2026-08-27 14:00:00` | **6** complaints | Marked `'Resolved'` in raw CSV with post-snapshot resolution dates; treated as **unresolved** at the snapshot without guessing prior status (`Pending` vs. `In Progress`). |
| Missing `resolved_date` in `dbo.complaints` | **198 / 514** rows (`NULL`) | Represents open/in-progress complaints not yet closed as of `2026-08-27 14:00:00`. |
| Protected tariff / 200-unit timing conflict | Synthetic billing rows | Policy (`01-tariff-structure.md`) requires 6 consecutive months `<= 200` units to regain protected pricing, whereas some synthetic rows revert earlier; assistant reports actual recorded bill charges while flagging the policy conflict. |
| `bill_status <> 'Paid'` despite payment records | **1,154** bills | Partial payments or un-synced status flags exist; always reconcile `total_payable` against `SUM(payments.amount_paid)` rather than trusting `bill_status` alone. |
| `bill_status = 'Paid'` without payment rows | **0** bills | Every `'Paid'` bill has at least one linked payment row. |
| Historical `'Unpaid'` bills alongside later `'Paid'` bills | e.g., `2025-09` `'Unpaid'` while `2026-08` `'Paid'` | Arrears in `dbo.bills` are a **carry-forward snapshot**, not independent additive debts; never execute `SUM(bills.arrears)`. |
| FPA & payment posting limitations | Dataset-level limitation | FPA is billed on current-month units in synthetic bills (policy notes prior-month application), and payment rows lack bank clearing timestamps; explain source limits rather than guessing. |
| Missing `remarks` in `dbo.bills` | **5,914 / 5,936** rows (`NULL`) | `remarks` is an optional exception note (populated on only 22 special bills); treat `NULL` as normal billing. |
| Negative/zero units or reading math mismatch | **0** rows | `current_reading - previous_reading = units_consumed` holds across all 5,936 bills. |

## 6. Checkpoint 1 SQL Results — Two Sample Accounts (No LLM)

### Account A: `04877828742` — Ahmed Baig (Residential, Clifton Block 2)
- **Profile (Q01):** `customer_id = 4`, Meter `KE519315`, Sanctioned Load `3 kW`, Status `Active`.
- **August 2026 Bill (Q02):** `bill_id = 5456`, Units `964`, `current_charges = PKR 38,350.00`, `arrears = PKR 0.00`, `total_payable = PKR 38,350.00`, Due `2026-08-18`, Status `Paid`.
- **Arrears vs. Balance After Payments (Q06 & Q07):**
  - Latest recorded arrears (`2026-08`): **PKR 0.00**
  - Paid on latest bill (`2026-08-18` via 1Link ATM): **PKR 38,350.00**
  - Balance after latest bill payments: **PKR 0.00** (All-time recorded payments across 11 transactions: `PKR 298,769.15`; earlier `2025-09` bill `4` of `PKR 32,111.86` shows `Unpaid` as of `2026-08-27 14:00:00`).

### Account B: `04383275212` — Mehwish Memon (Residential-Protected, DHA Phase 6)
- **Profile (Q01):** `customer_id = 500`, Meter `KE641026`, Sanctioned Load `1 kW`, Status `Active`.
- **August 2026 Bill (Q02):** `bill_id = 5936`, Units `138` (Protected slab `101–200` @ `PKR 10.06/unit`), `current_charges = PKR 1,659.18`, `arrears = PKR 2,434.41`, `total_payable = PKR 4,093.59`, Due `2026-08-18`, Status `Paid`.
- **Arrears vs. Balance After Payments (Q06 & Q07):**
  - Latest recorded arrears (`2026-08`): **PKR 2,434.41** (carried forward into `total_payable = PKR 4,093.59` — **not** summed across prior months)
  - Paid on latest bill (`2026-08-13` via Raast): **PKR 4,093.59**
  - Balance after latest bill payments: **PKR 0.00** (All-time recorded payments across 9 transactions: `PKR 13,162.24`; chronological timeline Q12 shows 21 events through `2026-08-13` and 0 complaints).