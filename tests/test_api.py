"""Pruebas de la API.

TestClient llama a la API sin tener que encender un servidor.
"""
from pathlib import Path

from fastapi.testclient import TestClient

import src.api as api_module


def create_test_client(monkeypatch, tmp_path: Path) -> TestClient:
    """Prepara la API con una base temporal para no tocar la real."""
    # monkeypatch cambia un valor solo mientras dura la prueba.
    monkeypatch.setattr(api_module, "DEFAULT_DB", tmp_path / "test_api.db")
    monkeypatch.setattr(api_module, "DEFAULT_OUTPUT_JSON", tmp_path / "results.json")
    return TestClient(api_module.app)


def test_health_and_empty_latest_run(monkeypatch, tmp_path: Path):
    """Con la base vacía: la API responde, pero no hay cargas."""
    client = create_test_client(monkeypatch, tmp_path)

    health = client.get("/health")
    latest = client.get("/runs/latest")

    assert health.status_code == 200          # 200 = todo bien
    assert health.json()["status"] == "ok"
    assert latest.status_code == 404          # 404 = no encontrado


def test_ingest_endpoint_idempotent_and_query_records(monkeypatch, tmp_path: Path):
    """Subir dos veces el mismo CSV y después consultar los datos."""
    client = create_test_client(monkeypatch, tmp_path)

    # La primera fila es correcta; la segunda tiene errores.
    csv_content = (
        b"Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature\n"
        b"2026-11-02 06:00:00,MC-001,PRD-001,50.0,Completed,0,42.0\n"
        b"2026-11-02 06:03:00,MC-002,PRD-001,-1.0,Rejected,-1,140.0\n"
    )
    files = {"file": ("sample.csv", csv_content, "text/csv")}

    # Subir dos veces
    first = client.post("/ingest", files=files)
    second = client.post("/ingest", files=files)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["metrics"]["total_records"] == 2
    assert second.json()["metrics"] == first.json()["metrics"]

    # La ultima carga tiene las 2 filas
    latest = client.get("/runs/latest")
    assert latest.status_code == 200
    assert latest.json()["total_records"] == 2

    # Al filtrar por error solo aparece 1
    errors = client.get("/records", params={"has_error": 1, "limit": 10})
    assert errors.status_code == 200
    assert errors.json()["total"] == 1


def test_ingest_rejects_non_csv(monkeypatch, tmp_path: Path):
    """Un archivo que no es .csv debe rechazarse."""
    client = create_test_client(monkeypatch, tmp_path)

    response = client.post("/ingest", files={"file": ("notes.txt", b"hello", "text/plain")})

    assert response.status_code == 400        # 400 = peticion incorrecta
