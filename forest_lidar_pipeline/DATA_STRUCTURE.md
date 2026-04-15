# Data Structure And Pipeline Artifacts

Este documento resume la estructura de carpetas del proyecto y el rol de cada directorio dentro del pipeline actual en `main`.

El proyecto usa:
- **DVC** para versionado de datos y orquestación de stages
- **uv** para gestión de dependencias y ejecución reproducible

---

## Directorios De Datos

### `data/01_raw/`

Contiene los archivos LiDAR originales (`.las` / `.laz`).

- fuente primaria del pipeline
- directorio inmutable
- no debe modificarse durante el procesamiento

### `data/01_raw_tiles/`

Contiene los tiles `.laz` generados por `tiling.py`.

- salida del stage `tiling`
- entrada para `eda` y `denoise`

### `data/02_external/`

Contiene capas externas provistas por INTA.

- `Copa/` → polígonos de copas
- `Arboles/` → puntos con atributos de campo

### `data/03_interim/`

Contiene artefactos intermedios del pipeline.

En el estado actual del proyecto, el subdirectorio relevante es:

- `cleaned_tiles/` → tiles LiDAR luego del denoising

### `data/04_features/`

Reservado para features derivados o tensores listos para entrenamiento.

Todavía no forma parte del bloque de ingesta cerrado en este ticket.

### `data/05_models/`

Reservado para checkpoints, configuraciones de entrenamiento y artefactos de modelado.

### `data/06_reporting/`

Contiene reportes JSON y otros artefactos de salida del pipeline.

Actualmente incluye, entre otros:
- `eda_report.json`
- `label_ingestion_report.json`
- `consistency_report.json`

---

## Estructura Del Pipeline Actual

El DAG actual definido en `dvc.yaml` es:

```text
tiling → eda → denoise → ingest_labels → consistency_check
```

Relación entre stages y carpetas:

| Stage | Lee de | Escribe en |
|---|---|---|
| `tiling` | `data/01_raw/` | `data/01_raw_tiles/` |
| `eda` | `data/01_raw_tiles/` | `data/06_reporting/eda_report.json` |
| `denoise` | `data/01_raw_tiles/` | `data/03_interim/cleaned_tiles/` |
| `ingest_labels` | `data/01_raw/`, `data/02_external/` | `data/06_reporting/label_ingestion_report.json` |
| `consistency_check` | `data/03_interim/cleaned_tiles/`, `data/02_external/` | `data/06_reporting/consistency_report.json` |

---

## Convenciones

- los datos crudos no se reescriben
- cada stage escribe en su propia salida
- los reportes viven en `data/06_reporting/`
- la configuración del pipeline vive en `params.yaml`
- la definición del DAG vive en `dvc.yaml`

---

## Referencias Relacionadas

- `README.md` → entrada general al repo y comandos frecuentes
- `steps/01_ingestion/README.md` → detalle técnico del bloque de ingesta
- `DVC_GUIDE.md` → guía rápida de uso de DVC en este proyecto