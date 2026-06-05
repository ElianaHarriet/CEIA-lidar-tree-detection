# Rasterización: Generación de DTM y DSM

> **Last Updated:** 2026-06-05
> **Purpose:** Documentación técnica de la generación de modelos digitales de elevación (DTM/DSM) en el pipeline LiDAR.

**Nota:** este documento expande la sección de rasterización de [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md).

---

## Objetivo

Generar por tile dos superficies raster reproducibles que alimentan segmentación y control de calidad:

- **DTM (Digital Terrain Model):** terreno interpolado desde puntos de suelo (clase 2)
- **DSM (Digital Surface Model):** envolvente superior de la nube (máximos de Z)

Ambas capas se calculan a resolución de **2.0 m** y se escriben en GeoTIFF con CRS `EPSG:5346`.

---

## Etapas DVC

- `generate_dtm` -> `data/04_features/dtm/*.tif` + `data/06_reporting/dtm_report.json`
- `generate_dsm` -> `data/04_features/dsm/*.tif` + `data/06_reporting/dsm_report.json`
- `cleanup_classified` -> `data/06_reporting/cleanup_classified_report.json`

Orden operativo:

1. El pipeline consume tiles clasificados en `data/04_features/classified_tiles/`
2. Genera DTM y DSM por tile
3. Ejecuta limpieza de tiles intermedios clasificados

---

## DTM: algoritmo y criterios

**Módulo:** `steps/04_rasterization/generate_dtm.py`

### Lógica principal

1. Leer tile `.laz`
2. Filtrar puntos `classification == 2` (suelo)
3. Si no alcanza `min_ground_points_per_tile`, marcar `WARNING`
4. Construir grilla regular de 2.0 m
5. Interpolar con TIN (`LinearNDInterpolator`)
6. Completar celdas sin datos con `nodata_value = -9999.0`
7. Calcular cobertura y emitir `WARNING` si cae bajo umbral

### Parámetros relevantes

| Parámetro | Valor | Rol |
|---|---:|---|
| `rasterization.resolution_m` | 2.0 | resolución de salida |
| `rasterization.interpolation_method` | `tin` | interpolación DTM |
| `rasterization.min_ground_points_per_tile` | 10 | mínimo de puntos de suelo |
| `rasterization.min_coverage_warning_pct` | 50.0 | umbral de cobertura |
| `rasterization.nodata_value` | -9999.0 | valor nodata |

### Resultado de referencia

- `status.overall = WARNING`
- `tiles.ok = 52`, `tiles.warning = 2`, `tiles.error = 0`
- `tiles_with_dtm = 52`

Interpretación: los warnings están concentrados en bordes o zonas con suelo escaso, sin bloquear el resto del pipeline.

---

## DSM: algoritmo y criterios

**Módulo:** `steps/04_rasterization/generate_dsm.py`

### Lógica principal

1. Leer tile `.laz`
2. Asignar a cada celda la cota máxima (`max Z`) con binning vectorizado
3. Identificar celdas vacías (`NaN`)
4. Si `dsm_gap_fill = true`, completar huecos con TIN
5. Calcular cobertura y marcar `WARNING` si corresponde
6. Escribir GeoTIFF

### Racional metodológico

- **Max-Z** preserva ápices y borde de canopia mejor que media o mediana
- El **gap-fill** mejora continuidad raster para etapas aguas abajo
- Mantener misma resolución del DTM evita inconsistencias de remuestreo

### Parámetros relevantes

| Parámetro | Valor | Rol |
|---|---:|---|
| `rasterization.resolution_m` | 2.0 | resolución de salida |
| `rasterization.dsm_gap_fill` | `true` | completar huecos |
| `rasterization.dsm_min_points_per_tile` | 10 | mínimo de puntos por tile |
| `rasterization.min_coverage_warning_pct` | 50.0 | umbral de cobertura |

### Resultado de referencia

- `status.overall = OK`
- `tiles.ok = 54`, `tiles.warning = 0`, `tiles.error = 0`
- `tiles_with_dsm = 54`

---

## Contrato de salida

### `dtm_report.json`

Campos clave:

- `status.overall`, `status.tiles`
- `summary.total_ground_points`, `summary.tiles_with_dtm`
- `summary.interpolation_method`, `summary.resolution_m`
- `per_tile[].coverage_pct`, `per_tile[].flags`

### `dsm_report.json`

Campos clave:

- `status.overall`, `status.tiles`
- `summary.gap_fill`, `summary.tiles_with_dsm`
- `summary.total_points`, `summary.resolution_m`
- `per_tile[].dsm_min`, `per_tile[].dsm_max`, `per_tile[].coverage_pct`

### `cleanup_classified_report.json`

Campos clave:

- `cleanup_intermediate` (bool)
- `deleted_tiles` (cantidad eliminada)

---

## Validación

Checks recomendados tras corrida:

```bash
uv run dvc repro generate_dtm generate_dsm cleanup_classified
uv run dvc status
```

Criterios de aceptación:

- No hay `ERROR` en `dtm_report.json` ni `dsm_report.json`
- `resolution_m` consistente entre ambos reportes
- `cleanup_classified_report.json.deleted_tiles` coherente con cantidad de tiles clasificados

---

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---|---|---|
| DTM | IDW | suaviza en exceso micro-relieve y cambia forma local del terreno |
| DTM | Kriging | mayor complejidad de ajuste para el alcance actual |
| DSM | Mean-Z | subestima altura de canopia en celdas mixtas |
| Resolución | 1.0 m | mayor ruido y costo sin mejora clara en este dataset |
| Resolución | 5.0 m | pérdida de detalle para segmentación y métricas por árbol |

## Lecciones aprendidas

1. El control por cobertura por tile evita propagar artefactos de borde sin frenar toda la corrida.
2. Mantener resolución única para DTM y DSM reduce errores de alineación y de QA posterior.
3. El reporte de limpieza (`cleanup_classified_report.json`) es clave para trazabilidad de espacio en disco.

---

## Referencias

- [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md)
- [../reporting/outputs_reference.md](../reporting/outputs_reference.md)
- [../../forest_lidar_pipeline/steps/04_rasterization/generate_dtm.py](../../forest_lidar_pipeline/steps/04_rasterization/generate_dtm.py)
- [../../forest_lidar_pipeline/steps/04_rasterization/generate_dsm.py](../../forest_lidar_pipeline/steps/04_rasterization/generate_dsm.py)
- [../../forest_lidar_pipeline/steps/cleanup_classified.py](../../forest_lidar_pipeline/steps/cleanup_classified.py)
