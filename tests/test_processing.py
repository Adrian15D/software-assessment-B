"""Pruebas de la limpieza, las métricas y la carga de archivos.

Cada prueba sigue tres pasos: preparar, ejecutar y comprobar (assert).
"""
from pathlib import Path
import sqlite3

from src.analytics import compute_run_metrics
from src.db import get_connection
from src.main import ingest_csv
from src.processing import validate_and_clean_row


def test_valid_row_has_no_errors():
    """Una fila correcta no debe marcarse con error."""
    # Preparar
    row = {
        "Timestamp": "2026-11-02 06:00:00",
        "Machine ID": "MC-001",
        "Product ID": "PRD-001",
        "Cycle Time": "47.72",
        "Production Status": "Completed",
        "Defect Count": "0",
        "Temperature": "42.16",
    }

    # Ejecutar
    cleaned = validate_and_clean_row(row, row_number=1)

    # Comprobar
    assert cleaned["has_error"] == 0
    assert cleaned["error_reasons_json"] == "[]"  # Lista de errores vacía


def test_invalid_row_flags_errors():
    """Una fila con varios problemas debe anotar cada uno."""
    row = {
        "Timestamp": "2026-11-04 18:30:00",
        "Machine ID": "",            # Falta la maquina
        "Product ID": "PRD-001",
        "Cycle Time": "-5.0",        # Tiempo negativo
        "Production Status": "Rejected",
        "Defect Count": "-1",        # Defectos negativos
        "Temperature": "145.0",      # Fuera de rango (maximo 120)
    }

    cleaned = validate_and_clean_row(row, row_number=2)

    assert cleaned["has_error"] == 1
    errors = cleaned["error_reasons_json"]
    assert "missing_machine_id" in errors
    assert "negative_cycle_time" in errors
    assert "negative_defect_count" in errors
    assert "temperature_out_of_range" in errors
    assert "production_rejected" in errors


def test_empty_run_metrics_no_division_by_zero():
    """Sin registros, las métricas no deben fallar al dividir."""
    # ":memory:" crea una base temporal que no se guarda en disco.
    conn = get_connection(":memory:")

    metrics = compute_run_metrics(conn, "run-empty")

    assert metrics["total_records"] == 0
    assert metrics["average_cycle_time"] is None
    assert metrics["error_rate_pct"] == 0.0
    conn.close()


def test_ingest_is_idempotent(tmp_path: Path):
    """Cargar dos veces el mismo archivo no debe duplicar datos."""
    # tmp_path es una carpeta temporal que crea pytest.
    csv_file = tmp_path / "sample.csv"
    csv_file.write_text(
        "Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature\n"
        "2026-11-02 06:00:00,MC-001,PRD-001,50.0,Completed,1,40.0\n",
        encoding="utf-8",
    )
    db_file = tmp_path / "test.db"
    out_file = tmp_path / "results.json"

    first = ingest_csv(csv_file, db_file, out_file)
    second = ingest_csv(csv_file, db_file, out_file)

    assert first == second

    # Contar directamente en la base: debe haber una sola carga y una sola fila.
    conn = sqlite3.connect(db_file)
    runs_count = conn.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0]
    records_count = conn.execute("SELECT COUNT(*) FROM clean_records").fetchone()[0]
    conn.close()

    assert runs_count == 1
    assert records_count == 1
