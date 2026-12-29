# Technical Assessment

Pipeline ETL idempotente en Python con almacenamiento en **SQLite**, capa de consulta REST delgada en **FastAPI** y pruebas automatizadas con **pytest**.

## Arquitectura resumida

1. **Ingesta (`src/main.py`):** Lee el CSV, calcula su hash **SHA-256** para generar un `run_id` determinístico e idempotente, valida cada fila y persiste el resultado en SQLite.
2. **Almacenamiento (`src/db.py`):** Separa trazabilidad cruda (`raw_records`), datos limpios con banderas de error (`clean_records`) y métricas por ejecución (`ingestion_runs`).
3. **Analítica (`src/analytics.py`):** Calcula las 5 métricas requeridas y exporta `output/results.json`.
4. **API REST (`src/api.py`):** Capa delgada de FastAPI sobre SQLite que reutiliza la lógica del ETL sin duplicarla.

## Requisitos y configuración

- **Entorno:** Python 3.12 (Miniconda recomendado)
- **Dependencias principales:** `fastapi`, `uvicorn`, `python-multipart`, `pytest`, `httpx`

```powershell
conda create -n bosch-tef python=3.12 -y
conda activate bosch-tef
pip install -r requirements.txt
```
