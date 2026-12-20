-- ============================================================================
-- Roshni Assist — Week 1: Twelve (12) Verified Read-Only SQL Queries
-- Fixed Reference Clock: 2026-08-28
-- Rule: Explicit month boundaries, chronological (ASC) history, and NO SUM(arrears).
-- ============================================================================

-- Q1: Customer profile & account scoping check (parameterized by @account_number)
SELECT
    c.customer_id,
    c.account_number,
    c.customer_name,
    c.area,
    c.connection_type,
    c.sanctioned_load_kw,
    c.meter_number,
    c.connection_date,
    c.account_status
FROM dbo.customers c
WHERE c.account_number = @account_number;

-- Q2: Explicit August 2026 bill lookup using explicit month boundary
SELECT
    b.bill_id,
    c.account_number,
    b.billing_month,
    b.previous_reading,
    b.current_reading,
    b.units_consumed,
    b.reading_date,
    b.issue_date,
    b.due_date,
    b.current_charges,
    b.arrears,
    b.total_payable,
    b.payable_after_due_date,
    b.bill_status
FROM dbo.bills b
INNER JOIN dbo.customers c ON b.customer_id = c.customer_id
WHERE c.account_number = @account_number
  AND b.issue_date >= '2026-08-01'
  AND b.issue_date <  '2026-09-01'
ORDER BY b.issue_date ASC, b.bill_id ASC;

-- Q3: Full chronological bill & units history for an account
SELECT
    b.bill_id,
    c.account_number,
    b.billing_month,
    b.previous_reading,
    b.current_reading,
    b.units_consumed,
    b.issue_date,
    b.due_date,
    b.current_charges,
    b.arrears,
    b.total_payable,
    b.bill_status
FROM dbo.bills b
INNER JOIN dbo.customers c ON b.customer_id = c.customer_id
WHERE c.account_number = @account_number
ORDER BY b.billing_month ASC, b.issue_date ASC, b.bill_id ASC;

-- Q4: Units consumed & slab-level tariff reference check (no SUM(arrears))
SELECT
    b.billing_month,
    b.units_consumed,
    b.energy_charges,
    b.fuel_price_adjustment,
    b.fixed_charges,
    b.electricity_duty,
    b.tv_license_fee,
    b.sales_tax,
    b.current_charges,
    ts.tariff_id,
    ts.connection_type,
    ts.units_from,
    ts.units_to,
    ts.rate_per_unit
FROM dbo.bills b
INNER JOIN dbo.customers c ON b.customer_id = c.customer_id
LEFT JOIN dbo.tariff_slabs ts
    ON ts.connection_type = c.connection_type
   AND b.units_consumed >= ts.units_from
   AND (ts.units_to IS NULL OR b.units_consumed <= ts.units_to)
WHERE c.account_number = @account_number
ORDER BY b.billing_month ASC, b.bill_id ASC;

-- Q5: Due dates & status relative to Fixed Reference Clock ('2026-08-28')
SELECT
    b.bill_id,
    c.account_number,
    b.billing_month,
    b.issue_date,
    b.due_date,
    b.total_payable,
    b.payable_after_due_date,
    b.bill_status,
    CASE
        WHEN b.bill_status = 'Paid' THEN 'Settled/Paid'
        WHEN b.due_date < CAST('2026-08-28' AS DATE) THEN 'Overdue as of 2026-08-28'
        ELSE 'Not Yet Due as of 2026-08-28'
    END AS reference_clock_status
FROM dbo.bills b
INNER JOIN dbo.customers c ON b.customer_id = c.customer_id
WHERE c.account_number = @account_number
ORDER BY b.due_date ASC, b.bill_id ASC;

-- Q6: Latest recorded arrears (carry-forward value on most recent bill, NOT summed)
WITH RankedBills AS (
    SELECT
        b.bill_id,
        c.account_number,
        b.billing_month,
        b.issue_date,
        b.arrears AS latest_recorded_arrears,
        b.current_charges,
        b.total_payable,
        b.bill_status,
        ROW_NUMBER() OVER (
            PARTITION BY c.customer_id
            ORDER BY b.billing_month DESC, b.issue_date DESC, b.bill_id DESC
        ) AS rn
    FROM dbo.bills b
    INNER JOIN dbo.customers c ON b.customer_id = c.customer_id
    WHERE c.account_number = @account_number
)
SELECT
    bill_id,
    account_number,
    billing_month,
    issue_date,
    latest_recorded_arrears,
    current_charges,
    total_payable,
    bill_status
FROM RankedBills
WHERE rn = 1;

-- Q7: Balance calculated after recorded payments (separate from latest recorded arrears)
WITH LatestBill AS (
    SELECT TOP 1
        b.bill_id,
        c.customer_id,
        c.account_number,
        b.billing_month,
        b.arrears AS latest_recorded_arrears,
        b.total_payable AS latest_total_payable,
        b.bill_status
    FROM dbo.bills b
    INNER JOIN dbo.customers c ON b.customer_id = c.customer_id
    WHERE c.account_number = @account_number
    ORDER BY b.billing_month DESC, b.issue_date DESC, b.bill_id DESC
),
BillPayments AS (
    SELECT
        p.bill_id,
        SUM(p.amount_paid) AS paid_on_latest_bill
    FROM dbo.payments p
    INNER JOIN LatestBill lb ON p.bill_id = lb.bill_id
    GROUP BY p.bill_id
),
CustomerTotalPayments AS (
    SELECT
        p.customer_id,
        SUM(p.amount_paid) AS total_recorded_payments_all_time
    FROM dbo.payments p
    INNER JOIN LatestBill lb ON p.customer_id = lb.customer_id
    GROUP BY p.customer_id
)
SELECT
    lb.account_number,
    lb.billing_month AS latest_billing_month,
    lb.bill_status AS latest_bill_status,
    lb.latest_recorded_arrears,
    lb.latest_total_payable,
    COALESCE(bp.paid_on_latest_bill, CAST(0.00 AS DECIMAL(18,2))) AS paid_on_latest_bill,
    (lb.latest_total_payable - COALESCE(bp.paid_on_latest_bill, CAST(0.00 AS DECIMAL(18,2)))) AS balance_after_latest_bill_payments,
    COALESCE(ctp.total_recorded_payments_all_time, CAST(0.00 AS DECIMAL(18,2))) AS total_recorded_payments_all_time
FROM LatestBill lb
LEFT JOIN BillPayments bp ON lb.bill_id = bp.bill_id
LEFT JOIN CustomerTotalPayments ctp ON lb.customer_id = ctp.customer_id;

-- Q8: Chronological payment history for an account
SELECT
    p.payment_id,
    p.bill_id,
    c.account_number,
    p.payment_date,
    p.amount_paid,
    p.payment_channel,
    p.transaction_ref
FROM dbo.payments p
INNER JOIN dbo.customers c ON p.customer_id = c.customer_id
WHERE c.account_number = @account_number
ORDER BY p.payment_date ASC, p.payment_id ASC;

-- Q9: Explicit August 2026 payments using explicit date boundaries
SELECT
    p.payment_id,
    p.bill_id,
    c.account_number,
    p.payment_date,
    p.amount_paid,
    p.payment_channel,
    p.transaction_ref
FROM dbo.payments p
INNER JOIN dbo.customers c ON p.customer_id = c.customer_id
WHERE c.account_number = @account_number
  AND p.payment_date >= '2026-08-01'
  AND p.payment_date <  '2026-09-01'
ORDER BY p.payment_date ASC, p.payment_id ASC;

-- Q10: Bill-vs-payment reconciliation history (chronological, spotting status vs payment mismatches)
SELECT
    b.bill_id,
    c.account_number,
    b.billing_month,
    b.bill_status,
    b.arrears,
    b.total_payable,
    COALESCE(SUM(p.amount_paid), CAST(0.00 AS DECIMAL(18,2))) AS total_paid_for_bill,
    (b.total_payable - COALESCE(SUM(p.amount_paid), CAST(0.00 AS DECIMAL(18,2)))) AS remaining_on_bill
FROM dbo.bills b
INNER JOIN dbo.customers c ON b.customer_id = c.customer_id
LEFT JOIN dbo.payments p ON p.bill_id = b.bill_id
WHERE c.account_number = @account_number
GROUP BY
    b.bill_id,
    c.account_number,
    b.billing_month,
    b.bill_status,
    b.arrears,
    b.total_payable
ORDER BY b.billing_month ASC, b.bill_id ASC;

-- Q11: Chronological complaints history for an account
SELECT
    comp.complaint_id,
    c.account_number,
    comp.complaint_type,
    comp.complaint_status,
    comp.priority,
    comp.filed_date,
    comp.resolved_date,
    comp.assigned_department,
    comp.description
FROM dbo.complaints comp
INNER JOIN dbo.customers c ON comp.customer_id = c.customer_id
WHERE c.account_number = @account_number
ORDER BY comp.filed_date ASC, comp.complaint_id ASC;

-- Q12: Combined chronological customer event timeline (bills, payments, complaints up to 2026-08-28)
SELECT
    c.account_number,
    ev.event_date,
    ev.event_type,
    ev.reference_id,
    ev.amount_or_status
FROM dbo.customers c
CROSS APPLY (
    SELECT
        CAST(b.issue_date AS DATE) AS event_date,
        'BILL_ISSUED' AS event_type,
        CAST(b.bill_id AS VARCHAR(30)) AS reference_id,
        CONCAT(b.billing_month, ' | Payable=', b.total_payable, ' | Status=', b.bill_status) AS amount_or_status
    FROM dbo.bills b
    WHERE b.customer_id = c.customer_id
      AND b.issue_date <= CAST('2026-08-28' AS DATE)

    UNION ALL

    SELECT
        CAST(p.payment_date AS DATE) AS event_date,
        'PAYMENT_RECORDED' AS event_type,
        p.transaction_ref AS reference_id,
        CONCAT('Paid=', p.amount_paid, ' via ', p.payment_channel) AS amount_or_status
    FROM dbo.payments p
    WHERE p.customer_id = c.customer_id
      AND p.payment_date <= CAST('2026-08-28' AS DATE)

    UNION ALL

    SELECT
        CAST(comp.filed_date AS DATE) AS event_date,
        'COMPLAINT_LOGGED' AS event_type,
        CAST(comp.complaint_id AS VARCHAR(30)) AS reference_id,
        CONCAT(comp.complaint_type, ' | Status=', comp.complaint_status) AS amount_or_status
    FROM dbo.complaints comp
    WHERE comp.customer_id = c.customer_id
      AND comp.filed_date <= CAST('2026-08-28' AS DATE)
) ev
WHERE c.account_number = @account_number
ORDER BY ev.event_date ASC, ev.event_type ASC;