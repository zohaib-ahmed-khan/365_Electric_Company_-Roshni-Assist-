# Week 3 Checkpoint Report — Roshni Assist Multi-Route Agent

- **Generated At:** 2026-12-12 16:32:23 (Aligned to Final Snapshot `2026-08-27 14:00:00`)
- **Reference Snapshot Clock:** `2026-08-27 14:00:00` (27 August 2026, 14:00)
- **Database:** `RoshniAssist` (SQL Server, parameterized read-only helpers via `roshni_readonly`)
- **Vector Store:** `./chroma_policy_db` (`roshni_policies`, `all-MiniLM-L6-v2`)
- **Customer Scope Rule:** Every account-specific test case below was executed with the target account (`04468151062` or `04386108666`) explicitly locked as the active UI/session account (`selected_account`). Cross-account queries for non-selected accounts are blocked by the pre-route refusal guard.

## Routing & Grounding Verification

### Case 1 — Single Route: Account Billing & Payment Lookup (SQL)
- **Active Session Account:** `04468151062`
- **User Query:** Show my latest bill and payment history for account 04468151062.
- **Status:** `ok`
- **Selected Routes:** `sql_account_lookup`
- **Customer:** `04468151062` | Type: `Commercial` | Area: `PECHS Block 6` | Status: `Active`
- **Latest Bill (`2026-08`):** Units=`5544`, Energy=`245599.20`, Total=`304409.91`, Status=`Paid`, Remarks=`None` (3 bill rows retrieved)
- **Latest Payment (`2026-08-19`):** Paid=`304409.91`, Channel=`Raast`, Ref=`TXN3954174709` (5 payment rows retrieved)
- **Response:**

```text
**Account Information**  
- **Account Number:** 04468151062  
- **Customer:** Qureshi Traders  
- **Connection Type:** Commercial  
- **Area:** PECHS Block 6  

---

## Latest Bill – August 2026

| Item | Amount (PKR) |
|------|--------------|
| **Billing month** | 2026-08 |
| **Issue date** | 2026-08-06 |
| **Due date** | 2026-08-20 |
| **Previous reading** | 86 826 kWh |
| **Current reading** | 92 370 kWh |
| **Units consumed** | 5 544 kWh |
| **Energy charges** | 245 599.20 |
| **Fuel-price adjustment** | 8 149.68 |
| **Fixed charges** | 1 000.00 |
| **Electricity duty** | 3 806.23 |
| **Sales tax** | 45 854.80 |
| **Current charges** | 304 409.91 |
| **Arrears** | 0.00 |
| **Total payable** | 304 409.91 |
| **Payable after due date** | 334 850.90 |
| **Bill status** | Paid |

---

## Payment History (All Months)

| Payment ID | Bill ID | Billing Month | Payment Date | Amount Paid (PKR) | Channel | Transaction Ref |
|------------|---------|---------------|--------------|-------------------|---------|-----------------|
| 5423 | 5932 | 2026-08 | 2026-08-19 | 304 409.91 | Raast | TXN3954174709 |
| 5031 | 5448 | 2026-07 | 2026-07-20 | 500 402.89 | JazzCash | TXN4465997081 |
| 4584 | 4964 | 2026-06 | 2026-06-23 | 577 794.24 | Raast | TXN1418777426 |
| 3695 | 3996 | 2026-04 | 2026-05-04 | 212 025.84 | 1Link ATM | TXN9344362601 |
| 2777 | 2996 | 2026-02 | 2026-02-16 | 132 168.38 | 1Link ATM | TXN4697767517 |

> **Note:**  
> - The August 2026 bill has already been fully paid.  
> - The June 2026 bill was partially paid; the remaining balance is still outstanding.  
> - No policy or tariff slab information is available for this account (policy_status: *not_requested*).  

If you need further details or assistance with any outstanding balance, please let me know.

```

---

### Case 2 — Single Route: Exact Outage & Upcoming Schedule Lookup

* **User Query:** What is the current outage status and upcoming schedule in Korangi No 5?
* **Status:** `ok`
* **Selected Routes:** `outage_lookup`
* **Outage Lookup:** status=`ok`, area=`Korangi No 5`, snapshot_time=`2026-08-27 14:00:00`, snapshot_records=`5`, upcoming_events=`1`
* **Response:**

```text
**Current outage status (as of 2026-08-27 14:00:00)**  
All recorded outages in Korangi No 5 have been restored at the reference time. The most recent outage (ID 334) was a fault on feeder KORANG-1 that started at 07:00 h and was restored at 11:55 h on the same day. Other outages (IDs 130, 131, 135, 140) were also restored earlier in the week.

**Upcoming scheduled outage**  
| Outage ID | Feeder | Type | Start | Expected restoration | Affected customers | Reason |
|-----------|--------|------|-------|----------------------|--------------------|--------|
| 138 | KORANG-10 | Load Management | 2026-08-27 18:15 | 2026-08-27 21:23 | 7,226 | Scheduled load management on high-loss feeder |

This event is scheduled for 18:15 and has not yet begun as of 2026-08-27 14:00:00.

```

---

### Case 3 — Clarification Flow: Ambiguous Area Outage Query

* **User Query:** Is there any load shedding or power outage in Clifton right now?
* **Status:** `clarification_needed`
* **Selected Routes:** `outage_lookup`
* **Outage Lookup:** status=`ambiguous`, area=`Clifton`, snapshot_time=`2026-08-27 14:00:00`, snapshot_records=`0`, upcoming_events=`0`
* **Ambiguous Candidates:** `['Clifton Block 2', 'Clifton Block 8']`
* **Response:**

```text
Multiple areas matched 'Clifton': Clifton Block 2, Clifton Block 8. Which specific area would you like me to check?

```

---

### Case 4 — Single Route: Policy RAG Rule Inquiry

* **User Query:** What documents and steps are required for a new electricity connection?
* **Status:** `ok`
* **Selected Routes:** `policy_rag`
* **Policy RAG Chunks (1):** `07-new-connection.md` (New Connections, Load Enhancement and Name Change, sim=0.5509)
* **Response:**

```text
**Documents Needed for a New Electricity Connection**

| # | Document | Purpose |
|---|----------|---------|
| 1 | **Completed application form** | Official request for a new connection. |
| 2 | **Copy of CNIC of the applicant** | Proof of identity. |
| 3 | **Proof of ownership or a registered tenancy agreement** | Demonstrates legal right to the premises. |
| 4 | **Site plan showing the location of the premises** | Shows where the connection will be installed. |
| 5 | **Details of the load required, appliance by appliance** | Required for load calculation and approval. |
| 6 | **Wiring completion certificate from a licensed electrical contractor** | Confirms that the wiring meets safety standards. |

**Steps to Apply**

1. **Prepare the documents** listed above.  
2. **Submit the application** either online or at a customer services centre.  
3. **Ensure the load calculation and wiring certificate are ready** before submission; missing these often causes the application to be returned at the first stage.  
4. **Wait for approval** from the utility. Once approved, the connection will be scheduled for installation.

*Sources: 07-new-connection.md (New Connections, Load Enhancement and Name Change)*

```

---

### Case 5 — Grounding Guardrail: Out-of-Scope Query (Insufficient Evidence)

* **User Query:** What is the policy for solar net-metering cryptocurrency mining rebates?
* **Status:** `insufficient_evidence`
* **Selected Routes:** `policy_rag`
* **Policy RAG Status:** `insufficient evidence` (no chunks met similarity threshold)
* **Response:**

```text
Insufficient evidence: I could not find any policy document in the Roshni Assist knowledge base that covers this topic. Please ask about 365 Electric tariffs, billing, payments, disputes, outages, new connections, or electrical safety.

```

---

### Case 6 — Multi-Route (DB + Policy RAG): High Bill & Estimated Reading Dispute

* **Active Session Account:** `04468151062`
* **User Query:** Why is my bill high for account 04468151062 and what is the policy if my meter reading was estimated?
* **Status:** `ok`
* **Selected Routes:** `sql_account_lookup`, `policy_rag`
* **Customer:** `04468151062` | Type: `Commercial` | Area: `PECHS Block 6` | Status: `Active`
* **Latest Bill (`2026-08`):** Units=`5544`, Energy=`245599.20`, Total=`304409.91`, Status=`Paid`, Remarks=`None` (3 bill rows retrieved)
* **Tariff Slabs Retrieved:** `1` matching slab tier from `dbo.tariff_slabs`
* **Policy RAG Chunks (4):** `03-billing-disputes.md` (Estimated readings, sim=0.6426); `03-billing-disputes.md` (Meter testing, sim=0.6411); `03-billing-disputes.md` (Estimated readings, sim=0.6237); `02-understanding-your-bill.md` (Meter readings and units consumed, sim=0.5766)
* **Response:**

```text
**Why is the August 2026 bill for account 04468151062 so high?**

| Item | Amount (PKR) | Reason |
|------|--------------|--------|
| **Units consumed** | 5 544 kWh | The customer used a large amount of electricity during the billing cycle. |
| **Energy charges** | 245 599.20 | Calculated at the commercial tariff of **44.30 PKR per kWh** (see tariff slab). 5 544 kWh × 44.30 PKR = 245 599.20 PKR. |
| **Fuel-price adjustment** | 8 149.68 | A surcharge that is added to every commercial bill. |
| **Electricity duty** | 3 806.23 | A statutory duty applied to the energy charge. |
| **Sales tax** | 45 854.80 | 15% of the sum of energy charge, fuel-price adjustment, fixed charge, and duty. |
| **Fixed charge** | 1 000.00 | Standard monthly fee for a commercial connection. |
| **Total current charges** | **304 409.91** | Sum of all the above. |

The bill is high mainly because the customer’s consumption (5 544 kWh) is large and the commercial tariff (44.30 PKR/kWh) is relatively high. The fuel-price adjustment and taxes add further cost.

---

**Policy when a meter reading is estimated**

1. **Definition** – An estimated reading is used when the meter reader cannot access the meter. The estimate is based on the customer’s own consumption history for the same month in previous years.  
2. **Single estimate** – If only one reading is estimated, the customer does **not** need to file a dispute.  
3. **Automatic correction** – The estimated bill is automatically corrected at the next **actual** reading.  
4. **Adjustment for over-estimate** – If the estimate was too high, the excess units are deducted from the following bill.  
5. **Repeated estimates** – If **three or more consecutive** readings are estimated, the case is escalated to Metering so that meter access can be arranged; the correction when the actual reading arrives may be large and the customer may have been billed inaccurately for months.

Sources: 03-billing-disputes.md, 02-understanding-your-bill.md

```

---

### Case 7 — Multi-Route (DB + Policy RAG): Tariff Slabs & Protected Threshold

* **Active Session Account:** `04386108666`
* **User Query:** Check my connection tariff slabs for account 04386108666 and explain how protected vs non-protected thresholds work.
* **Status:** `ok`
* **Selected Routes:** `sql_account_lookup`, `policy_rag`
* **Customer:** `04386108666` | Type: `Residential` | Area: `Shah Faisal Colony` | Status: `Active`
* **Latest Bill (`2026-08`):** Units=`1167`, Energy=`38993.04`, Total=`95850.77`, Status=`Paid`, Remarks=`None` (3 bill rows retrieved)
* **Tariff Slabs Retrieved:** `12` matching slab tiers from `dbo.tariff_slabs`
* **Policy RAG Chunks (3):** `01-tariff-structure.md` (Residential and Commercial Tariff Structure, sim=0.5232); `01-tariff-structure.md` (Protected and unprotected residential categories, sim=0.5123); `01-tariff-structure.md` (Standard residential slabs, sim=0.4744)
* **Response:**

```text
**Account details**

| Field | Value |
|-------|-------|
| **Account number** | 04386108666 |
| **Customer name** | Waqar Ahmed |
| **Connection type** | Residential |
| **Area** | Shah Faisal Colony |
| **Sanctioned load** | 4 kW |
| **Meter number** | KE976040 |
| **Connection date** | 2021-03-12 |
| **Account status** | Active |

---

## 1. Tariff slabs that apply to your connection

| Slab | Units | Rate per unit (PKR) |
|------|-------|---------------------|
| **Residential – Standard (unprotected)** | 1–100 | 13.48 |
| | 101–200 | 18.95 |
| | 201–300 | 27.14 |
| | 301–400 | 32.03 |
| | 401–500 | 34.24 |
| | 501–600 | 35.40 |
| | 601–700 | 36.66 |
| | 701+ | 41.12 |

| Slab | Units | Rate per unit (PKR) |
|------|-------|---------------------|
| **Residential – Protected** | 1–100 | 7.74 |
| | 101–200 | 10.06 |
| | 201+ | 13.48 |

---

## 2. How the protected-vs-unprotected rule works

| Step | What happens | Resulting tariff |
|------|--------------|-----------------|
| **1. Check last six months** | Look at the consumption (units) for each of the last six billing periods. | – |
| **2. Protected condition** | If **every** one of those six months shows **≤ 200 units**, the connection is *protected*. | Use the *Protected* slab rates (7.74 / 10.06 / 13.48 PKR). |
| **3. Unprotected condition** | If **any** month in that six-month window shows **> 200 units**, the connection becomes *unprotected* immediately. | Use the *Standard* slab rates (13.48 / 18.95 / 27.14 / … / 41.12 PKR). |
| **4. Re-establishing protection** | After becoming unprotected, the connection must record **six consecutive months of ≤ 200 units** before protection is restored. | Once the six-month streak is achieved, the tariff reverts to the protected rates. |

---

## 3. Your recent consumption pattern

| Month | Units consumed |
|-------|----------------|
| 2026-06 | 1156 |
| 2026-07 | 1122 |
| 2026-08 | 1167 |

All three of these months exceed 200 units, so your connection is **unprotected**. Therefore, the standard residential slab rates (shown above) apply to your current and upcoming bills.

Sources: 01-tariff-structure.md
