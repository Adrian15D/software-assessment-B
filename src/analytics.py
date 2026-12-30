"""Paso 3: calcular las cinco métricas."""
import json
from pathlib import Path
import sqlite3


def calculate_metrics(records: list) -> dict:
    """Calcula las métricas a partir de una lista de registros ya limpios."""
    total_records = len(records)
    total_defects = 0
    error_records = 0
    cycle_times = []
    count_by_machine = {}

    for record in records:
        if record["cycle_time"] is not None:
            cycle_times.append(record["cycle_time"])

        # Un conteo negativo de defectos no existe: no se suma.
        if record["defect_count"] is not None and record["defect_count"] >= 0:
            total_defects += record["defect_count"]

        if record["has_error"] == 1:
            error_records += 1

        machine = record["machine_id"] or "UNKNOWN"
        count_by_machine[machine] = count_by_machine.get(machine, 0) + 1

    # Se revisa que la lista no esté vacía para no dividir entre cero.
    average_cycle_time = None
    if cycle_times:
        average_cycle_time = round(sum(cycle_times) / len(cycle_times), 4)

    error_rate_pct = 0.0
    if total_records > 0:
        error_rate_pct = round(error_records / total_records * 100, 4)

    return {
        "total_records": total_records,
        "average_cycle_time": average_cycle_time,
        "total_defects": total_defects,
        "production_count_by_machine": dict(sorted(count_by_machine.items())),
        "error_records": error_records,
        "error_rate_pct": error_rate_pct,
    }


def compute_run_metrics(conn: sqlite3.Connection, run_id: str) -> dict:
    """Lee de la base los registros de una carga y calcula sus métricas."""
    records = conn.execute(
        """
        SELECT machine_id, cycle_time, defect_count, has_error
        FROM clean_records
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchall()

    metrics = {"run_id": run_id}
    metrics.update(calculate_metrics(records))
    return metrics


def write_results_json(metrics: dict, output_path: str | Path) -> None:
    """Guarda las métricas en un archivo JSON."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
