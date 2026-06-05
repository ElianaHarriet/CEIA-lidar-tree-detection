# Bloque 02 — Clasificación Suelo/No-Suelo (HU2)

## Objetivo

Definir una etapa reproducible que deje la nube preparada para HU2 posterior, separando suelo/no-suelo con trazabilidad explícita y reporte auditable por tile.

---

## Contexto Y Decisión Metodológica

Luego del bloque de ingesta (HU1), los tiles limpios (`data/03_interim/cleaned_tiles/`) ya contienen clasificación de origen y puntos de ruido detectados en preprocesamiento.

Para Sprint 3 se decidió:
- **reutilizar clasificación del proveedor (INTA)**,
- **remover clase 7 (ruido)**,
- **no introducir reclasificación avanzada** en este ticket.

Esta decisión mantiene el alcance acotado y deja un contrato claro para etapas siguientes (DTM/DSM, normalización y controles de offset).

---

## Esquema De Clases En Este Dataset

- **Clase 2**: suelo (`ground`)
- **Clase 0**: no clasificado/no-suelo (`non-ground`, usado como vegetación en este contexto)
- **Clase 7**: ruido (`low-point noise`, se excluye de la salida)

Definición operativa del reporte:
- `n_non_ground` representa puntos de entrada que **no son** ni `ground` ni `noise`.

---

## Flujo Del Stage HU2

Stage DVC: `classify_ground_veg`

Input (sentinels):
- `data/06_reporting/denoise_report.json`
- `data/06_reporting/consistency_report.json`

Output:
- `data/06_reporting/classification_report.json` (sentinel para stages downstream)

Los tiles de salida (`data/04_features/classified_tiles/`) son efímeros: no son trackeados por DVC y son eliminados automáticamente una vez que `normalize_heights`, `generate_dtm` y `generate_dsm` terminan (stage `cleanup_classified`). Los tiles de entrada (`data/03_interim/cleaned_tiles/`) son eliminados por el propio stage `classify_ground_veg` al finalizar, controlado también por `pipeline.cleanup_intermediate`.

Validaciones por tile:
1. Clases esperadas (`expected_classes: [0, 2, 7]`)
2. Fracción mínima de suelo (`min_ground_fraction: 0.05`)
3. Tile vacío (`empty_tile`)

Estados posibles por tile y global:
- `OK`
- `WARNING`
- `ERROR`

---

## Resultado Observado En La Corrida De Referencia

Reporte global:
- 54 tiles procesados
- 51 `OK`
- 3 `WARNING`
- 0 `ERROR`

El `WARNING` global proviene de tiles de borde con `low_ground_fraction`; no implica fallo del stage ni clases inesperadas.

---

## Reproducibilidad

Comandos:

```bash
uv run dvc repro classify_ground_veg
uv run pytest tests/test_classification/ -q
uv run dvc status
```

Criterio de consistencia:
- pipeline en estado `Data and pipelines are up to date`
- reporte JSON disponible y coherente con parámetros

---

## Alcance Y Límites

Incluido en este bloque:
- validación de clases esperadas,
- exclusión de ruido clase 7,
- reporte consolidado reproducible.

Fuera de alcance (futuras etapas):
- reclasificación avanzada completa,
- modelado geométrico de copa,
- entrenamiento/evaluación de modelos.

---

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---|---|---|
| Clasificación | Reclasificar con CSF/SMRF | la clasificación del proveedor resultó suficiente para HU2 |
| Clase 7 (ruido) | Mantener en salida | introduce ruido para rasterización y segmentación |
| Política de warnings | Escalar todos a error | reduce robustez operativa en tiles de borde |

## Lecciones aprendidas

1. Reutilizar clasificación confiable acelera entrega sin degradar trazabilidad.
2. Separar `WARNING` de `ERROR` evita cortes innecesarios del pipeline.
3. El reporte por tile permite identificar patrones de borde y ajustar umbrales con evidencia.
