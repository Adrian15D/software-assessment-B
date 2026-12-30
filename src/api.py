"""Paso 4: la API. Entrega por internet lo que está en la base."""
from contextlib import asynccontextmanager
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from src.analytics import compute_run_metrics
from src.db import get_connection
from src.main import ingest_csv

DEFAULT_DB = Path(os.getenv("APP_DB_PATH", "output/app.db"))
DEFAULT_OUTPUT_JSON = Path(os.getenv("APP_OUTPUT_JSON", "output/results.json"))


# --- Configuración ---------

@asynccontextmanager
async def lifespan(_: FastAPI):
    """Se ejecuta al encender la API."""
    # En Render la base se borra al dormirse, así que se vuelve a cargar.
    seed_csv = os.getenv("SEED_CSV")
    if seed_csv:
        ingest_csv(Path(seed_csv), DEFAULT_DB, DEFAULT_OUTPUT_JSON)
    yield


app = FastAPI(
    title="Manufacturing Data Intelligence API",
    version="0.2.0",
    lifespan=lifespan,
)

# CORS: permite que la página (en otra dirección) lea la API.
ALLOWED_ORIGINS = [
    "https://mdi-page-adrian15d.onrender.com",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
]
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET"])


# ----- Función de apoyo ---------

def find_latest_run(conn: sqlite3.Connection) -> sqlite3.Row:
    """Devuelve la carga más reciente. Si no hay ninguna, responde 404."""
    run = conn.execute(
        """
        SELECT run_id, source_file, file_sha256, created_at,
               total_records, error_records, error_rate_pct,
               avg_cycle_time, total_defects
        FROM ingestion_runs
        ORDER BY created_at DESC
        LIMIT 1
        """
    ).fetchone()
    if run is None:
        raise HTTPException(status_code=404, detail="No ingestion runs found")
    return run


# ------- Endpoints ---------

@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/docs")


@app.get("/health")
def health() -> dict[str, str]:
    """¿La API y la base responden?"""
    conn = get_connection(DEFAULT_DB)
    try:
        conn.execute("SELECT 1").fetchone()
    finally:
        conn.close()
    return {"status": "ok", "db": str(DEFAULT_DB)}


@app.get("/runs/latest")
def get_latest_run() -> dict[str, Any]:
    """Resumen de la última carga."""
    conn = get_connection(DEFAULT_DB)
    try:
        run = dict(find_latest_run(conn))
    finally:
        conn.close()
    # Solo el nombre del archivo, sin la ruta completa.
    run["source_file"] = Path(run["source_file"]).name
    return run


@app.get("/metrics")
def get_metrics(run_id: str | None = Query(default=None)) -> dict[str, Any]:
    """Las cinco métricas. Es lo que consulta la página."""
    conn = get_connection(DEFAULT_DB)
    try:
        if run_id is None:
            run_id = find_latest_run(conn)["run_id"]
        metrics = compute_run_metrics(conn, run_id)
    finally:
        conn.close()

    if metrics["total_records"] == 0:
        raise HTTPException(status_code=404, detail="Run not found")
    return metrics


@app.get("/records")
def list_records(
    run_id: str | None = Query(default=None),
    has_error: int | None = Query(default=None, ge=0, le=1),
    machine_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Filas limpias, por páginas: limit = cuántas, offset = cuántas saltar."""
    conn = get_connection(DEFAULT_DB)
    try:
        if run_id is None:
            run_id = find_latest_run(conn)["run_id"]

        # Se arma el WHERE según los filtros que lleguen.
        # Los valores van aparte para evitar inyección SQL.
        where = "run_id = ?"
        params: list[Any] = [run_id]
        if has_error is not None:
            where += " AND has_error = ?"
            params.append(has_error)
        if machine_id is not None:
            where += " AND machine_id = ?"
            params.append(machine_id)

        total = conn.execute(
            f"SELECT COUNT(*) FROM clean_records WHERE {where}", params
        ).fetchone()[0]

        rows = conn.execute(
            f"""
            SELECT id, run_id, row_number, timestamp_raw, machine_id, product_id,
                   cycle_time, production_status, defect_count, temperature,
                   has_error, error_reasons_json
            FROM clean_records
            WHERE {where}
            ORDER BY row_number ASC
            LIMIT ? OFFSET ?
            """,
            params + [limit, offset],
        ).fetchall()
    finally:
        conn.close()

    return {
        "run_id": run_id,
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [dict(row) for row in rows],
    }


@app.post("/ingest")
def post_ingest(file: UploadFile = File(...)) -> dict[str, Any]:
    """Recibe un CSV y lo procesa. Desactivado en la versión pública."""
    if os.getenv("ENABLE_INGEST", "1") == "0":
        raise HTTPException(status_code=403, detail="Ingest is disabled on this deployment")
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are supported")

    # Se guarda en un archivo temporal, se procesa y se borra.
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as temp_file:
        shutil.copyfileobj(file.file, temp_file)
        temp_path = Path(temp_file.name)

    try:
        metrics = ingest_csv(temp_path, DEFAULT_DB, DEFAULT_OUTPUT_JSON)
    finally:
        temp_path.unlink(missing_ok=True)

    return {"status": "ok", "metrics": metrics}
