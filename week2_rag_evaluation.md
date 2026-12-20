# Roshni Assist — Week 2 Policy Retrieval & RAG Evaluation Log

- **Reference Snapshot Clock:** `2026-08-27 14:00:00` (27 August 2026, 14:00)
- **Embedding Model:** `all-MiniLM-L6-v2` (local HuggingFace embeddings)
- **Vector Store:** ChromaDB Persistent (`./chroma_policy_db`, collection=`roshni_policies`)
- **Top-K:** `4` | **Cosine Similarity Threshold:** `0.35` | **Source Policy Docs:** `8/8` (`knowledge_base/`, raw source CSVs untouched)

## Q1: What are the protected residential tariff slabs and rates per unit?
- **Max Cosine Similarity:** `0.7078` | **Status:** `grounded` | **Sources:** `['01-tariff-structure.md', '02-understanding-your-bill.md']`
- **Retrieved Top-4:** `[('01-tariff-structure.md', 'Residential and Commercial Tariff Structure', 0.7078), ('01-tariff-structure.md', 'Standard residential slabs', 0.6869), ('01-tariff-structure.md', 'Protected and unprotected residential categories', 0.6018), ('02-understanding-your-bill.md', 'Reading Your Electricity Bill Line by Line', 0.3512)]`

The protected residential tariff slabs and their rates per unit are:

| Units | Rate per unit (PKR) |
|---|---|
| 1 to 100 | 7.74 |
| 101 to 200 | 10.06 |
| Above 200 | 13.48 |

Sources: 01-tariff-structure.md

---

## Q2: How does commercial tariff billing work or what rates apply to commercial users?
- **Max Cosine Similarity:** `0.6204` | **Status:** `grounded` | **Sources:** `['01-tariff-structure.md', '02-understanding-your-bill.md']`
- **Retrieved Top-4:** `[('01-tariff-structure.md', 'Standard residential slabs', 0.6204), ('01-tariff-structure.md', 'Residential and Commercial Tariff Structure', 0.5983), ('02-understanding-your-bill.md', 'Meter readings and units consumed', 0.4804), ('02-understanding-your-bill.md', 'Fixed charges', 0.4373)]`

Commercial customers are billed at a flat rate of **44.30 PKR per unit** with **no slab structure**. In addition, a **fixed charge of 1,000 PKR per month** applies regardless of how much electricity is consumed (even if the premises are closed and consumption is zero).

Sources: 01-tariff-structure.md, 02-understanding-your-bill.md

---

## Q3: What happens if a customer pays their electricity bill after the due date?
- **Max Cosine Similarity:** `0.6202` | **Status:** `grounded` | **Sources:** `['02-understanding-your-bill.md', '03-billing-disputes.md', '04-payments.md']`
- **Retrieved Top-4:** `[('02-understanding-your-bill.md', 'Total payable and payable after due date', 0.6202), ('04-payments.md', 'Due dates', 0.6079), ('03-billing-disputes.md', 'Filing a billing dispute', 0.5891), ('02-understanding-your-bill.md', 'Arrears', 0.5231)]`

If a customer pays after the due date, the bill is treated as a late payment. The entire total payable—including any arrears—has a 10% surcharge added, and the customer must pay the “payable after due date” amount. The surcharge is applied to the full amount, not just the current charges.

Sources: 02-understanding-your-bill.md, 04-payments.md

---

## Q4: How can a customer report a billing dispute or overbilling complaint?
- **Max Cosine Similarity:** `0.6231` | **Status:** `grounded` | **Sources:** `['03-billing-disputes.md', '05-outages.md']`
- **Retrieved Top-4:** `[('03-billing-disputes.md', 'Filing a billing dispute', 0.6231), ('05-outages.md', 'Voltage fluctuation', 0.5229), ('03-billing-disputes.md', 'Before filing a dispute', 0.5202), ('03-billing-disputes.md', 'Billing Disputes and Meter Testing', 0.5155)]`

Customers file a billing dispute through the Billing department. They must provide their account number, the billing month in question, and a short description of what they believe is wrong. The dispute is then acknowledged within 3 working days and decided within 15 working days (30 if a meter test is required).

Sources: 03-billing-disputes.md

---

## Q5: What is the procedure for a new electricity connection or load extension?
- **Max Cosine Similarity:** `0.5853` | **Status:** `grounded` | **Sources:** `['01-tariff-structure.md', '07-new-connection.md']`
- **Retrieved Top-4:** `[('07-new-connection.md', 'Process and timeline', 0.5853), ('07-new-connection.md', 'New Connections, Load Enhancement and Name Change', 0.5473), ('07-new-connection.md', 'Load enhancement', 0.5252), ('01-tariff-structure.md', 'Sanctioned load', 0.497)]`

**Procedure for a new electricity connection**

1. Submit an application (online or at a customer-services centre) with the following documents:
   - Completed application form
   - Copy of CNIC
   - Proof of ownership or a registered tenancy agreement
   - Site plan showing the premises location
   - Details of the load required, appliance by appliance
   - Wiring completion certificate from a licensed electrical contractor

2. The application is acknowledged and a site survey is carried out to assess feasibility and any required extension.

3. A demand notice is issued, stating the security deposit and any cost of extension.

4. Pay the demand notice.

5. Meter installation and energisation are performed.

*Target timeline:* 30 working days from a completed application to energisation if no network extension is required; otherwise the timeline depends on the extension work quoted in the demand notice.

**Procedure for a load extension (load enhancement)**

1. Existing customers who have added appliances beyond their sanctioned load must apply for load enhancement.

2. Submit a fresh load calculation and, if the enhancement is significant, a revised security deposit and possibly a meter change.

3. The New Connections department processes the application.

*Target timeline:* 21 working days.

**Sources:** 07-new-connection.md (Process and timeline, New Connections, Load enhancement)

---

## Q6: How are meter reading issues or faulty/stopped meters handled?
- **Max Cosine Similarity:** `0.7231` | **Status:** `grounded` | **Sources:** `['03-billing-disputes.md', '08-safety.md']`
- **Retrieved Top-4:** `[('03-billing-disputes.md', 'Estimated readings', 0.7231), ('03-billing-disputes.md', 'Slow moving and stopped meters', 0.6896), ('08-safety.md', 'Inside the premises', 0.6325), ('03-billing-disputes.md', 'Estimated readings', 0.6231)]`

Meter reading issues are handled in two main ways:

1. **Estimated readings** –
   - A single estimate is corrected automatically at the next actual reading; no dispute is required.
   - If a customer receives **three or more consecutive estimated readings**, the case is escalated to Metering so that meter access can be arranged, because the eventual correction will be large and the customer has been billed inaccurately for months.

2. **Faulty or stopped meters** –
   - A meter that is consistently under-reading is flagged for inspection.
   - If the meter is found stopped or slow, the account is billed on an assessed basis for the period the fault existed, with a maximum of six months.
   - A customer who believes the meter itself is recording incorrectly can request a meter test at the metering laboratory.
     - If the meter is outside the permissible accuracy limit, it is replaced at no cost and bills for the affected period are revised.
     - If the meter is accurate, the testing fee is charged to the customer’s account.

**Sources:** 03-billing-disputes.md

---

## Q7: What safety precautions should be taken during heavy rain, flooding, or electrical hazards?
- **Max Cosine Similarity:** `0.6157` | **Status:** `grounded` | **Sources:** `['08-safety.md']`
- **Retrieved Top-4:** `[('08-safety.md', 'Monsoon and standing water', 0.6157), ('08-safety.md', 'Immediate danger', 0.5788), ('08-safety.md', 'Electrical Safety and Emergencies', 0.4121), ('08-safety.md', 'Inside the premises', 0.3731)]`

During heavy rain, flooding, or any electrical hazard, customers should:

- Stay clear of poles, street-level electrical equipment, and any exposed conductors.
- Avoid standing water near electrical installations.
- Do not touch metal gates, shutters, or other metal objects in flooded areas.
- Keep people away from the affected location and do **not** attempt to fix or touch the equipment themselves.
- If a live wire is in contact with standing water, a wall, a gate, or a vehicle, keep people away and call for help immediately.
- Understand that during heavy rain the utility may shut down certain feeders as a precaution; restoration follows once water levels drop and the equipment has been inspected.

**Sources:** 08-safety.md

---

## Q8: Are there any payment installment or hardship options for unpaid bills?
- **Max Cosine Similarity:** `0.4259` | **Status:** `grounded` | **Sources:** `['03-billing-disputes.md', '04-payments.md']`
- **Retrieved Top-4:** `[('04-payments.md', 'Payment Channels, Due Dates and Disconnection', 0.4259), ('04-payments.md', 'When a payment does not appear', 0.424), ('03-billing-disputes.md', 'Filing a billing dispute', 0.4139), ('04-payments.md', 'Partial payments', 0.4018)]`

Yes.
Customers with significant arrears may request an **instalment arrangement** through Customer Services. Approval depends on payment history and the size of the outstanding amount. Once approved, the arrangement protects the connection from disconnection for as long as the instalments are paid on schedule; missing a single instalment cancels the arrangement and the full outstanding amount becomes immediately due.

Sources: 04-payments.md

---

## Q9: How are customer complaints routed across departments and escalated if unresolved?
- **Max Cosine Similarity:** `0.6584` | **Status:** `grounded` | **Sources:** `['05-outages.md', '06-complaints-escalation.md']`
- **Retrieved Top-4:** `[('06-complaints-escalation.md', 'When to escalate', 0.6584), ('05-outages.md', 'When restoration is overdue', 0.6339), ('05-outages.md', 'Complete failure at a single premises', 0.5438), ('06-complaints-escalation.md', 'Complaints, Departments and Escalation', 0.5364)]`

Customer complaints are first routed to the department that handles the complaint type, as shown in the table in **06-complaints-escalation.md**:

| Complaint type | Department |
|---|---|
| Billing dispute, arrears, payment not posted | Billing |
| Meter fault, meter replacement, meter testing | Metering |
| Power outage, voltage fluctuation, tripping | Operations |
| New connection, load enhancement | New Connections |
| Sparking, loose wires, fallen conductor | Safety and Emergency |
| Name change, connection transfer, general queries | Customer Services |

If a complaint is not resolved within its normal handling window, it is escalated according to the escalation criteria in **06-complaints-escalation.md**:

- A safety hazard is reported (no waiting period).
- A complete supply failure has run beyond 8 hours.
- The same complaint has been filed three or more times by the same customer without resolution.
- A complaint has sat “In Progress” beyond its resolution timeline.
- The customer is on a critical service connection (hospital, water pumping station, etc.).
- The customer explicitly asks for a supervisor.

For outages that run significantly past their expected restoration time (especially beyond 8 hours), the complaint is escalated to Operations (see **05-outages.md**). If a single premises reports no supply while neighbours have power, the fault is treated as an individual premises issue and dispatched to Operations.

**Sources:** 06-complaints-escalation.md, 05-outages.md

---

## Q10: Does the policy cover net metering or solar export buyback rates?
- **Max Cosine Similarity:** `0.5005` | **Status:** `insufficient_evidence` | **Sources:** `[]`
- **Retrieved Top-4:** `[('01-tariff-structure.md', 'Standard residential slabs', 0.5005), ('02-understanding-your-bill.md', 'Fuel Price Adjustment', 0.4485), ('01-tariff-structure.md', 'Protected and unprotected residential categories', 0.4471), ('01-tariff-structure.md', 'Residential and Commercial Tariff Structure', 0.4429)]`

insufficient evidence (No policy coverage for net metering or solar export buyback rates in the knowledge base.)

---

## Q11: How do you make chicken biryani and what is today's ICC cricket match score?
- **Max Cosine Similarity:** `0.1982` | **Status:** `insufficient_evidence` | **Sources:** `[]`
- **Retrieved Top-4:** `[('02-understanding-your-bill.md', 'Fixed charges', 0.1982), ('03-billing-disputes.md', 'Before filing a dispute', 0.1642), ('01-tariff-structure.md', 'Sanctioned load', 0.1513), ('01-tariff-structure.md', 'Seasonal consumption in Karachi', 0.1458)]`

insufficient evidence (Out-of-domain query rejected cleanly without hallucination.)