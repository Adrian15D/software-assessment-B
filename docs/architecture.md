# Arquitectura y Decisiones de Diseño

## Flujo de datos

```text
CSV (SampleData1.csv)
   │
   ▼
src/main.py (SHA-256 -> run_id)
   │
   ├──► raw_records      (copia exacta en JSON para trazabilidad/auditoría)
   ├──► clean_records    (tipos normalizados, has_error, error_reasons_json)
   └──► ingestion_runs   (resumen y métricas por corrida)
           │
           ├──► output/results.json (artefacto estático)
           └──► src/api.py (FastAPI delgado: /health, /runs/latest, /metrics, /records, /ingest)
```

## Idempotencia por hash SHA-256

Cada archivo de entrada genera un `run_id` con los primeros 12 caracteres de su hash SHA-256 (`run-<hash[:12]>`). Antes de insertar, `ingest_csv` consulta `ingestion_runs`; si el `run_id` ya existe, devuelve las métricas persistidas sin duplicar registros en `raw_records` ni `clean_records`.

## Modelo de almacenamiento (SQLite)

Se eligió SQLite por ser embebido, transaccional y suficiente para el volumen actual (2,500 registros), manteniendo una migración sencilla a PostgreSQL si el volumen crece.

- **`ingestion_runs`:** una fila por archivo único ingestado (`run_id` PK, `source_file`, `file_sha256`, `created_at`, métricas agregadas).
- **`raw_records`:** payload original en JSON (`payload_json`) vinculado por `run_id` para auditoría.
- **`clean_records`:** registros tipados con `has_error` (`0`/`1`) y `error_reasons_json`, indexados por `(run_id, machine_id)` y `(run_id, has_error)`.

## Reglas de validación y criterios de negocio

Durante la validación (`src/processing.py`), una fila se marca con `has_error = 1` si cumple cualquiera de estas condiciones:

- `Timestamp` faltante o con formato inválido.
- `Machine ID` o `Product ID` vacíos/nulos.
- `Production Status` fuera de `{Completed, Downtime, Rejected}`.
- `Cycle Time` nulo o negativo (`< 0`). Los valores `0.0` en `Downtime` se conservan.
- `Defect Count` nulo, no entero o negativo (`< 0`).
- `Temperature` nula o fuera del rango `[-20.0, 120.0]`.
- `Production Status == "Rejected"`.

### Criterio sobre `total_defects` (`383` vs. `381` bruto)

La suma bruta de la columna `Defect Count` en `SampleData1.csv` es 381, pero el pipeline reporta 383 porque excluye dos registros anómalos con valor `-1` (filas en `MC-003`). Un conteo de defectos negativo no es físicamente válido, por lo que no debe restar defectos reales al indicador; ambos registros quedan marcados con `negative_defect_count` en `clean_records`.

### Criterio sobre `Production Status == "Rejected"`

Los registros con estado `Rejected` se incluyen en `has_error = 1` (produciendo `184` registros / `7.36%`). Si el área de negocio decide separar errores de calidad de datos (nulos, negativos, fuera de rango) de rechazos de producción, basta con retirar la condición `if status == "Rejected":` en `src/processing.py` sin alterar el esquema de SQLite.

## Trade-offs considerados

- **Sin pandas en el núcleo ETL:** se utilizó solo la librería estándar (`csv`, `sqlite3`, `hashlib`, `json`) para reducir dependencias, facilitar pruebas unitarias y mantener el código portable.
- **API delgada:** `src/api.py` no reimplementa reglas de limpieza ni cálculo de KPIs; delega en `src/main.py` y `src/analytics.py`.
