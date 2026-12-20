import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_SNAPSHOT_TIME = "2026-08-27 14:00:00"


def load_env_file() -> None:
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


def _sql_literal(val: Any) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, (int, float)):
        return str(val)
    text = str(val).replace("'", "''")
    return f"N'{text}'"


def _bind_qmark_sql(sql: str, params: tuple[Any, ...] = ()) -> str:
    if not params:
        return sql
    parts = sql.split("?")
    if len(parts) - 1 != len(params):
        raise ValueError("SQL parameter count does not match placeholder count.")
    out: list[str] = [parts[0]]
    for idx, p in enumerate(params):
        out.append(_sql_literal(p))
        out.append(parts[idx + 1])
    return "".join(out)


def _assert_readonly_sql(sql: str) -> None:
    """Ensure only read-only SELECT / CTE queries are executed."""
    cleaned = re.sub(r"--.*?$", "", sql, flags=re.MULTILINE)
    cleaned = re.sub(r"/\*.*?\*/", "", cleaned, flags=re.DOTALL).strip()
    first_token = re.match(r"^\s*([A-Za-z]+)", cleaned)
    if not first_token or first_token.group(1).upper() not in {"SELECT", "WITH"}:
        raise PermissionError("Write or non-read-only SQL statements are not permitted.")
    if re.search(
        r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|MERGE|EXEC|EXECUTE|CREATE|GRANT|REVOKE)\b",
        cleaned,
        flags=re.IGNORECASE,
    ):
        raise PermissionError("Forbidden SQL write/DDL keyword detected in read-only query.")


def _fetch_all_dicts(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    _assert_readonly_sql(sql)
    load_env_file()

    server = os.getenv("SQL_SERVER", "localhost")
    database = os.getenv("SQL_DATABASE", "RoshniAssist")
    user = os.getenv("SQL_READONLY_USER", "roshni_readonly")
    password = os.getenv("SQL_READONLY_PASSWORD", "")

    bound_sql = _bind_qmark_sql(sql, params)
    wrapped_sql = (
        "SET NOCOUNT ON; "
        "SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED; "
        f"{bound_sql}"
    )

    cmd = [
        "sqlcmd",
        "-S",
        server,
        "-d",
        database,
        "-U",
        user,
        "-P",
        password,
        "-C",
        "-s",
        "\x1f",
        "-W",
        "-Q",
        wrapped_sql,
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        err_msg = (proc.stderr or proc.stdout or "sqlcmd failed").strip()
        raise RuntimeError(f"SQL query failed via sqlcmd: {err_msg}")

    lines = [ln.rstrip("\r\n") for ln in (proc.stdout or "").splitlines() if ln.strip()]
    if len(lines) < 2:
        return []

    header_line = lines[0]
    if "\x1f" not in header_line:
        return []

    headers = [h.strip() for h in header_line.split("\x1f")]
    data_lines = [
        ln for ln in lines[1:]
        if not re.fullmatch(r"[-\x1f\s]+", ln)
        and not re.match(r"^\(\d+\s+rows?\s+affected\)$", ln.strip(), flags=re.IGNORECASE)
    ]

    rows: list[dict[str, Any]] = []
    for ln in data_lines:
        vals = [v.strip() for v in ln.split("\x1f")]
        if len(vals) < len(headers):
            vals.extend([""] * (len(headers) - len(vals)))
        row_dict: dict[str, Any] = {}
        for col, raw_v in zip(headers, vals):
            row_dict[col] = None if raw_v.upper() == "NULL" or raw_v == "" else raw_v
        rows.append(row_dict)
    return rows


def _parse_dt(val: Any) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    text = str(val).strip()
    if not text:
        return None
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(text[:26], fmt)
        except ValueError:
            continue
    return None


def list_customers(limit: int = 100) -> list[dict[str, Any]]:
    """Fetch customer accounts for Streamlit account selector dropdown."""
    safe_limit = max(1, min(int(limit), 500))
    sql = f"""
        SELECT TOP {safe_limit}
            customer_id,
            account_number,
            customer_name,
            area,
            connection_type,
            sanctioned_load_kw,
            meter_number,
            account_status
        FROM dbo.customers
        ORDER BY account_number ASC
    """
    return _fetch_all_dicts(sql, ())


def get_customer_account(account_number: str) -> dict[str, Any] | None:
    """Fetch customer profile and connection details by exact account_number."""
    acct = str(account_number).strip()
    if not acct:
        return None
    sql = """
        SELECT TOP 1
            customer_id,
            account_number,
            customer_name,
            area,
            connection_type,
            sanctioned_load_kw,
            meter_number,
            connection_date,
            account_status
        FROM dbo.customers
        WHERE account_number = ?
    """
    rows = _fetch_all_dicts(sql, (acct,))
    return rows[0] if rows else None


def get_bill(account_number: str, limit: int = 3) -> list[dict[str, Any]]:
    """Fetch bills for a given account_number (preserving leading zeroes)."""
    acct = str(account_number).strip()
    if not acct:
        return []
    safe_limit = max(1, min(int(limit), 20))
    sql = f"""
        SELECT TOP {safe_limit} b.*, c.account_number, c.connection_type, c.area
        FROM dbo.bills b
        INNER JOIN dbo.customers c ON b.customer_id = c.customer_id
        WHERE c.account_number = ?
        ORDER BY b.billing_month DESC, b.bill_id DESC
    """
    return _fetch_all_dicts(sql, (acct,))


def get_bill_by_month(account_number: str, billing_month: str) -> list[dict[str, Any]]:
    """Fetch bill(s) for a specific account_number and billing_month (e.g. '2026-07')."""
    acct = str(account_number).strip()
    month = str(billing_month).strip()
    if not acct or not month:
        return []
    sql = """
        SELECT b.*, c.account_number, c.connection_type, c.area
        FROM dbo.bills b
        INNER JOIN dbo.customers c ON b.customer_id = c.customer_id
        WHERE c.account_number = ? AND b.billing_month = ?
        ORDER BY b.bill_id DESC
    """
    return _fetch_all_dicts(sql, (acct, month))


def get_payment_history(account_number: str, limit: int = 5) -> list[dict[str, Any]]:
    """Fetch payment history for a given account_number (preserving leading zeroes)."""
    acct = str(account_number).strip()
    if not acct:
        return []
    safe_limit = max(1, min(int(limit), 20))
    sql = f"""
        SELECT TOP {safe_limit}
            p.*,
            c.account_number,
            b.billing_month,
            b.total_payable,
            b.bill_status
        FROM dbo.payments p
        INNER JOIN dbo.customers c ON p.customer_id = c.customer_id
        LEFT JOIN dbo.bills b ON p.bill_id = b.bill_id
        WHERE c.account_number = ?
        ORDER BY p.payment_date DESC, p.payment_id DESC
    """
    return _fetch_all_dicts(sql, (acct,))


def get_complaints(
    account_number: str,
    limit: int = 5,
    as_of: str = DEFAULT_SNAPSHOT_TIME,
) -> list[dict[str, Any]]:
    """Fetch complaints for a given account_number with snapshot date normalization."""
    acct = str(account_number).strip()
    if not acct:
        return []
    safe_limit = max(1, min(int(limit), 20))
    sql = f"""
        SELECT TOP {safe_limit}
            cp.*,
            c.account_number
        FROM dbo.complaints cp
        INNER JOIN dbo.customers c ON cp.customer_id = c.customer_id
        WHERE c.account_number = ?
        ORDER BY cp.filed_date DESC, cp.complaint_id DESC
    """
    rows = _fetch_all_dicts(sql, (acct,))
    snapshot_dt = _parse_dt(as_of)
    snapshot_date = snapshot_dt.date() if snapshot_dt is not None else None

    normalized_rows: list[dict[str, Any]] = []
    for rec in rows:
        item = dict(rec)
        raw_status = str(item.get("complaint_status") or "").strip()
        resolved_dt = _parse_dt(item.get("resolved_date"))
        resolved_date = resolved_dt.date() if resolved_dt is not None else None

        if (
            raw_status.lower() == "resolved"
            and snapshot_date is not None
            and resolved_date is not None
            and resolved_date > snapshot_date
        ):
            item["raw_complaint_status"] = raw_status
            item["snapshot_status"] = "Unresolved as of snapshot"
            item["future_resolved_flag"] = True
            item["prior_state_known"] = False
            item["snapshot_note"] = (
                f"Recorded resolved_date ({resolved_date.isoformat()}) is after snapshot "
                f"({snapshot_date.isoformat()}); treated as unresolved as of snapshot with "
                "prior workflow state unknown."
            )
        else:
            item["raw_complaint_status"] = raw_status if raw_status else None
            item["snapshot_status"] = raw_status if raw_status else "Unknown"
            item["future_resolved_flag"] = False
            item["prior_state_known"] = True
            item["snapshot_note"] = None

        normalized_rows.append(item)

    return normalized_rows


def get_tariff_slabs(connection_type: str | None = None) -> list[dict[str, Any]]:
    """Fetch tariff slab rates, optionally filtered by connection_type."""
    if connection_type and connection_type.strip():
        sql = """
            SELECT tariff_id, connection_type, units_from, units_to, rate_per_unit
            FROM dbo.tariff_slabs
            WHERE LOWER(connection_type) = LOWER(?)
            ORDER BY connection_type, units_from ASC
        """
        return _fetch_all_dicts(sql, (connection_type.strip(),))

    sql = """
        SELECT tariff_id, connection_type, units_from, units_to, rate_per_unit
        FROM dbo.tariff_slabs
        ORDER BY connection_type, units_from ASC
    """
    return _fetch_all_dicts(sql, ())


def get_outage_status(
    account_number: str | None = None,
    area: str | None = None,
    as_of: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """
    Lookup outage records by account_number (via customer area) or area/feeder_name.
    Handles exact vs ambiguous area matches, snapshot reference time (as_of),
    and separates current/recent records from upcoming scheduled events.
    """
    acct = str(account_number).strip() if account_number else None
    area_clean = str(area).strip() if area else None
    safe_limit = max(1, min(int(limit), 25))

    resolved_area = area_clean
    if acct and not resolved_area:
        cust = get_customer_account(acct)
        if cust and cust.get("area") is not None:
            resolved_area = str(cust["area"]).strip() or None

    if resolved_area:
        exact_sql = f"""
            SELECT TOP {safe_limit} o.*
            FROM dbo.outages o
            WHERE LOWER(o.area) = LOWER(?) OR LOWER(o.feeder_name) = LOWER(?)
            ORDER BY o.start_time DESC, o.outage_id DESC
        """
        rows = _fetch_all_dicts(exact_sql, (resolved_area, resolved_area))
        match_mode = "exact"

        if not rows:
            like_sql = """
                SELECT o.*
                FROM dbo.outages o
                WHERE o.area LIKE ? OR o.feeder_name LIKE ?
                ORDER BY o.start_time DESC, o.outage_id DESC
            """
            like_val = f"%{resolved_area}%"
            rows = _fetch_all_dicts(like_sql, (like_val, like_val))
            match_mode = "partial"

            distinct_areas = sorted(
                {str(r.get("area") or "").strip() for r in rows if str(r.get("area") or "").strip()},
                key=str.lower,
            )
            if len(distinct_areas) > 1:
                return {
                    "status": "ambiguous",
                    "query_area": resolved_area,
                    "account_number": acct,
                    "candidates": distinct_areas,
                    "records": [],
                    "upcoming_events": [],
                    "snapshot_time": None,
                }

            rows = rows[:safe_limit]
    else:
        default_sql = f"""
            SELECT TOP {safe_limit} o.*
            FROM dbo.outages o
            ORDER BY o.start_time DESC, o.outage_id DESC
        """
        rows = _fetch_all_dicts(default_sql, ())
        match_mode = "recent_all"

    snapshot_dt = _parse_dt(as_of)
    if snapshot_dt is None:
        all_starts = [_parse_dt(r.get("start_time")) for r in rows if _parse_dt(r.get("start_time")) is not None]
        if not all_starts:
            max_rows = _fetch_all_dicts("SELECT MAX(start_time) AS max_start FROM dbo.outages", ())
            if max_rows:
                snapshot_dt = _parse_dt(max_rows[0].get("max_start"))
        else:
            snapshot_dt = max(all_starts)

    current_or_past: list[dict[str, Any]] = []
    upcoming_events: list[dict[str, Any]] = []

    for rec in rows:
        item = dict(rec)
        start_dt = _parse_dt(item.get("start_time"))
        status_val = str(item.get("outage_status") or "").strip().lower()

        is_upcoming = False
        if snapshot_dt is not None and start_dt is not None and start_dt > snapshot_dt:
            is_upcoming = True
        elif status_val == "scheduled" and snapshot_dt is not None and start_dt is not None and start_dt >= snapshot_dt:
            is_upcoming = True

        item["snapshot_classification"] = "upcoming" if is_upcoming else "snapshot_record"
        if is_upcoming:
            upcoming_events.append(item)
        else:
            current_or_past.append(item)

    return {
        "status": "ok" if rows else "not_found",
        "match_mode": match_mode,
        "query_area": resolved_area,
        "account_number": acct,
        "snapshot_time": snapshot_dt.strftime("%Y-%m-%d %H:%M:%S") if snapshot_dt is not None else None,
        "candidates": [resolved_area] if resolved_area else [],
        "records": current_or_past,
        "upcoming_events": upcoming_events,
    }