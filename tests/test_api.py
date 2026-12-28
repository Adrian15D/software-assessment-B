from pathlib import Path
from fastapi.testclient import TestClient

import src.api as api_module


def _setup_temp_db(monkeypatch, tmp_path: Path) -> Path:
    db_path = tmp_path / "test_api.db"
    out_json = tmp_path / "results.json"
    monkeypatch.setattr(api_module, "DEFAULT_DB", db_path)
    monkeypatch.setattr(api_module, "DEFAULT_OUTPUT_JSON", out_json)
    return db_path


def test_health_and_empty_latest_run(monkeypatch, tmp_path: Path):
    _setup_temp_db(monkeypatch, tmp_path)
    client = TestClient(api_module.app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    latest = client.get("/runs/latest")
    assert latest.status_code == 404


def test_ingest_endpoint_idempotent_and_query_records(monkeypatch, tmp_path: Path):
    _setup_temp_db(monkeypatch, tmp_path)
    client = TestClient(api_module.app)

    csv_content = (
        "Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature\n"
        "2026-11-02 06:00:00,MC-001,PRD-001,50.0,Completed,0,42.0\n"
        "2026-11-02 06:03:00,MC-002,PRD-001,-1.0,Rejected,-1,140.0\n"
    ).encode("utf-8")

    files = {"file": ("sample.csv", csv_content, "text/csv")}
    r1 = client.post("/ingest", files=files)
    assert r1.status_code == 200
    assert r1.json()["metrics"]["total_records"] == 2

    files_again = {"file": ("sample.csv", csv_content, "text/csv")}
    r2 = client.post("/ingest", files=files_again)
    assert r2.status_code == 200
    assert r2.json()["metrics"] == r1.json()["metrics"]

    latest = client.get("/runs/latest")
    assert latest.status_code == 200
    assert latest.json()["total_records"] == 2

    errors = client.get("/records", params={"has_error": 1, "limit": 10})
    assert errors.status_code == 200
    assert errors.json()["total"] == 1


def test_ingest_rejects_non_csv(monkeypatch, tmp_path: Path):
    _setup_temp_db(monkeypatch, tmp_path)
    client = TestClient(api_module.app)

    response = client.post(
        "/ingest",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400