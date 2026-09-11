# Documentation Consolidation Implementation Plan

> **Documento archivado - plan de trabajo de junio de 2026. Conservado por historial.**
>
> Plan histórico de consolidación de documentación. No forma parte de la entrega; se conserva por trazabilidad.

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Consolidar documentación del proyecto LiDAR para preparar escritura de tesis

**Architecture:** Actualizar docs/README.md con tabla de mapeo, crear guía de reportes JSON, documentar decisiones de diseño, y expandir metodologías existentes con secciones faltantes.

**Tech Stack:** Markdown, JSON schemas, Mermaid diagrams

---

## TODOs

- [ ] **task-1:** Actualizar docs/README.md con tabla de mapeo Pipeline-Steps-Data-Docs
- [ ] **task-2:** Revisar y ajustar docs/05_rasterization/metodología.md (agregar header, simplificar)
- [ ] **task-3:** Crear docs/reporting/outputs_reference.md con schemas de los 17 reportes JSON
- [ ] **task-4:** Crear docs/00_contexto/design_decisions.md con decisiones y justificaciones
- [ ] **task-5:** Agregar links a docs/README.md para nuevos documentos
- [ ] **task-6:** Ampliar metodologías con secciones Alternativas y Lecciones aprendidas

---

## Task 1: Actualizar docs/README.md con tabla de mapeo

**Files:**
- Modify: `docs/README.md`

**Step 1: Agregar tabla de mapeo Pipeline-Steps-Data-Docs**

Abrir `docs/README.md` y agregar después de la línea 18 (después de la tabla de indice actual):

```markdown
## Mapeo de Directorios

La numeración entre `steps/`, `data/` y `docs/` es histórica. Esta tabla clarifica la correspondencia:

| Stage | steps/ | data/ | docs/ | DVC Stages |
|-------|--------|-------|-------|------------|
| Ingesta | 01_ingestion | 01_raw, 01_raw_tiles, 03_interim | 01_ingestion | tiling, eda, denoise, ingest_labels, consistency_check |
| Clasificación | 02_classification | 04_features/classified_tiles | 02_classification | classify_ground_veg |
| Normalización | 03_normalization | 04_features/normalized_tiles | 03_preprocessing | check_ground_baseline, normalize_heights |
| Rasterización | 04_rasterization | 04_features/dtm, 04_features/dsm | 05_rasterization | generate_dtm, generate_dsm, cleanup_classified |
| Segmentación | 05_segmentation | 04_features/segmented_tiles, 06_reporting | 04_segmentation | segment_trees, validate_segmentation, consolidate_global_ids, generate_tree_outputs, clean_border_tiles |
| Site Summary | 06_site_summary | 06_reporting | 06_site_summary | generate_site_summary |

**Nota:** `data/` usa nombres funcionales (raw, interim, features, reporting) mientras que `steps/` y `docs/` usan numeracion secuencial.
```

**Step 2: Actualizar estado de 06_site_summary en la tabla de indice**

Buscar la linea que dice:
```markdown
|| [`04_segmentation/`](04_segmentation/) | segmentación individual de arboles (HU5)...
```

Y agregar despues:
```markdown
|| [`05_rasterization/`](05_rasterization/) | generación de DTM y DSM: algoritmos TIN y Max-Z binning, reportes por tesela | ✅ Completo |
|| [`06_site_summary/`](06_site_summary/) | resumen por sitio: conteo, densidad, cobertura de copas, exportación GeoJSON | ✅ Completo |
```

**Step 3: Actualizar sección Estado Actual**

Reemplazar la sección "Estado Actual" (lineas 40-51) con:

```markdown
## Estado Actual

La documentación consolidada cubre:

- **00_contexto:** origen del proyecto, stakeholders, decisiones de stack
- **01_ingestion:** incorporación del dataset, validaciones, pipeline DVC
- **02_classification:** clasificación suelo/no-suelo (HU2), reutilización de clasificación INTA
- **03_preprocessing:** normalización HAG (HU3), algoritmos y parámetros
- **04_segmentation:** VWF pixel-level + Watershed marker-controlled, F1=0,8163, 2442 árboles tras deduplicación
- **05_rasterization:** DTM (TIN interpolation) y DSM (Max-Z binning), resolución 2 m
- **06_site_summary:** tabla por sitio, densidad ~60 ind/ha, cobertura neta ~95%, exportacion GeoJSON

**Pendiente:** feature engineering (05_features), entrenamiento (06_model), evaluación final (07_evaluation)
```

**Step 4: Verificar que el archivo se guardo correctamente**

Abrir el archivo y verificar que las secciones estan en orden.

**Step 5: Commit**

```bash
git add docs/README.md
git commit -m "docs: add pipeline mapping table and update status in docs/README.md"
```

---

## Task 2: Revisar y ajustar docs/05_rasterization/metodología.md

**Files:**
- Modify: `docs/05_rasterization/metodología.md`

**Step 1: Verificar que el archivo existe**

El archivo fue creado previamente. Verificar su existencia en `docs/05_rasterization/metodología.md`.

**Step 2: Agregar header Last Updated**

Agregar al inicio del archivo, despues del titulo:

```markdown
# Rasterización: Generación de DTM y DSM

> **Last Updated:** 2026-06-05
> **Purpose:** Documentación técnica de la generación de modelos digitales de elevación (DTM/DSM) para el pipeline LiDAR.
```

**Step 3: Simplificar secciones redundantes**

El archivo actual tiene ~500 lineas. Reducir a ~250 lineas eliminando:
- Código duplicado (dejar solo pseudocódigo esencial)
- Secciones de "Mejoras Futuras" (no relevante para tesis)
- Anexos redundantes con params.yaml

**Step 4: Verificar consistencia con docs/03_preprocessing/metodología.md**

El archivo `docs/03_preprocessing/metodología.md` ya documenta DTM/DSM brevemente. Agregar cross-reference:

```markdown
**Nota:** Este documento expande la sección de rasterización de [03_preprocessing/metodología.md](../03_preprocessing/metodología.md).
```

**Step 5: Commit**

```bash
git add docs/05_rasterization/metodología.md
git commit -m "docs: add rasterization methodology with DTM/DSM algorithms"
```

---

## Task 3: Crear guía de reportes JSON

**Files:**
- Create: `docs/reporting/outputs_reference.md`

**Step 1: Crear directorio**

```bash
mkdir -p docs/reporting
```

**Step 2: Crear archivo con header**

Crear `docs/reporting/outputs_reference.md`:

```markdown
# Guía de Reportes del Pipeline

> **Last Updated:** 2026-06-05
> **Purpose:** Referencia completa de todos los archivos JSON generados por el pipeline, con esquemas e interpretación.

Este documento describe los 17 reportes JSON y 3 archivos de datos generados en `data/06_reporting/`.

---

## Índice de Reportes

| Reporte | Stage | Propósito |
|---------|-------|-----------|
| tiling_report.json | tiling | Resultado del tiling del LAS masivo |
| eda_report.json | eda | Estadísticas de densidad y alturas |
| denoise_report.json | denoise | Puntos filtrados por outliers |
| label_ingestion_report.json | ingest_labels | Validación de shapefiles |
| consistency_report.json | consistency_check | Controles por copa |
| classification_report.json | classify_ground_veg | Distribución de clases |
| ground_baseline_report.json | check_ground_baseline | Auditoría baseline de suelo |
| normalization_report.json | normalize_heights | HAG por tile |
| dtm_report.json | generate_dtm | Cobertura DTM |
| dsm_report.json | generate_dsm | Cobertura DSM |
| cleanup_classified_report.json | cleanup_classified | Tiles eliminados |
| segmentation_report.json | segment_trees | Árboles detectados (obsoleto) |
| segmentation_watershed_report.json | segment_trees | Árboles detectados (vigente) |
| segmentation_validation_report.json | validate_segmentation | Métricas F1/recall/precisión |
| global_ids_report.json | consolidate_global_ids | Verificación de ID únicos |
| tree_outputs_report.json | generate_tree_outputs | Estadísticas por árbol |
| site_summary_report.json | generate_site_summary | Resumen consolidado |

**Archivos de datos:**
| Archivo | Formato | Propósito |
|---------|---------|-----------|
| site_summary_table.csv | CSV | Tabla resumen por tile |
| site_summary_tiles.geojson | GeoJSON | Geometrías de teselas con métricas |
| trees.gpkg | GeoPackage | Capas apices y crowns |

---
```

**Step 3: Documentar cada reporte con esquema**

Agregar sección para cada reporte. Ejemplo para `tiling_report.json`:

```markdown
## tiling_report.json

**Stage:** tiling
**Generado por:** `steps/01_ingestion/tiling.py`

### Schema

```json
{
  "files_processed": 1,
  "total_tiles": 54,
  "output_dir": "data/01_raw_tiles"
}
```

### Campos

| Campo | Tipo | Descripcion |
|-------|------|-------------|
| files_processed | int | Archivos LAS de entrada procesados |
| total_tiles | int | Teselas LAZ generadas (100x100 m) |
| output_dir | string | Directorio de salida |

### Interpretacion

- `total_tiles=54` indica que el LAS original se dividió en 54 teselas espaciales
- Cada tile tiene 100x100m con 15 m de solape para evitar efectos de borde

---
```

**Step 4: Repetir para los 16 reportes restantes**

Documentar cada reporte siguiendo el mismo patron:
- denoise_report.json
- eda_report.json (ya documentado parcialmente en 01_ingestion)
- label_ingestion_report.json
- consistency_report.json
- classification_report.json
- ground_baseline_report.json
- normalization_report.json
- dtm_report.json
- dsm_report.json
- cleanup_classified_report.json
- segmentation_watershed_report.json
- segmentation_validation_report.json
- global_ids_report.json
- tree_outputs_report.json
- site_summary_report.json

**Step 5: Commit**

```bash
git add docs/reporting/outputs_reference.md
git commit -m "docs: add comprehensive JSON reports reference guide"
```

---

## Task 4: Crear documento de decisiones de diseño

**Files:**
- Create: `docs/00_contexto/design_decisions.md`

**Step 1: Crear archivo con header**

Crear `docs/00_contexto/design_decisions.md`:

```markdown
# Decisiones de Diseño

> **Last Updated:** 2026-06-05
> **Purpose:** Documentar las decisiones tecnicas clave del proyecto y sus justificaciones.

Este documento registra las decisiones de arquitectura y algoritmos tomadas durante el desarrollo, junto con las alternativas consideradas y descartadas.

---

## Índice

1. Stack Técnico
2. Procesamiento por teselas
3. Algoritmos de rasterización
4. Algoritmos de segmentación
5. Formato de salida

---

## 1. Stack técnico

### Decision: Python + DVC + uv

**Alternativas consideradas:**
- R + lidR + renv
- Python + Poetry + MLflow
- Python + Conda + DVC

**Elección:** Python + DVC + uv

**Justificación:**
1. **Integración ML:** PyTorch, scikit-learn tienen soporte nativo en Python
2. **Reproducibilidad:** DVC permite versionar datos y pipelines declarativamente
3. **Velocidad:** uv es 10-100x mas rapido que pip/poetry para resolver dependencias
4. **DagsHub:** Integración directa con DVC para tracking de experimentos

**Trade-offs:**
- lidR (R) tiene algoritmos de segmentación más maduros, pero menor integración con deep learning
- Poetry es más popular pero más lento y con peor manejo de dependencias nativas

---

## 2. Procesamiento por teselas

### Decision: Teselas de 100x100 m con 15 m de solape

**Alternativas consideradas:**
- Procesamiento monolítico (todo el LAS en memoria)
- Teselas de 50x50 m
- Teselas de 200x200 m

**Elección:** 100x100m con 15m overlap

**Justificación:**
1. **Memoria:** Una tesela de 100x100 m con ~4M puntos cabe en 16 GB de RAM
2. **Paralelismo:** 54 teselas permiten procesamiento paralelo
3. **Overlap:** 15 m cubre el diámetro máximo de copa esperado (~8 m), evitando árboles cortados

**Trade-offs:**
- Teselas más pequeñas = más sobrecarga de I/O
- Teselas más grandes = mayor uso de memoria
- Overlap genera duplicados que requieren deduplicación posterior

---

## 3. Algoritmos de rasterización

### Decisión DTM: TIN Interpolation (Delaunay)

**Alternativas consideradas:**
- IDW (Inverse Distance Weighting)
- Kriging
- Spline

**Elección:** TIN via scipy.interpolate.LinearNDInterpolator

**Justificación:**
1. **Precisión:** Respeta discontinuidades naturales del terreno
2. **Estándar:** Método más usado en literatura forestal
3. **Robustez:** Funciona bien con distribucion irregular de puntos

**Trade-offs:**
- IDW es más rápido pero suaviza excesivamente
- Kriging requiere ajuste de variograma (más complejo)

### Decisión DSM: Max-Z Binning + TIN Gap-Fill

**Alternativas consideradas:**
- Mean-Z binning
- IDW sobre todos los puntos
- TIN directo

**Elección:** Max-Z binning vectorizado + TIN gap-fill

**Justificación:**
1. **Captura ápices:** Max-Z preserva la altura máxima (crítico para CHM)
2. **Performance:** O(N) con np.maximum.at, muy rápido
3. **Cobertura:** Gap-fill asegura ráster continuo para segmentación

**Trade-offs:**
- Mean-Z subestima altura de árboles
- TIN directo es más lento y no necesario para DSM

---

## 4. Algoritmos de segmentación

### Decisión: VWF pixel-level + Watershed marker-controlled

**Alternativas consideradas:**
- LMF (Local Maximum Filter) tile-mean + KD-tree (v1)
- Li2012 (lidR)
- Dalponte2016 (lidR)

**Elección:** VWF pixel-level + NMS greedy + Watershed marker-controlled

**Justificación:**
1. **Mejora dramatica:** F1 pasó de 0,4762 (v1) a 0,8163 (v2)
2. **Adaptabilidad:** VWF ajusta ventana segun altura local
3. **Precisión de bordes:** Watershed respeta gradientes del CHM

**Trade-offs:**
- Más complejo que LMF simple
- Requiere ajuste de parámetros (window_size_a, window_size_b)
- Watershed puede sobresegmentar en dosel denso

### Parámetros finales (tras barrido):
```yaml
segmentation:
  chm_resolution: 0.5
  hmin: 2.0
  window_size_a: 3.0
  window_size_b: 0.75
  max_crown_radius: 4.0
```

---

## 5. Formato de salida

### Decisión: GeoPackage para árboles

**Alternativas consideradas:**
- Shapefile
- GeoJSON
- PostGIS

**Elección:** GeoPackage (trees.gpkg)

**Justificación:**
1. **Multicapa:** Permite apices y crowns en un solo archivo
2. **Sin límites:** Shapefile tiene límite de 2 GB y 10 caracteres en nombres
3. **Portable:** Archivo único, no requiere servidor
4. **Estándar OGC:** Soportado por QGIS, ArcGIS, Python

**Trade-offs:**
- GeoJSON es más legible pero menos eficiente para datos grandes
- PostGIS es más potente pero requiere infraestructura

---

## Referencias

- Decisiones de stack: ver `docs/00_contexto/metodología.md`
- Algoritmos de segmentación: ver `docs/04_segmentation/metodología.md`
- Parámetros de rasterización: ver `docs/05_rasterization/metodología.md`
```

**Step 2: Commit**

```bash
git add docs/00_contexto/design_decisions.md
git commit -m "docs: add design decisions document with rationale"
```

---

## Task 5: Agregar link a docs/README.md para nuevos documentos

**Files:**
- Modify: `docs/README.md`

**Step 1: Agregar links a nuevos documentos**

En la sección "Documentación de apoyo", agregar:

```markdown
## Documentación adicional

- [`00_contexto/design_decisions.md`](00_contexto/design_decisions.md) - Decisiones de diseño y justificaciones
- [`05_rasterization/metodología.md`](05_rasterization/metodología.md) - Generación de DTM y DSM
- [`reporting/outputs_reference.md`](reporting/outputs_reference.md) - Guía completa de reportes JSON
```

**Step 2: Commit**

```bash
git add docs/README.md
git commit -m "docs: add links to new documentation files"
```

---

## Task 6: Ampliar metodologías con secciones faltantes

**Files:**
- Modify: `docs/01_ingestion/metodología.md`
- Modify: `docs/02_classification/metodología.md`
- Modify: `docs/04_segmentation/metodología.md`
- Modify: `docs/06_site_summary/site_summary.md`

**Step 1: Agregar sección "Alternativas consideradas" a cada archivo**

Para cada archivo, agregar al final una sección:

```markdown
---

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---------|-------------|-------------------|
| [aspecto 1] | [alternativa] | [razon] |
| [aspecto 2] | [alternativa] | [razon] |

## Lecciones aprendidas

1. **[Lección 1]:** [Descripción]
2. **[Lección 2]:** [Descripción]
```

**Step 2: Contenido específico para 01_ingestion**

Agregar a `docs/01_ingestion/metodología.md`:

```markdown
---

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---------|-------------|-------------------|
| Tile size | 50x50m, 200x200m | 100x100m balancea memoria y paralelismo |
| Overlap | 0m, 30m | 15m cubre diámetro máximo de copa |
| Denoising | SOR (Statistical Outlier Removal) | Filtro Z simple es suficiente para este conjunto de datos |

## Lecciones aprendidas

1. **Solape es crítico:** Sin solape, los árboles en bordes quedan cortados y la deduplicación falla
2. **Validar CRS temprano:** Detectar desajuste de CRS en ingesta evita errores posteriores
3. **Reportes JSON:** Generar reportes en cada stage facilita depuración y trazabilidad
```

**Step 3: Contenido específico para 02_classification**

Agregar a `docs/02_classification/metodología.md`:

```markdown
---

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---------|-------------|-------------------|
| Clasificación | Reclasificar con CSF/SMRF | Clasificación INTA es confiable, evita trabajo redundante |
| Clase 7 (ruido) | Mantener | Eliminar mejora calidad de DTM/DSM |

## Lecciones aprendidas

1. **Reutilizar trabajo existente:** La clasificación del proveedor (INTA) es de alta calidad
2. **Auditar antes de procesar:** El reporte de clasificación detecta teselas problemáticas temprano
3. **WARNING != ERROR:** Teselas con low_ground_fraction pueden continuar si el resto del pipeline lo tolera
```

**Step 4: Contenido específico para 04_segmentation**

Agregar a `docs/04_segmentation/metodología.md`:

```markdown
---

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---------|-------------|-------------------|
| Detección de ápices | LMF tile-mean | VWF pixel-level mejora F1 de 0,48 a 0,82 |
| Delineación de copas | Voronoi, KD-tree | Watershed respeta gradientes del CHM |
| Resolución CHM | 0,25 m, 1,0 m | 0,5 m balancea detalle y ruido |

## Lecciones aprendidas

1. **Iterar rápido:** El sweep de hiperparámetros encontró mejores valores en 2 horas
2. **Validar contra campo:** Copa.shp permite calcular F1 real, no solo métricas internas
3. **Deduplicación es compleja:** Árboles en bordes requieren lógica especial (229 pares removidos)
4. **ID globales:** Consolidar IDs evita colisiones entre tiles
```

**Step 5: Contenido específico para 06_site_summary**

Agregar a `docs/06_site_summary/site_summary.md`:

```markdown
---

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---------|-------------|-------------------|
| Área del sitio | Desde bbox de trees.gpkg | Desde teselas LAZ es más preciso |
| Cobertura | Solo bruta | Neta (unión) es más representativa |
| Formato espacial | Shapefile | GeoJSON es más portable y legible |

## Lecciones aprendidas

1. **Cobertura bruta vs. neta:** La bruta puede exceder 100 % por superposición de copas
2. **Consistencia HU3-HU4:** Validar conteos entre stages detecta errores temprano
3. **GeoJSON por tesela:** Permite visualización espacial de métricas en QGIS
```

**Step 6: Commit**

```bash
git add docs/01_ingestion/metodología.md docs/02_classification/metodología.md docs/04_segmentation/metodología.md docs/06_site_summary/site_summary.md
git commit -m "docs: add alternatives and lessons learned to all metodología files"
```

---

## Summary

**Files Created:**
- `docs/reporting/outputs_reference.md` - Guía completa de 17 reportes JSON
- `docs/00_contexto/design_decisions.md` - Decisiones de diseño con justificaciones

**Files Modified:**
- `docs/README.md` - Tabla de mapeo, enlaces actualizados, estado actualizado
- `docs/05_rasterization/metodología.md` - Header y simplificacion
- `docs/01_ingestion/metodología.md` - Alternativas y lecciones
- `docs/02_classification/metodología.md` - Alternativas y lecciones
- `docs/04_segmentation/metodología.md` - Alternativas y lecciones
- `docs/06_site_summary/site_summary.md` - Alternativas y lecciones

**Commits:** 6 commits atomicos

**Estimated Time:** ~4 horas total
