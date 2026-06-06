# Bloque 01 — Ingesta y Validación de Datos

## Objetivo

Construir un pipeline reproducible que tome la nube de puntos LiDAR cruda y las etiquetas de campo provistas por INTA, y genere artefactos intermedios limpios y reportes de validación confiables para las etapas posteriores de feature engineering y modelado.

---

## 1. Origen y contexto de los datos

El primer set de trabajo fue compartido por Martín Mosciaro el 13/04/2026 vía Google Drive para pruebas preliminares. Corresponde a un vuelo LiDAR de bosque nativo en Yungas (Jujuy), ya clasificado y con correcciones aplicadas.

**Planificación de datos futuros informada al inicio del bloque:**
- ~300 árboles adicionales para fin de abril
- ~300 árboles más previstos para mayo
- nueva campaña de campo posible para validación posterior

### Archivos recibidos

| Archivo | Tipo | Descripción |
|---|---|---|
| `IA LIDAR Data 001.las` | Nube de puntos | LiDAR clasificado, ~40 ha, ~131M puntos |
| `Copa.shp` | Polígonos | 47 copas de árboles medidas a campo |
| `Arboles.shp` | Puntos | 48 árboles con atributos de campo (`Arbol`, `Especie`, `Perimetro`, `Altura`, `Calidad`) |
| `chm.tif` | Raster | Modelo de altura de copas |
| `dtm.tif` | Raster | Modelo digital de terreno |

**CRS:** EPSG:5346 — POSGAR 2007 / Argentina Zona 4

### Distribución de especies en `Arboles.shp`

| Especie | N |
|---|---|
| SCLO | 24 |
| CAPA | 14 |
| ASQU | 6 |
| ANCO | 3 |
| HAIM | 1 |
| **Total** | **48** |

---

## 2. Hallazgos y discrepancias del dataset

Durante la incorporación del dataset se identificaron cuatro cuestiones relevantes para el diseño del pipeline.

### 2.1 CRS inicial incorrecto en configuración

El archivo `params.yaml` heredado tenía `ingest.crs_target: EPSG:9266` (Argentina Zona 6). La nube de puntos y los shapefiles reales están en EPSG:5346 (Zona 4), por lo que se corrigió la configuración antes de cualquier validación espacial.

### 2.2 Columnas de ID inconsistentes entre shapefiles

`Copa.shp` identifica árboles con la columna `id`, mientras que `Arboles.shp` usa `Arbol`. Esto obligó a desacoplar la lógica de reconciliación de IDs y a introducir una resolución explícita de columnas en el pipeline de consistencia.

### 2.3 Un árbol sin copa asociada

La reconciliación actual detecta 47 IDs coincidentes y 1 registro presente en `Arboles.shp` sin polígono correspondiente en `Copa.shp` (`arboles_only_ids = ["48"]`). Este caso no bloquea el pipeline, pero sí deja el dataset en `WARNING` a nivel global.

La inspección puntual del árbol 48 mostró además que, en la versión actual del shapefile, el registro existe en `Arboles.shp` pero su geometría está nula. Esto explica por qué no puede derivarse contexto espacial o LiDAR local a partir de ese registro sin una corrección en origen.

### 2.4 El campo `Altura` no representa altura total de árbol

La comparación inicial entre métricas LiDAR por copa y `Arboles.Altura` producía diferencias sistemáticas. La aclaración de INTA confirmó que `Altura` mide la **altura del fuste** (tronco hasta la primera ramificación), no la altura total del árbol.

Consecuencias metodológicas:
- `relative_height_m` y `height_diff` se conservan como datos informativos
- no existe validación activa de height mismatch
- las validaciones efectivas del pipeline se concentran en IDs, presencia de puntos y densidad

---

## 3. Pipeline de ingesta y validación

El bloque está orquestado con DVC y se ejecuta desde `forest_lidar_pipeline/`:

```bash
uv run dvc repro
```

Flujo actual (patrón sentinel):

```text
tiling → eda → denoise → ingest_labels → consistency_check
```

Cada stage produce un JSON report como artefacto de salida DVC. Los directorios de tiles LAZ son efímeros: se generan durante la ejecución y se eliminan automáticamente (si `pipeline.cleanup_intermediate: true`) una vez que el stage siguiente los consume. Esto reduce el uso de disco sin afectar la reproducibilidad del pipeline.

### Paso 1 — Tiling (`tiling.py`)

**Problema:** el archivo LAS crudo es demasiado grande para procesarlo de forma monolítica.

**Solución:** dividir la nube en tiles regulares de 100 m × 100 m con 15 m de overlap y guardar cada fragmento en `.laz` comprimido.

**Resultado observado:**
- ~131M puntos en el LAS original
- 54 tiles generados en `data/01_raw_tiles/`
- tamaño total aproximado de tiles: ~1.4 GB

**Salida DVC:** `data/06_reporting/tiling_report.json`

### Paso 2 — EDA espacial (`eda_spatial.py`)

**Objetivo:** caracterizar la calidad de los tiles antes del filtrado.

**Métricas calculadas:**
- densidad de puntos por tile
- distribución de alturas
- bounding box
- cobertura espacial y flags de calidad

**Resultado observado:**
- 54 tiles analizados
- 46 tiles pasando los controles del EDA
- salida en `data/06_reporting/eda_report.json`

### Paso 3 — Denoising (`denoise_data.py`)

Cada tile es procesado con un pipeline PDAL compuesto por:

1. `filters.outlier` (estadístico, `mean_k=8`, `multiplier=3.0`)
2. `filters.range` para clip de Z en `[-10, 100]`

La elección de `multiplier=3.0` se mantuvo deliberadamente conservadora para no eliminar retornos legítimos del dosel o sotobosque en un bosque estructuralmente irregular.

Una vez generados los tiles limpios en `data/03_interim/cleaned_tiles/`, el stage elimina los tiles crudos de `data/01_raw_tiles/` (si `pipeline.cleanup_intermediate: true`) para liberar espacio.

**Salida DVC:** `data/06_reporting/denoise_report.json`

### Paso 4 — Ingesta de etiquetas (`ingest_labels.py`)

**Objetivo:** validar coherencia global entre shapefiles y nube de puntos, y producir un resumen descriptivo de las etiquetas.

**Checks implementados:**
- validación de CRS de `Copa` y `Arboles`
- comparación contra el CRS esperado de configuración
- verificación de overlap espacial global por bounding box con el LAS
- estadísticas descriptivas de polígonos, árboles y especies

**Salidas actuales:**
- `status = "OK"`
- 47 polígonos de copa
- 48 árboles con overlap espacial global válido
- reporte en `data/06_reporting/label_ingestion_report.json`

### Paso 5 — Control de consistencia (`consistency_check.py`)

**Objetivo:** verificar la consistencia copa por copa entre geometrías de campo y nube LiDAR ya depurada.

**Validaciones activas:**

| Check | Qué detecta | Impacto |
|---|---|---|
| **ID reconciliation** | IDs huérfanos entre `Copa` y `Arboles` | afecta `status.dataset.overall` |
| **Empty crown** | corona con 0 puntos LiDAR dentro del polígono | `ERROR` por árbol |
| **Low point count** | puntos dentro de copa < `min_points_per_crown` | `WARNING` por árbol |
| **Low density** | densidad < `min_density_per_crown` | `WARNING` por árbol |

**Datos informativos no flaggeados:**
- `relative_height_m`
- `labeled_height`
- `height_diff`

**Estrategia técnica:**
- `STRtree` para consultas espaciales eficientes
- `contains_xy()` vectorizado para point-in-polygon
- procesamiento chunk a chunk (500K puntos) para controlar memoria

**Thresholds activos (`params.yaml`):**

```yaml
consistency:
  min_points_per_crown: 50
  min_density_per_crown: 10.0
```

---

## 4. Decisiones técnicas clave

### Z ya está normalizado sobre terreno

La nube entregada trabaja con altura sobre terreno (HAG). En términos prácticos, esto hace que `z_p95` sea interpretable como una medida directa de altura del árbol y simplifica etapas posteriores de feature engineering.

### Los datos crudos son inmutables

La estructura de carpetas y el pipeline se diseñaron para que cada etapa escriba en su propio directorio de salida. El LAS original y los shapefiles de entrada no se modifican.

### La validación global y la validación por copa son dos problemas distintos

`ingest_labels.py` resuelve coherencia global de archivos (CRS, overlap, estadísticas). `consistency_check.py` resuelve validación local por copa. Separar ambas etapas evitó mezclar checks baratos y globales con checks costosos y geométricamente precisos.

### La discrepancia de altura se documenta, no se trata como error

Después de la aclaración de INTA, la altura LiDAR y la altura de fuste dejaron de ser comparables como criterio de validación automática. Esto simplificó el pipeline y eliminó warnings espurios.

---

## 5. Resultados actuales del bloque

Con la versión actual de `main`, el estado del bloque de ingesta es:

| Métrica | Valor |
|---|---|
| LAS crudo | ~131M puntos |
| Tiles generados | 54 |
| Tiles aprobando EDA | 46 / 54 |
| Polígonos de copa | 47 |
| Árboles en shapefile de campo | 48 |
| IDs reconciliados | 47 |
| `copa_only_ids` | 0 |
| `arboles_only_ids` | 1 (`"48"`) |
| Copas vacías | 0 |
| Copas con low point count | 0 |
| Copas con low density | 0 |
| Status por árbol | 100% `OK` |
| Status dataset | `WARNING` por 1 árbol huérfano |

Interpretación:
- la calidad copa-LiDAR de las 47 copas evaluables es buena
- el único warning global remanente es una discrepancia de etiquetado/geométrica en el registro 48

---

## 6. Preguntas y límites abiertos

- ¿Qué patrón espacial comparten los 8 tiles que no pasan el EDA?
- ¿El registro 48 será corregido o reemplazado en futuras entregas del shapefile?
- ¿La llegada de nuevas tandas de datos de campo requerirá recalibrar thresholds de consistencia o solo ampliar el universo etiquetado?

---

## 7. Tickets relacionados

| Ticket | Nombre | Estado |
|---|---|---|
| [86adb56we](https://app.clickup.com/t/86adb56we) | Script de ingesta y validación LiDAR (HU1) | ✅ Closed |
| [86adb56wn](https://app.clickup.com/t/86adb56wn) | Controles de consistencia etiquetas-LiDAR (HU1) | ✅ Implementado y mergeado |
| [86adb56xe](https://app.clickup.com/t/86adb56xe) | Redacción: metodología (ingesta de datos) | 🔄 In progress |

---

## 8. Referencias de código

| Módulo | Ruta |
|---|---|
| Tiling | [steps/01_ingestion/tiling.py](../../forest_lidar_pipeline/steps/01_ingestion/tiling.py) |
| EDA espacial | [steps/01_ingestion/eda_spatial.py](../../forest_lidar_pipeline/steps/01_ingestion/eda_spatial.py) |
| Denoising | [steps/01_ingestion/denoise_data.py](../../forest_lidar_pipeline/steps/01_ingestion/denoise_data.py) |
| Ingesta etiquetas | [steps/01_ingestion/ingest_labels.py](../../forest_lidar_pipeline/steps/01_ingestion/ingest_labels.py) |
| Consistencia | [steps/01_ingestion/consistency_check.py](../../forest_lidar_pipeline/steps/01_ingestion/consistency_check.py) |
| Pipeline DVC | [forest_lidar_pipeline/dvc.yaml](../../forest_lidar_pipeline/dvc.yaml) |
| Parámetros | [forest_lidar_pipeline/params.yaml](../../forest_lidar_pipeline/params.yaml) |
| Tests | [tests/test_ingestion/](../../forest_lidar_pipeline/tests/test_ingestion/) |

---

## 9. Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---|---|---|
| Tile size | 50x50 m, 200x200 m | 100x100 m balancea memoria y paralelismo |
| Overlap | 0 m, 30 m | 15 m cubre mejor copas de borde sin sobredimensionar duplicados |
| Denoising | filtros más agresivos | riesgo de eliminar retornos válidos de dosel/sotobosque |

## 10. Lecciones aprendidas

1. El overlap es crítico para evitar árboles partidos y falsos negativos en bordes.
2. Validar CRS al inicio evita errores costosos de detectar en etapas tardías.
3. Tener reportes JSON por stage reduce significativamente el tiempo de diagnóstico.
