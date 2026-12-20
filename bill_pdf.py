from __future__ import annotations

from datetime import datetime
from typing import Any


def _fmt_pkr(value: Any) -> str:
    try:
        num = float(str(value).replace(",", "").strip())
        return f"PKR {num:,.2f}"
    except Exception:
        return f"PKR {value if value is not None else '0.00'}"


def _clean_latin1(text: Any) -> str:
    s = str(text if text is not None else "-")
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2026": "...",
        "\u20b9": "PKR ",
        "\u202f": " ",
        "\u00a0": " ",
    }
    for old, new in replacements.items():
        s = s.replace(old, new)
    return s.encode("latin-1", errors="replace").decode("latin-1")


def _escape_pdf_text(text: str) -> str:
    return (
        _clean_latin1(text)
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


def _build_pdf_with_fpdf(
    customer: dict[str, Any],
    bill: dict[str, Any],
    snapshot_time: str,
) -> bytes | None:
    try:
        from fpdf import FPDF
    except Exception:
        return None

    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    # Clean simple header banner matching dashboard branding
    pdf.set_fill_color(10, 27, 54)
    pdf.rect(10, 10, 190, 26, style="F")
    pdf.set_fill_color(0, 184, 230)
    pdf.rect(10, 10, 3.5, 26, style="F")

    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 15)
    pdf.set_xy(16, 13.5)
    pdf.cell(125, 7, _clean_latin1("365 ELECTRICAL"))

    pdf.set_text_color(125, 218, 255)
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_xy(16, 20.5)
    pdf.cell(125, 5, _clean_latin1("ANY TIME ELECTRICAL SOLUTIONS  |  ROSHNI ASSIST"))

    pdf.set_text_color(210, 225, 240)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_xy(16, 26)
    pdf.cell(125, 5, _clean_latin1("Customer Electricity Billing Statement"))

    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_xy(142, 14.5)
    pdf.cell(53, 6, _clean_latin1(f"Bill Month: {bill.get('billing_month', '-')}"), align="R")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_xy(142, 22)
    pdf.cell(53, 6, _clean_latin1(f"Status: {bill.get('bill_status', '-')}"), align="R")

    pdf.set_text_color(25, 30, 35)
    pdf.set_y(41)

    # 1. Customer & Connection Information
    pdf.set_fill_color(238, 246, 252)
    pdf.set_draw_color(195, 212, 226)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.cell(190, 8, _clean_latin1("  1. Customer & Connection Information"), border=1, ln=1, fill=True)

    info_rows = [
        ("Customer Name", customer.get("customer_name", "-"), "Account Number", customer.get("account_number", "-")),
        ("Service Area", customer.get("area", "-"), "Customer ID", customer.get("customer_id", "-")),
        ("Connection Type", customer.get("connection_type", "-"), "Meter Number", customer.get("meter_number", "-")),
        ("Sanctioned Load", f"{customer.get('sanctioned_load_kw', '-')} kW", "Account Status", customer.get("account_status", "-")),
    ]
    for k1, v1, k2, v2 in info_rows:
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(38, 7, _clean_latin1(f" {k1}"), border=1)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(57, 7, _clean_latin1(f" {v1}"), border=1)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(38, 7, _clean_latin1(f" {k2}"), border=1)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(57, 7, _clean_latin1(f" {v2}"), border=1, ln=1)

    pdf.ln(4)

    # 2. Meter Reading & Billing Schedule
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.cell(190, 8, _clean_latin1("  2. Meter Reading & Billing Schedule"), border=1, ln=1, fill=True)

    reading_rows = [
        ("Previous Reading", f"{bill.get('previous_reading', '-')} kWh", "Reading Date", bill.get("reading_date", "-")),
        ("Current Reading", f"{bill.get('current_reading', '-')} kWh", "Issue Date", bill.get("issue_date", "-")),
        ("Units Consumed", f"{bill.get('units_consumed', '-')} kWh", "Due Date", bill.get("due_date", "-")),
        ("Bill ID", bill.get("bill_id", "-"), "Remarks", bill.get("remarks") or "Normal reading"),
    ]
    for k1, v1, k2, v2 in reading_rows:
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(38, 7, _clean_latin1(f" {k1}"), border=1)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(57, 7, _clean_latin1(f" {v1}"), border=1)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(38, 7, _clean_latin1(f" {k2}"), border=1)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(57, 7, _clean_latin1(f" {v2}"), border=1, ln=1)

    pdf.ln(4)

    # 3. Charges & Payable Breakdown (PKR)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.cell(190, 8, _clean_latin1("  3. Charges & Payable Breakdown (PKR)"), border=1, ln=1, fill=True)

    pdf.set_fill_color(226, 238, 248)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(135, 7.5, _clean_latin1(" Billing Component"), border=1, fill=True)
    pdf.cell(55, 7.5, _clean_latin1("Amount (PKR) "), border=1, ln=1, align="R", fill=True)

    charge_items = [
        ("Energy Charges", _fmt_pkr(bill.get("energy_charges"))),
        ("Fuel Price Adjustment (FPA)", _fmt_pkr(bill.get("fuel_price_adjustment"))),
        ("Fixed Charges", _fmt_pkr(bill.get("fixed_charges"))),
        ("Electricity Duty", _fmt_pkr(bill.get("electricity_duty"))),
        ("TV License Fee", _fmt_pkr(bill.get("tv_license_fee"))),
        ("Sales Tax (GST)", _fmt_pkr(bill.get("sales_tax"))),
        ("Current Month Charges", _fmt_pkr(bill.get("current_charges"))),
        ("Previous Arrears", _fmt_pkr(bill.get("arrears"))),
    ]
    for label, amt in charge_items:
        pdf.set_font("Helvetica", "", 9.2)
        pdf.cell(135, 7, _clean_latin1(f" {label}"), border=1)
        pdf.cell(55, 7, _clean_latin1(f"{amt} "), border=1, ln=1, align="R")

    # Highlighted Totals
    pdf.set_fill_color(218, 241, 231)
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(135, 8.5, _clean_latin1(" TOTAL PAYABLE (ON OR BEFORE DUE DATE)"), border=1, fill=True)
    pdf.cell(55, 8.5, _clean_latin1(f"{_fmt_pkr(bill.get('total_payable'))} "), border=1, ln=1, align="R", fill=True)

    pdf.set_fill_color(253, 237, 232)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.cell(135, 8, _clean_latin1(" PAYABLE AFTER DUE DATE (WITH LATE PAYMENT SURCHARGE)"), border=1, fill=True)
    pdf.cell(55, 8, _clean_latin1(f"{_fmt_pkr(bill.get('payable_after_due_date'))} "), border=1, ln=1, align="R", fill=True)

    pdf.ln(6)

    # Footer / Disclaimer
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(95, 105, 110)
    generated_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    pdf.multi_cell(
        190,
        4.5,
        _clean_latin1(
            f"Generated via Roshni Assist on {generated_ts} (Reference Dataset Snapshot: {snapshot_time}).\n"
            "Academic & Synthetic Dataset Notice: All customer, meter, slab, and billing figures belong to the synthetic "
            "365 Electrical training dataset and do not represent an actual utility invoice."
        ),
    )

    raw_out = pdf.output(dest="S")
    if isinstance(raw_out, str):
        return raw_out.encode("latin-1")
    return bytes(raw_out)


def _build_pure_python_pdf(
    customer: dict[str, Any],
    bill: dict[str, Any],
    snapshot_time: str,
) -> bytes:
    """Zero-dependency fallback PDF writer if fpdf2 is unavailable."""
    lines = [
        "365 ELECTRICAL - ANY TIME ELECTRICAL SOLUTIONS (ROSHNI ASSIST)",
        "========================================================================",
        f"Billing Month: {bill.get('billing_month', '-')}   |   Status: {bill.get('bill_status', '-')}",
        f"Customer Name: {customer.get('customer_name', '-')}   |   Account #: {customer.get('account_number', '-')}",
        f"Area: {customer.get('area', '-')}   |   Connection: {customer.get('connection_type', '-')}   |   Meter: {customer.get('meter_number', '-')}",
        f"Sanctioned Load: {customer.get('sanctioned_load_kw', '-')} kW   |   Account Status: {customer.get('account_status', '-')}",
        "------------------------------------------------------------------------",
        f"Previous Reading: {bill.get('previous_reading', '-')} kWh   |   Current Reading: {bill.get('current_reading', '-')} kWh",
        f"Units Consumed:   {bill.get('units_consumed', '-')} kWh   |   Reading Date: {bill.get('reading_date', '-')}",
        f"Issue Date:       {bill.get('issue_date', '-')}   |   Due Date: {bill.get('due_date', '-')}",
        f"Remarks:          {bill.get('remarks') or 'Normal reading'}",
        "------------------------------------------------------------------------",
        f"Energy Charges:               {_fmt_pkr(bill.get('energy_charges'))}",
        f"Fuel Price Adjustment (FPA):  {_fmt_pkr(bill.get('fuel_price_adjustment'))}",
        f"Fixed Charges:                {_fmt_pkr(bill.get('fixed_charges'))}",
        f"Electricity Duty:             {_fmt_pkr(bill.get('electricity_duty'))}",
        f"TV License Fee:               {_fmt_pkr(bill.get('tv_license_fee'))}",
        f"Sales Tax (GST):              {_fmt_pkr(bill.get('sales_tax'))}",
        f"Current Month Charges:        {_fmt_pkr(bill.get('current_charges'))}",
        f"Previous Arrears:             {_fmt_pkr(bill.get('arrears'))}",
        "========================================================================",
        f"TOTAL PAYABLE (ON/BEFORE DUE DATE): {_fmt_pkr(bill.get('total_payable'))}",
        f"PAYABLE AFTER DUE DATE:             {_fmt_pkr(bill.get('payable_after_due_date'))}",
        "========================================================================",
        f"Snapshot Clock: {snapshot_time}",
        "Disclaimer: Synthetic 365 Electrical training dataset invoice.",
    ]

    content_ops = ["BT", "/F1 10 Tf", "45 785 Td", "15 TL"]
    for idx, line in enumerate(lines):
        escaped = _escape_pdf_text(line)
        if idx == 0:
            content_ops.append(f"({escaped}) Tj")
        else:
            content_ops.append(f"T* ({escaped}) Tj")
    content_ops.append("ET")
    stream_bytes = "\n".join(content_ops).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1") + stream_bytes + b"\nendstream\nendobj\n",
    ]

    pdf_buf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf_buf))
        pdf_buf.extend(obj)

    xref_offset = len(pdf_buf)
    pdf_buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf_buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf_buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    pdf_buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("latin-1")
    )
    return bytes(pdf_buf)


def generate_bill_pdf_bytes(
    customer: dict[str, Any] | None,
    bill: dict[str, Any] | None,
    snapshot_time: str = "2026-08-27 18:15:00",
) -> tuple[bytes, str]:
    """
    Generate downloadable PDF bill bytes and a suggested filename.
    Uses fpdf2 when installed, with a pure-Python PDF fallback.
    """
    cust = customer or {}
    b = bill or {}
    acct = str(cust.get("account_number") or b.get("account_number") or "account")
    month = str(b.get("billing_month") or "latest")
    filename = f"365_Electric_Bill_{acct}_{month}.pdf"

    pdf_bytes = _build_pdf_with_fpdf(cust, b, snapshot_time)
    if pdf_bytes is None:
        pdf_bytes = _build_pure_python_pdf(cust, b, snapshot_time)

    return pdf_bytes, filename