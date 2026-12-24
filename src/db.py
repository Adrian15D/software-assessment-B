import sqlite3
from pathlib import Path

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id TEXT PRIMARY KEY,
    source_file TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    total_records INTEGER NOT NULL,
    error_records INTEGER NOT NULL,
    error_rate_pct REAL NOT NULL,
    avg_cycle_time REAL,
    total_defects INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS raw_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES ingestion_runs(run_id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clean_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES ingestion_runs(run_id) ON DELETE CASCADE,
    row_number INTEGER NOT NULL,
    timestamp_raw TEXT,
    machine_id TEXT,
    product_id TEXT,
    cycle_time REAL,
    production_status TEXT,
    defect_count INTEGER,
    temperature REAL,
    has_error INTEGER NOT NULL,
    error_reasons_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_clean_run_machine ON clean_records(run_id, machine_id);
CREATE INDEX IF NOT EXISTS idx_clean_run_error ON clean_records(run_id, has_error);
"""

def get_connection(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    return conn