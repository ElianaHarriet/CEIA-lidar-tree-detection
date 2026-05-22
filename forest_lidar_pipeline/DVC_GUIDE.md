# Guía Rápida De DVC

## Qué rol cumple DVC en este proyecto

DVC se usa para dos cosas:

- definir y reproducir el pipeline en `dvc.yaml`
- mantener trazabilidad de salidas y dependencias mediante `dvc.lock`

En este repositorio:
- Git versiona código y metadatos
- DVC gestiona la reproducibilidad del flujo de datos
- `uv` se usa para ejecutar los comandos en el entorno correcto

---

## DAG Actual

El pipeline vigente tiene 17 stages (ver `dvc.yaml` para detalles completos):

```text
tiling
  └─ eda
       └─ denoise
            └─ ingest_labels
                 └─ consistency_check
                      └─ classify_ground_vegetation
                           └─ cleanup_classified
                                └─ check_ground_baseline
                                     └─ normalize_heights
                                          ├─ generate_dtm
                                          ├─ generate_dsm
                                          └─ param_sweep   ← Step 11a: optimiza hiperparáms
                                               └─ segment_trees  ← Step 11: segmentación
                                                    ├─ validate_segmentation  ← Step 12
                                                    └─ consolidate_global_ids  ← Step 13
                                                         └─ generate_tree_outputs  ← Step 14: GPKG + dedup borde
                                                              └─ clean_border_tiles  ← Step 15: sanea IDs en LAZ
```

Para visualizar el DAG en la terminal:

```bash
uv run dvc dag
# o con formato mermaid:
uv run dvc dag --mermaid
```

---

## Comandos Más Útiles

### Ver estado del pipeline

```bash
make status

# o directo:
uv run python -m dvc status
```

### Ver el DAG

```bash
make dag

# o directo:
uv run python -m dvc dag
```

### Reproducir todo

```bash
make repro

# o directo:
uv run python -m dvc repro
```

### Reproducir hasta un stage específico

```bash
uv run python -m dvc repro eda
uv run python -m dvc repro denoise
uv run python -m dvc repro ingest_labels
uv run python -m dvc repro consistency_check
uv run python -m dvc repro classify_ground_vegetation
uv run python -m dvc repro cleanup_classified
uv run python -m dvc repro check_ground_baseline
uv run python -m dvc repro normalize_heights
uv run python -m dvc repro generate_dtm
uv run python -m dvc repro generate_dsm
uv run python -m dvc repro param_sweep
uv run python -m dvc repro segment_trees
uv run python -m dvc repro validate_segmentation
uv run python -m dvc repro consolidate_global_ids
uv run python -m dvc repro generate_tree_outputs
uv run python -m dvc repro clean_border_tiles
```

Nota: reproducir un stage ejecuta también las dependencias necesarias si están desactualizadas.

---

## Atajos Del Makefile

El `Makefile` actual expone estos comandos prácticos:

- `make setup`
- `make status`
- `make tiling`
- `make eda`
- `make denoise`
- `make repro`
- `make dag`
- `make visualize`
- `make push`
- `make pull`

Para `ingest_labels` y `consistency_check`, hoy conviene invocar DVC directamente:

```bash
uv run python -m dvc repro ingest_labels
uv run python -m dvc repro consistency_check
```

---

## Flujo De Trabajo Recomendado

### 1. Modificar código o configuración

Ejemplos:
- `steps/01_ingestion/consistency_check.py`
- `params.yaml`
- `dvc.yaml`

### 2. Reproducir el stage afectado

```bash
uv run python -m dvc repro consistency_check
```

### 3. Verificar resultados

```bash
uv run python -m dvc status
uv run pytest tests/ -q
```

### 4. Commit

```bash
git add dvc.lock <archivos_modificados>
git commit -m "mensaje"
```

---

## Datos Remotos

### Subir artefactos al remoto

```bash
make push

# o directo:
uv run dvc push
```

### Descargar artefactos del remoto

```bash
make pull

# o directo:
uv run dvc pull
```

---

## Debugging

### Forzar re-ejecución

```bash
uv run python -m dvc repro --force consistency_check
```

### Ver qué se ejecutaría sin correrlo

```bash
uv run python -m dvc repro --dry
```

### Revisar cambios detectados por DVC

```bash
uv run python -m dvc status
```

---

## Referencias

- `dvc.yaml` → definición del pipeline
- `dvc.lock` → estado reproducible del DAG
- `README.md` → entrada general al repo
- `steps/01_ingestion/README.md` → detalle técnico del bloque de ingesta
