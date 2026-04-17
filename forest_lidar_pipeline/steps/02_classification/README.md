# Bloque 02: Classification (HU2)

**Objetivo:** validar la clasificación de puntos provista por origen, remover ruido (clase 7) y producir una salida reproducible para los pasos posteriores de HU2.

---

## Quick Reference

| Step | Archivo | Input | Output | Cmd |
|------|---------|-------|--------|-----|
| **1. Classify Ground/Veg** | `classify_ground_vegetation.py` | `data/03_interim/cleaned_tiles/` + `data/06_reporting/consistency_report.json` | `data/04_features/classified_tiles/` + `data/06_reporting/classification_report.json` | `uv run python steps/02_classification/classify_ground_vegetation.py` |

---

## Step Detallado

### **Step 1: Classify Ground/Vegetation** (`classify_ground_vegetation.py`)

**Qué hace:**
1. Lee cada tile `.laz` limpio.
2. Calcula distribución de clases por tile.
3. Marca flags de calidad (`low_ground_fraction`, `unexpected_classes`, `empty_tile`).
4. Excluye puntos de ruido (clase 7) del output.
5. Genera un reporte consolidado en JSON.

**Esquema de clases usado en este dataset (INTA/proveedor):**
- Clase 2 = ground (suelo)
- Clase 0 = no clasificado/no-suelo (vegetación en contexto forestal)
- Clase 7 = low-point noise (se elimina del output)

**Importante:** en Sprint 3 no se hace reclasificación avanzada; se reutiliza la clase del proveedor y se valida su consistencia.

---

## Parámetros

Configuración en `params.yaml`:

```yaml
classification:
  ground_class: 2
  noise_class: 7
  min_ground_fraction: 0.05
  expected_classes: [0, 2, 7]
```

---

## Contrato De Salida

### 1) Tiles clasificados
- Path: `data/04_features/classified_tiles/`
- Formato: `.laz`
- Regla: contiene todos los puntos excepto clase 7.

### 2) Reporte JSON
- Path: `data/06_reporting/classification_report.json`
- Contiene:
  - `status.overall`: `OK`, `WARNING` o `ERROR`
  - `status.tiles`: conteo de tiles por estado
  - `summary`: totales globales (in/out, ground, non_ground, noise)
  - `classification_scheme`: decisión metodológica y definición de métricas
  - `per_tile`: resultado por tile con flags y conteos

Ejemplo resumido de estado global:

```json
{
  "status": {
    "overall": "WARNING",
    "tiles": { "total": 54, "ok": 51, "warning": 3, "error": 0 }
  }
}
```

---

## Ejecución

```bash
# Stage DVC de HU2
uv run dvc repro classify_ground_veg

# Script directo
uv run python steps/02_classification/classify_ground_vegetation.py
```

---

## Testing

Suite específica:

```bash
uv run pytest tests/test_classification/ -q
```

La suite cubre carga de params, clasificación por tile, generación de reporte y comportamiento de `main()` frente a errores.
