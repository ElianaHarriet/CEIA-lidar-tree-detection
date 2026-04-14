# Bloque 01 — Ingesta y Validación de Datos

## Objetivo

Construir un pipeline reproducible que tome los datos crudos (nube de puntos LiDAR + shapefiles de campo) y produzca tiles limpios con etiquetas validadas, listos para feature engineering.

---

## 1. Origen y contexto de los datos

El primer set de datos fue compartido por Martín el 13/04/2026 vía Google Drive para pruebas preliminares. Se trata de un vuelo LiDAR de aproximadamente **40 hectáreas de bosque nativo** (Yungas, Jujuy), clasificado y con correcciones aplicadas.

**Planificación de datos futuros (al 13/04/2026):**
- ~300 árboles disponibles para fin de abril
- ~300 árboles adicionales previstos para mayo
- Nueva recolección de datos de campo posible para validación

### Archivos recibidos

| Archivo | Tipo | Descripción |
|---|---|---|
| `IA LIDAR Data 001.las` | Nube de puntos | LiDAR clasificado, ~40 ha, 131M puntos, Z normalizado (HAG) |
| `Copa.shp` | Polígono | 47 copas de árboles medidos a campo. Columna ID: `id` |
| `Arboles.shp` | Punto | 48 árboles con atributos: especie, DAP (perímetro a la altura del pecho), Altura. Columna ID: `Arbol` |
| `chm.tif` | Raster | Modelo de altura de copas (CHM) derivado de la nube de puntos |
| `dtm.tif` | Raster | Modelo de elevación de terreno (DTM/MDT) |

**CRS:** EPSG:5346 — POSGAR 2007 / Argentina Zona 4

### Discrepancias detectadas en los datos

| Problema | Detalle | Resolución |
|---|---|---|
| **CRS incorrecto en params.yaml** | `crs_target` tenía EPSG:9266 (Zona 6) en lugar de Zona 4 | Corregido a EPSG:5346 |
| **Columnas de ID inconsistentes** | `Copa.shp` usa columna `id`, `Arboles.shp` usa `Arbol` | En esta rama la ingesta usa referencias explícitas de columnas. La reconciliación automática con helper `_copa_id_col()` está en `feat/hu1-consistency-checks` y será mergeada próximamente |
| **Árbol sin polígono de copa** | Arbol 48 (especie HAIM) existe en Arboles.shp pero no tiene copa en Copa.shp | Reportado como WARNING, no bloquea el pipeline |
| **Campo `Altura` ≠ altura total** | LiDAR da alturas de 10–21m por copa, `Altura` en shapefile da 2–8m | `Altura` mide el **fuste** (tronco hasta la primera ramificación). Confirmado por Martín Mosciaro (INTA) el 14/04/2026. No es un error de datos |

### Distribución de especies (Arboles.shp)

| Especie | N |
|---|---|
| SCLO | 24 |
| CAPA | 14 |
| ASQU | 6 |
| ANCO | 3 |
| HAIM | 1 |
| **Total** | **48** |

---

## 2. Pipeline

El pipeline está implementado con DVC (`dvc.yaml`) y se ejecuta como:

```bash
cd forest_lidar_pipeline
uv run dvc repro
```

Flujo completo: `tiling → eda → denoise → ingest_labels → consistency_check`

### Paso 1 — Tiling (`tiling.py`)

**Problema:** Los archivos `.las` crudos son demasiado grandes para procesarlos en memoria.

**Solución:** División en tiles regulares de tamaño configurable (`params.yaml: tiling.tile_size`). Cada tile se escribe como `.laz` comprimido.

**Configuración:** 100m × 100m con 15m de overlap.

**Resultado:** 131M puntos → 54 tiles (1.4 GB total) en `data/01_raw_tiles/`

---

### Paso 2 — EDA Espacial (`eda_spatial.py`)

**Objetivo:** Caracterizar la distribución espacial de los puntos antes de procesar.

**Métricas calculadas:** densidad por tile, distribución de Z, clases de puntos presentes, bounding box.

**Resultado:** 54 tiles generados, 46 pasando los controles de calidad del EDA. Reporte en `data/06_reporting/eda_report.json`.

---

### Paso 3 — Denoising (`denoise_data.py`)

**Pipeline PDAL aplicado a cada tile:**
1. `filters.outlier` — remoción estadística (`method: statistical`, `mean_k=8`, `multiplier=3.0`)
2. `filters.range` — clip de Z a `[-10, 100]` metros

**Decisión sobre `multiplier=3.0`:** Es un valor conservador: elimina puntos que están a más de 3 desviaciones estándar de sus vecinos, manteniendo la irregularidad vertical del dosel de bosque nativo. Un valor menor eliminaría retornos legítimos del sotobosque.

**Salida:** `data/03_interim/cleaned_tiles/`

---

### Paso 4 — Ingesta de Etiquetas (`ingest_labels.py`)

**Objetivo:** Validar la coherencia global entre shapefiles de campo y la nube de puntos, y generar el reporte de distribución de etiquetas.

**Checks implementados:**
- Validación de CRS (Copa + Arboles vs CRS del LAS)
- Verificación de overlap espacial a nivel de bounding-box global
- Estadísticas descriptivas: número de árboles, área total de copas, distribución de especies

**Método actual de validación espacial (esta rama):**
- Comparación de CRS entre shapefiles y nube LAS
- Verificación de intersección espacial global por bounding box
- En este paso no se ejecuta point-in-polygon sobre puntos LAS ni procesamiento por chunks

**Nota de integración próxima:**
La validación point-in-polygon con `shapely.STRtree` + `shapely.contains_xy()` y procesamiento por chunks está implementada en `consistency_check.py` en la rama `feat/hu1-consistency-checks` y será mergeada próximamente.

**Salida:** `data/06_reporting/label_ingestion_report.json`

---

### Paso 5 — Control de Consistencia (`consistency_check.py`)

**Objetivo:** Validar que cada copa individualmente tiene puntos LiDAR suficientes y que los atributos son coherentes con la nube real. El ticket anterior (ingest_labels) verificaba overlap global; este paso va copa por copa.

**Estado en esta rama:** etapa documentada pero aún no mergeada en `docs/methodology-ingestion`.  
**Implementación disponible:** rama `feat/hu1-consistency-checks` (merge próximo).

**Checks definidos (implementación en rama técnica):**

| Check | Qué detecta | Severidad |
|---|---|---|
| **Reconciliación de IDs** | Copa.id sin árbol correspondiente y vice-versa | WARNING |
| **Corona vacía** | Polígonos con 0 puntos LiDAR adentro | **ERROR** (bloquea pipeline) |
| **Densidad baja** | Densidad < `min_density_per_crown` pts/m² | WARNING |

**Check descartado — Height mismatch:**  
Se implementó originalmente una comparación entre `z_p95 - z_p05` (rango vertical LiDAR dentro de la copa) y `Arboles.Altura`. El check generaba 46/47 warnings porque `Altura` en el shapefile mide la **altura del fuste** (tronco, desde el suelo hasta la primera ramificación), no la altura total del árbol — confirmado por Martín Mosciaro (INTA) el 14/04/2026. El LiDAR mide el árbol completo incluyendo copa (10–21m), mientras que el fuste mide 2–8m. Los campos `relative_height_m` y `height_diff` se calculan y reportan como datos informativos pero no generan flags.

**Implementación técnica (rama `feat/hu1-consistency-checks`, merge próximo):**
- `shapely.STRtree` + bbox pre-filter + `contains_xy()` vectorizado
- Procesamiento chunk a chunk (500K puntos) para 54 tiles × 47 coronas
- Thresholds configurables en `params.yaml` sección `consistency`

**Salida esperada tras merge:** `data/06_reporting/consistency_report.json`

---

## 3. Decisiones técnicas clave

### Z ya está normalizado (HAG)
La nube de puntos entregada tiene Z como **altura sobre el terreno (Height Above Ground)**, no como elevación absoluta. Evidencia: `z_p05 ≈ 0` en todos los árboles — los retornos de suelo dentro de cada copa dan ~0m. Esto implica que `z_p95` es directamente la altura del árbol, lo que simplifica el feature engineering posterior.

### Columnas de ID inconsistentes entre shapefiles
`Copa.shp` usa columna `id` mientras que `Arboles.shp` usa columna `Arbol`. Detectado al ejecutar el pipeline con datos reales (`KeyError: 'Arbol'`).

En `docs/methodology-ingestion`, `ingest_labels.py` no incluye aún helper de reconciliación automática. La implementación con `_copa_id_col()` y validaciones por copa está en `feat/hu1-consistency-checks` y será mergeada próximamente.

### CRS inicial incorrecto en params.yaml
El archivo `params.yaml` heredado tenía `crs_target: EPSG:9266` (Argentina Zona 6). Los shapefiles y la nube de puntos están en EPSG:5346 (POSGAR 2007 / Argentina Zona 4, correspondiente a la coordenada geográfica de Jujuy). Corregido antes de cualquier procesamiento espacial.

---

## 4. Resultados

Nota: las métricas de copas/consistencia corresponden a la implementación de la rama `feat/hu1-consistency-checks` y se incorporarán a esta branch en el próximo merge.

| Métrica | Valor |
|---|---|
| Tamaño del LAS crudo | 131M puntos |
| Tiles generados | 54 (100m × 100m, 15m overlap) |
| Tamaño total tiles | ~1.4 GB |
| Tiles pasando control EDA | 46 / 54 |
| Copas con puntos LiDAR | 47 / 47 |
| Copas vacías | 0 |
| Densidad media por copa | 500–2000 pts/m² |
| Árboles huérfanos (sin copa) | 1 (Arbol 48, HAIM) |
| Tests | Último valor de referencia: 95 / 95 pasando (validar contra la salida real de la suite/CI) |
| Cobertura global | Último valor de referencia: 93% (validar contra el reporte real de cobertura/CI) |

---

## 5. Preguntas abiertas

- [x] ¿Qué mide exactamente el campo `Altura` en Arboles.shp? → **Altura del fuste** (tronco hasta primera ramificación). Confirmado por Martín Mosciaro (INTA) el 14/04/2026
- [ ] ¿El árbol 48 (HAIM) tendrá polígono de copa en los datasets futuros (~300 árboles, fin de abril)?
- [ ] ¿Los 8 tiles que no pasan el EDA tienen algún patrón espacial (borde del vuelo, zona de sombra)?

---

## 6. Sprint / tickets

| Ticket | Nombre | Estado |
|---|---|---|
| [86adb56we](https://app.clickup.com/t/86adb56we) | Script de ingesta y validación LiDAR (HU1) | ✅ Closed |
| [86adb56wn](https://app.clickup.com/t/86adb56wn) | Controles de consistencia etiquetas-LiDAR (HU1) | ⚠️ Blocked (altura pendiente) |
| [86adb56xe](https://app.clickup.com/t/86adb56xe) | Redacción: metodología (ingesta de datos) | 🔄 In progress |

---

## 7. Referencias de código

| Módulo | Ruta |
|---|---|
| Tiling | [steps/01_ingestion/tiling.py](../../forest_lidar_pipeline/steps/01_ingestion/tiling.py) |
| EDA espacial | [steps/01_ingestion/eda_spatial.py](../../forest_lidar_pipeline/steps/01_ingestion/eda_spatial.py) |
| Denoising | [steps/01_ingestion/denoise_data.py](../../forest_lidar_pipeline/steps/01_ingestion/denoise_data.py) |
| Ingesta etiquetas | [steps/01_ingestion/ingest_labels.py](../../forest_lidar_pipeline/steps/01_ingestion/ingest_labels.py) |
| Consistencia | [steps/01_ingestion/consistency_check.py](../../forest_lidar_pipeline/steps/01_ingestion/consistency_check.py) |
| DVC pipeline | [forest_lidar_pipeline/dvc.yaml](../../forest_lidar_pipeline/dvc.yaml) |
| Parámetros | [forest_lidar_pipeline/params.yaml](../../forest_lidar_pipeline/params.yaml) |
| Tests | [tests/test_ingestion/](../../forest_lidar_pipeline/tests/test_ingestion/) |
