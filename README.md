# Manufacturing Data Intelligence — Technical Assessment

## Problem description

Una línea de manufactura genera registros operativos en CSV (`Timestamp`, `Machine ID`, `Product ID`, `Cycle Time`, `Production Status`, `Defect Count`, `Temperature`) con anomalías reales o sintéticas (valores faltantes, tiempos o defectos negativos, lecturas fuera de rango y rechazos).

El objetivo del proyecto es ingerir estos datos de forma repetible, validarlos, calcular las cinco métricas requeridas de producción y exponer los resultados mediante una salida estructurada y una API de consulta.

## Solution architecture

El proyecto está organizado como un pipeline modular de ETL con trazabilidad en SQLite y una capa REST delgada encima:

- **Ingesta (`src/main.py`):** lee el CSV, calcula su hash SHA-256 para derivar un `run_id` determinístico e idempotente (`run-<hash[:12]>`) y coordina la persistencia.
- **Validación y limpieza (`src/processing.py`):** normaliza tipos, conserva el payload crudo para auditoría y marca `has_error` junto con `error_reasons_json` por fila.
- **Persistencia (`src/db.py`):** SQLite con tres tablas:
  - `ingestion_runs`: resumen y métricas por corrida.
  - `raw_records`: copia original en JSON.
  - `clean_records`: registros validados e indexados.
- **Analítica (`src/analytics.py`):** calcula las métricas agregadas y exporta `output/results.json`.
- **API REST (`src/api.py`):** wrapper delgado de FastAPI sobre SQLite que reutiliza la lógica del ETL sin duplicar reglas.
- **Documentación técnica ([`docs/architecture.md`](docs/architecture.md)):** detalla el esquema, los trade-offs y los criterios de calidad de datos.

## Technologies used

| Área                       | Tecnología                                                        |
| -------------------------- | ----------------------------------------------------------------- |
| Lenguaje y entorno         | Python 3.12 (entorno Conda `bosch-tef`)                           |
| Almacenamiento             | SQLite (`sqlite3` de la librería estándar)                        |
| Procesamiento y utilidades | Librería estándar de Python (`csv`, `hashlib`, `json`, `pathlib`) |
| API REST                   | FastAPI, Uvicorn, `python-multipart`                              |
| Pruebas                    | `pytest`, `httpx` (`TestClient`)                                  |
| Control de versiones       | Git / GitHub                                                      |

## Installation instructions

1. Clonar el repositorio:

   ```powershell
   git clone https://github.com/Adrian15D/software-assessment-B.git
   cd software-assessment-B
   ```

2. Crear y activar el entorno Conda:

   ```powershell
   conda create -n bosch-tef python=3.12 -y
   conda activate bosch-tef
   ```

3. Instalar las dependencias:

   ```powershell
   pip install -r requirements.txt
   ```

## Run instructions

### 1. Ingesta idempotente por CLI

```powershell
python -m src.main ingest --input data\SampleData1.csv --db output\app.db --output output\results.json
```

Repetir el comando sobre el mismo archivo no duplica filas en `raw_records` ni en `clean_records`, ni crea una segunda corrida en `ingestion_runs`.

### 2. Levantar la API con FastAPI

```powershell
python -m uvicorn src.api:app --reload
```

La documentación interactiva queda disponible en <http://127.0.0.1:8000/docs>.

| Método | Endpoint       | Descripción                                                                                    |
| ------ | -------------- | ---------------------------------------------------------------------------------------------- |
| `GET`  | `/health`      | Estado del servicio y conectividad a SQLite.                                                   |
| `GET`  | `/runs/latest` | Última ejecución registrada y sus métricas.                                                    |
| `GET`  | `/metrics`     | Las cinco métricas, incluido el conteo por máquina. Usa la última corrida o `run_id`.          |
| `GET`  | `/records`     | Consulta paginada de `clean_records` (`run_id`, `has_error`, `machine_id`, `limit`, `offset`). |
| `POST` | `/ingest`      | Carga de un archivo `.csv` (`multipart/form-data`) con reuso de `ingest_csv`.                  |

Ejemplo de paginación en `/records` (`limit` máximo: 500). Se avanza sumando `limit` a `offset` hasta que `offset + limit >= total`:

```text
/records?limit=500&offset=0
/records?limit=500&offset=500
```

## Sample results

Referencia de la corrida `run-782801f53fa7` sobre `data/SampleData1.csv`:

| Métrica                  | Valor       |
| ------------------------ | ----------- |
| Total de registros       | 2500        |
| Tiempo de ciclo promedio | 57.8231     |
| Total de defectos        | 383         |
| Registros con error      | 184 (7.36%) |

El total de defectos excluye los registros con conteo negativo (`-1`); ver la justificación en [`docs/architecture.md`](docs/architecture.md).

**Conteo de producción por máquina:**

| Máquina | Registros |
| ------- | --------- |
| MC-001  | 312       |
| MC-002  | 313       |
| MC-003  | 313       |
| MC-004  | 313       |
| MC-005  | 310       |
| MC-006  | 312       |
| MC-007  | 312       |
| MC-008  | 313       |
| UNKNOWN | 2         |

## Tests performed

```powershell
python -m pytest -v
```

- **`tests/test_processing.py`:** validación de filas limpias y anómalas, cálculo de métricas en corridas vacías (sin división entre cero) e idempotencia del ETL.
- **`tests/test_api.py`:** healthcheck, respuesta 404 sin corridas previas, ingesta idempotente vía `POST /ingest`, filtros en `/records`, métricas en `/metrics` y rechazo 400 para archivos no `.csv` usando bases temporales.

## Known limitations

- **SQLite como motor único:** adecuado para lotes locales y evaluación, pero con menor concurrencia de escritura simultánea que PostgreSQL si se escala a múltiples workers en producción.
- **Sin autenticación ni rate limiting en la API:** pensado para demostración local/técnica; no debe exponerse tal cual a internet sin controles de acceso.
- **Acoplamiento de reglas de rechazo:** `Production Status == "Rejected"` se marca dentro de `has_error = 1`, por lo que separar el rechazo operativo de la corrupción de datos requiere ajustar `src/processing.py`.
- **Sin validación de encabezados:** un `.csv` con columnas distintas se acepta, todas sus filas quedan con error y pasa a ser la última corrida.
- **Subida síncrona en `POST /ingest`:** los archivos CSV muy grandes bloquearían la petición HTTP hasta terminar la validación y escritura.

## AI tools used and what you used each one for

- **Asistente de IA (gemini):** apoyo en el diseño de la estructura modular, redacción de borradores de pruebas (`pytest`), revisión de errores de ejecución (por ejemplo, `python-multipart` en FastAPI). Toda la lógica, resultados y pruebas fueron revisados y verificados en local antes de publicarse.
- **Asistente de IA (claude):** despliegue de la pagina y documentacion adicional.

## Public page

- Página: https://mdi-page-adrian15d.onrender.com
- API: https://mdi-api-adrian15d.onrender.com/docs
