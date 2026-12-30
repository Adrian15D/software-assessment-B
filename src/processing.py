"""Paso 1: revisar y limpiar cada fila del CSV.

Ninguna fila se borra. Si algo está mal, se marca con has_error = 1
y se anota el motivo.
"""
from datetime import datetime
import json
import math
from typing import Any

VALID_STATUSES = {"Completed", "Downtime", "Rejected"}
TIMESTAMP_FORMATS = ["%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"]
MIN_TEMPERATURE = -20.0
MAX_TEMPERATURE = 120.0


def clean_text(value: Any) -> str | None:
    """Quita espacios. Si no queda nada, devuelve None."""
    text = (value or "").strip()
    if text == "":
        return None
    return text


def to_float(value: Any) -> float | None:
    """Convierte a número decimal. Devuelve None si no se puede."""
    if value is None:
        return None
    try:
        number = float(str(value).strip())
    except ValueError:
        return None
    # float() acepta "nan" e "inf", que no sirven como medicion.
    if not math.isfinite(number):
        return None
    return number


def to_int(value: Any) -> int | None:
    """Convierte a número entero. "1.5" no es válido."""
    number = to_float(value)
    if number is None or not number.is_integer():
        return None
    return int(number)


def is_valid_timestamp(value: str | None) -> bool:
    if value is None:
        return False
    for date_format in TIMESTAMP_FORMATS:
        try:
            datetime.strptime(value, date_format)
            return True
        except ValueError:
            pass  # No coincide con este formato: se prueba el siguiente.
    return False


def validate_and_clean_row(row: dict[str, Any], row_number: int) -> dict[str, Any]:
    """Recibe una fila del CSV y devuelve la fila limpia con sus errores."""
    # 1. Limpiar y convertir cada columna.
    timestamp = clean_text(row.get("Timestamp"))
    machine_id = clean_text(row.get("Machine ID"))
    product_id = clean_text(row.get("Product ID"))
    status = clean_text(row.get("Production Status"))
    cycle_time = to_float(row.get("Cycle Time"))
    defect_count = to_int(row.get("Defect Count"))
    temperature = to_float(row.get("Temperature"))

    # 2. Aplicar las reglas y anotar cada problema.
    errors = []

    if not is_valid_timestamp(timestamp):
        errors.append("invalid_timestamp")
    if machine_id is None:
        errors.append("missing_machine_id")
    if product_id is None:
        errors.append("missing_product_id")
    if status not in VALID_STATUSES:
        errors.append("invalid_production_status")

    if cycle_time is None:
        errors.append("missing_or_invalid_cycle_time")
    elif cycle_time < 0:
        errors.append("negative_cycle_time")

    if defect_count is None:
        errors.append("missing_or_invalid_defect_count")
    elif defect_count < 0:
        errors.append("negative_defect_count")

    if temperature is None:
        errors.append("missing_or_invalid_temperature")
    elif temperature < MIN_TEMPERATURE or temperature > MAX_TEMPERATURE:
        errors.append("temperature_out_of_range")

    if status == "Rejected":
        errors.append("production_rejected")

    # 3. Devolver la fila limpia.
    return {
        "row_number": row_number,
        "timestamp_raw": timestamp,
        "machine_id": machine_id,
        "product_id": product_id,
        "cycle_time": cycle_time,
        "production_status": status,
        "defect_count": defect_count,
        "temperature": temperature,
        "has_error": 1 if errors else 0,
        "error_reasons_json": json.dumps(errors),  # SQLite no guarda listas.
    }
