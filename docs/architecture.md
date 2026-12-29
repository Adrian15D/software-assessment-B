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
           └──► src/api.py (FastAPI delgado: /health, /runs/latest, /records, /ingest)
```
