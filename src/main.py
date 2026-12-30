"""Programa principal: leer el CSV, limpiarlo, guardarlo y calcular métricas."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

from src.analytics import calculate_metrics, compute_run_metrics, write_results_json
from src.db import get_connection
from src.processing import validate_and_clean_row


def file_sha256(path: Path) -> str:
    """Huella del archivo: el mismo contenido siempre da la misma huella."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path) -> list[dict]:
    """Devuelve una lista con un diccionario por cada fila."""
    with path.open("r", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def run_exists(conn: sqlite3.Connection, run_id: str) -> bool:
    row = conn.execute(
        "SELECT run_id FROM ingestion_runs WHERE run_id = ?", (run_id,)
    ).fetchone()
    return row is not None


def save_run(
    conn: sqlite3.Connection,
    run_id: str,
    csv_path: Path,
    digest: str,
    raw_rows: list[dict],
    clean_rows: list[dict],
) -> None:
    """Guarda en las tres tablas: resumen, filas originales y filas limpias."""
    summary = calculate_metrics(clean_rows)
    conn.execute(
        """
        INSERT INTO ingestion_runs (
            run_id, source_file, file_sha256, created_at,
            total_records, error_records, error_rate_pct,
            avg_cycle_time, total_defects
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id,
            str(csv_path),
            digest,
            datetime.now(timezone.utc).isoformat(),
            summary["total_records"],
            summary["error_records"],
            summary["error_rate_pct"],
            summary["average_cycle_time"],
            summary["total_defects"],
        ),
    )

    for row_number, row in enumerate(raw_rows, start=1):
        conn.execute(
            "INSERT INTO raw_records (run_id, row_number, payload_json) VALUES (?, ?, ?)",
            (run_id, row_number, json.dumps(row, ensure_ascii=False)),
        )

    for row in clean_rows:
        conn.execute(
            """
            INSERT INTO clean_records (
                run_id, row_number, timestamp_raw, machine_id, product_id,
                cycle_time, production_status, defect_count, temperature,
                has_error, error_reasons_json
            ) VALUES (
                :run_id, :row_number, :timestamp_raw, :machine_id, :product_id,
                :cycle_time, :production_status, :defect_count, :temperature,
                :has_error, :error_reasons_json
            )
            """,
            {"run_id": run_id, **row},
        )


def ingest_csv(csv_path: Path, db_path: Path, output_json: Path) -> dict:
    """Todo el proceso, paso a paso. Devuelve las métricas."""
    # 1. Identificar el archivo por su contenido.
    digest = file_sha256(csv_path)
    run_id = f"run-{digest[:12]}"

    conn = get_connection(db_path)
    try:
        # "with conn" guarda todo junto; si algo falla, no guarda nada.
        with conn:
            # 2. Si el archivo ya se había cargado, no se duplica.
            if not run_exists(conn, run_id):
                # 3. Leer, limpiar y guardar.
                raw_rows = read_csv(csv_path)
                clean_rows = []
                for row_number, row in enumerate(raw_rows, start=1):
                    clean_rows.append(validate_and_clean_row(row, row_number))
                save_run(conn, run_id, csv_path, digest, raw_rows, clean_rows)

            # 4. Calcular las métricas y escribir el JSON.
            metrics = compute_run_metrics(conn, run_id)
            write_results_json(metrics, output_json)
    finally:
        conn.close()

    return metrics


def main() -> None:
    """Permite ejecutar: python -m src.main ingest --input archivo.csv"""
    parser = argparse.ArgumentParser(description="Manufacturing Data Intelligence CLI")
    commands = parser.add_subparsers(dest="command", required=True)

    ingest = commands.add_parser("ingest", help="Ingest CSV into SQLite and compute metrics")
    ingest.add_argument("--input", required=True, type=Path)
    ingest.add_argument("--db", default=Path("output/app.db"), type=Path)
    ingest.add_argument("--output", default=Path("output/results.json"), type=Path)

    args = parser.parse_args()
    metrics = ingest_csv(args.input, args.db, args.output)
    print(json.dumps(metrics, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
