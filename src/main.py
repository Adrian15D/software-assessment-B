import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from src.analytics import compute_run_metrics, write_results_json
from src.db import get_connection
from src.processing import validate_and_clean_row

def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def ingest_csv(csv_path: Path, db_path: Path, output_json: Path) -> dict:
    digest = file_sha256(csv_path)
    run_id = f"run-{digest[:12]}"
    created_at = datetime.now(timezone.utc).isoformat()

    conn = get_connection(db_path)
    with conn:
        existing = conn.execute(
            "SELECT run_id FROM ingestion_runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if existing:
            metrics = compute_run_metrics(conn, run_id)
            write_results_json(metrics, output_json)
            return metrics

        with csv_path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            raw_rows = list(reader)

        cleaned_rows = [
            validate_and_clean_row(row, idx)
            for idx, row in enumerate(raw_rows, start=1)
        ]

        total_records = len(cleaned_rows)
        error_records = sum(r["has_error"] for r in cleaned_rows)
        error_rate_pct = round((error_records / total_records) * 100.0, 4) if total_records else 0.0
        cycle_times = [r["cycle_time"] for r in cleaned_rows if r["cycle_time"] is not None]
        avg_cycle_time = round(sum(cycle_times) / len(cycle_times), 4) if cycle_times else None
        total_defects = sum(
            r["defect_count"] for r in cleaned_rows
            if r["defect_count"] is not None and r["defect_count"] >= 0
        )

        conn.execute(
            """
            INSERT INTO ingestion_runs (
                run_id, source_file, file_sha256, created_at,
                total_records, error_records, error_rate_pct,
                avg_cycle_time, total_defects
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id, str(csv_path), digest, created_at,
                total_records, error_records, error_rate_pct,
                avg_cycle_time, total_defects,
            ),
        )

        conn.executemany(
            "INSERT INTO raw_records (run_id, row_number, payload_json) VALUES (?, ?, ?)",
            [
                (run_id, idx, json.dumps(row, ensure_ascii=False))
                for idx, row in enumerate(raw_rows, start=1)
            ],
        )

        conn.executemany(
            """
            INSERT INTO clean_records (
                run_id, row_number, timestamp_raw, machine_id, product_id,
                cycle_time, production_status, defect_count, temperature,
                has_error, error_reasons_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    run_id, r["row_number"], r["timestamp_raw"], r["machine_id"],
                    r["product_id"], r["cycle_time"], r["production_status"],
                    r["defect_count"], r["temperature"], r["has_error"],
                    r["error_reasons_json"],
                )
                for r in cleaned_rows
            ],
        )

        metrics = compute_run_metrics(conn, run_id)
        write_results_json(metrics, output_json)
        return metrics

def main() -> None:
    parser = argparse.ArgumentParser(description="Manufacturing Data Intelligence CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    ingest_cmd = sub.add_parser("ingest", help="Ingest CSV into SQLite and compute metrics")
    ingest_cmd.add_argument("--input", required=True, type=Path)
    ingest_cmd.add_argument("--db", default=Path("output/app.db"), type=Path)
    ingest_cmd.add_argument("--output", default=Path("output/results.json"), type=Path)

    args = parser.parse_args()
    if args.command == "ingest":
        metrics = ingest_csv(args.input, args.db, args.output)
        print(json.dumps(metrics, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()