from contextlib import asynccontextmanager
import os
from pathlib import Path
import shutil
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


@asynccontextmanager
async def lifespan(_: FastAPI):
    # En hosting con disco efímero la base se reconstruye en cada arranque.
    seed = os.getenv("SEED_CSV")
    if seed:
        ingest_csv(Path(seed), DEFAULT_DB, DEFAULT_OUTPUT_JSON)
    yield


app = FastAPI(
    title="Manufacturing Data Intelligence API",
    version="0.2.0",
    lifespan=lifespan,
)
# Solo lectura desde el navegador: la página pública consume los GET.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/docs")


@app.get("/health")
def health() -> dict[str, str]:
    conn = get_connection(DEFAULT_DB)
    try:
        conn.execute("SELECT 1").fetchone()
    finally:
        conn.close()
    return {"status": "ok", "db": str(DEFAULT_DB)}


@app.get("/runs/latest")
def get_latest_run() -> dict[str, Any]:
    conn = get_connection(DEFAULT_DB)
    try:
        row = conn.execute(
            """
            SELECT run_id, source_file, file_sha256, created_at,
                   total_records, error_records, error_rate_pct,
                   avg_cycle_time, total_defects
            FROM ingestion_runs
            ORDER BY created_at DESC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="No ingestion runs found")
        run = dict(row)
        run["source_file"] = Path(run["source_file"]).name
        return run
    finally:
        conn.close()


@app.get("/metrics")
def get_metrics(run_id: str | None = Query(default=None)) -> dict[str, Any]:
    if run_id is None:
        run_id = get_latest_run()["run_id"]
    conn = get_connection(DEFAULT_DB)
    try:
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
    conn = get_connection(DEFAULT_DB)
    try:
        target_run_id = run_id
        if target_run_id is None:
            latest = conn.execute(
                "SELECT run_id FROM ingestion_runs ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            if latest is None:
                raise HTTPException(status_code=404, detail="No ingestion runs found")
            target_run_id = latest["run_id"]

        filters = ["run_id = ?"]
        params: list[Any] = [target_run_id]

        if has_error is not None:
            filters.append("has_error = ?")
            params.append(has_error)
        if machine_id is not None:
            filters.append("machine_id = ?")
            params.append(machine_id)

        where_sql = " AND ".join(filters)

        total = conn.execute(
            f"SELECT COUNT(*) AS cnt FROM clean_records WHERE {where_sql}",
            params,
        ).fetchone()["cnt"]

        rows = conn.execute(
            f"""
            SELECT id, run_id, row_number, timestamp_raw, machine_id, product_id,
                   cycle_time, production_status, defect_count, temperature,
                   has_error, error_reasons_json
            FROM clean_records
            WHERE {where_sql}
            ORDER BY row_number ASC
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

        return {
            "run_id": target_run_id,
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [dict(r) for r in rows],
        }
    finally:
        conn.close()


@app.post("/ingest")
async def post_ingest(file: UploadFile = File(...)) -> dict[str, Any]:
    if os.getenv("ENABLE_INGEST", "1") == "0":
        raise HTTPException(status_code=403, detail="Ingest is disabled on this deployment")
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are supported")

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
            shutil.copyfileobj(file.file, tmp)
            tmp_path = Path(tmp.name)

        metrics = ingest_csv(tmp_path, DEFAULT_DB, DEFAULT_OUTPUT_JSON)
        conn = get_connection(DEFAULT_DB)
        try:
            computed = compute_run_metrics(conn, metrics["run_id"])
        finally:
            conn.close()
        return {"status": "ok", "metrics": computed}
    finally:
        await file.close()
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)