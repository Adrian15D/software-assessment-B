from datetime import datetime
import json
import math
from typing import Any

VALID_STATUSES = {"Completed", "Downtime", "Rejected"}

def _parse_float(value: Any) -> float | None:
    if value is None:
        return None
    s = str(value).strip()
    if s == "" or s.lower() in {"nan", "null", "none"}:
        return None
    try:
        num = float(s)
        return num if math.isfinite(num) else None
    except ValueError:
        return None

def _parse_int(value: Any) -> int | None:
    num = _parse_float(value)
    if num is None or not num.is_integer():
        return None
    return int(num)

def _valid_timestamp(value: Any) -> bool:
    if not value:
        return False
    s = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            datetime.strptime(s, fmt)
            return True
        except ValueError:
            continue
    return False

def validate_and_clean_row(row: dict[str, Any], row_number: int) -> dict[str, Any]:
    reasons: list[str] = []

    ts_raw = (row.get("Timestamp") or "").strip() or None
    machine_id = (row.get("Machine ID") or "").strip() or None
    product_id = (row.get("Product ID") or "").strip() or None
    status = (row.get("Production Status") or "").strip() or None

    cycle_time = _parse_float(row.get("Cycle Time"))
    defect_count = _parse_int(row.get("Defect Count"))
    temperature = _parse_float(row.get("Temperature"))

    if not _valid_timestamp(ts_raw):
        reasons.append("invalid_timestamp")
    if not machine_id:
        reasons.append("missing_machine_id")
    if not product_id:
        reasons.append("missing_product_id")
    if status not in VALID_STATUSES:
        reasons.append("invalid_production_status")

    if cycle_time is None:
        reasons.append("missing_or_invalid_cycle_time")
    elif cycle_time < 0:
        reasons.append("negative_cycle_time")

    if defect_count is None:
        reasons.append("missing_or_invalid_defect_count")
    elif defect_count < 0:
        reasons.append("negative_defect_count")

    if temperature is None:
        reasons.append("missing_or_invalid_temperature")
    elif not (-20.0 <= temperature <= 120.0):
        reasons.append("temperature_out_of_range")

    if status == "Rejected":
        reasons.append("production_rejected")

    return {
        "row_number": row_number,
        "timestamp_raw": ts_raw,
        "machine_id": machine_id,
        "product_id": product_id,
        "cycle_time": cycle_time,
        "production_status": status,
        "defect_count": defect_count,
        "temperature": temperature,
        "has_error": 1 if reasons else 0,
        "error_reasons_json": json.dumps(reasons),
    }