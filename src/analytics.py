import json
from pathlib import Path
import sqlite3

def compute_run_metrics(conn: sqlite3.Connection, run_id: str) -> dict:
    rows = conn.execute(
        """
        SELECT machine_id, cycle_time, defect_count, has_error
        FROM clean_records
        WHERE run_id = ?
        """,
        (run_id,),
    ).fetchall()

    total_records = len(rows)
    if total_records == 0:
        return {
            "run_id": run_id,
            "total_records": 0,
            "average_cycle_time": None,
            "total_defects": 0,
            "production_count_by_machine": {},
            "error_records": 0,
            "error_rate_pct": 0.0,
        }

    cycle_times = [r["cycle_time"] for r in rows if r["cycle_time"] is not None]
    avg_cycle_time = round(sum(cycle_times) / len(cycle_times), 4) if cycle_times else None

    total_defects = sum(r["defect_count"] for r in rows if r["defect_count"] is not None and r["defect_count"] >= 0)
    error_records = sum(1 for r in rows if r["has_error"] == 1)
    error_rate_pct = round((error_records / total_records) * 100.0, 4)

    by_machine: dict[str, int] = {}
    for r in rows:
        key = r["machine_id"] or "UNKNOWN"
        by_machine[key] = by_machine.get(key, 0) + 1

    return {
        "run_id": run_id,
        "total_records": total_records,
        "average_cycle_time": avg_cycle_time,
        "total_defects": total_defects,
        "production_count_by_machine": dict(sorted(by_machine.items())),
        "error_records": error_records,
        "error_rate_pct": error_rate_pct,
    }

def write_results_json(metrics: dict, output_path: str | Path) -> None:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")