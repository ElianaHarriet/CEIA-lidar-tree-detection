# Bloque 07 — Extracción de Features Estructurales (HU5)

> **Last Updated:** 2026-06-12
> **Purpose:** Documentación técnica de la extracción de variables estructurales por árbol individual a partir de nubes de puntos LiDAR segmentadas.

---

## Objetivo

A partir de los tiles segmentados (con `treeID` y `HeightAboveGround`) y el registro vectorial de árboles (`trees.gpkg`), calcular un conjunto de variables estructurales por árbol que alimenten los modelos de clasificación taxonómica (HU7/HU8).

---

## Etapa DVC

- `extract_features` → `data/04_features/tree_features.parquet` + `data/04_features/tree_features.csv` + `data/06_reporting/features_dictionary.yaml` + `data/06_reporting/features_qc_report.json`

Orden operativo:

1. Consume tiles deduplicados de `data/04_features/segmented_tiles_dedup/`
2. Consume registro vectorial `data/06_reporting/trees.gpkg`
3. Procesa cada tile por separado (paralelizable vía `n_jobs`)
4. Fusiona features por árbol con datos base del GPKG
5. Genera control de calidad y diccionario de variables

---

## Algoritmo

**Módulo principal:** `steps/07_features/extract_features.py`
**Funciones de cómputo:** `steps/07_features/feature_computations.py`

### Flujo de procesamiento

1. **Carga del registro de árboles** — Lee `trees.gpkg` (capas `apices` y `crowns`) para obtener `treeID`, `height_m`, `crown_area_m2`, `n_points`, geometría de copa.
2. **Lectura chunked de tiles LAZ** — Itera cada tile con `laspy.chunk_iterator()`, extrayendo `treeID`, `HeightAboveGround`, `intensity`, `return_number`, `number_of_returns`.
3. **Agrupación por árbol** — Filtra puntos con `treeID != -1` (no ruido) y agrupa por ID.
4. **Cómputo de features por árbol** — Ejecuta las funciones de `feature_computations.py` sobre los puntos de cada árbol.
5. **Fusión con GPKG** — Combina features calculados con datos base del registro vectorial.
6. **Control de calidad** — Calcula tasa de valores faltantes por feature y emite `WARNING` si supera 2 %.
7. **Exportación** — Escribe Parquet, CSV, diccionario YAML y reporte QC JSON.

### Funciones de cómputo

| Función | Features | Descripción |
|---|---|---|
| `compute_crown_volume_voxel` | `crown_volume_m3` | Volumen 3D de copa por voxelización de espacio ocupado (voxel 0.5 m) |
| `compute_height_percentiles` | `h_p10`, `h_p25`, `h_p50`, `h_p75`, `h_p90`, `h_p95` | Percentiles de la distribución de altura |
| `compute_vertical_stats` | `h_mean`, `h_std`, `h_skew`, `h_kurt`, `h_cv` | Estadísticos de distribución vertical |
| `compute_hw_ratio` | `hw_ratio` | Relación altura / sqrt(área de copa) — esbeltez |
| `compute_elongation` | `crown_elongation` | Relación de ejes PCA mayor/menor de proyección XY de copa |
| `compute_solidity` | `crown_solidity` | Área de copa / área convex hull de puntos — compacidad |
| `compute_intensity_stats` | `intensity_mean`, `intensity_std`, `intensity_cv` | Estadísticos de intensidad de retorno LiDAR |
| `compute_return_stats` | `return_penetration_ratio`, `mean_return_number` | Métricas de penetración de copa basadas en retornos múltiples |
| `compute_crown_asymmetry` | `crown_asymmetry` | Magnitud del 3er momento estandarizado (skew) en plano XY — asimetría horizontal |
| `compute_crown_eccentricity` | `crown_eccentricity` | Distancia normalizada centroide-ápex / radio equivalente — desplazamiento del ápex |

### Variables base (desde GPKG)

| Variable | Descripción | Unidad |
|---|---|---|
| `treeID` | Identificador único de árbol | integer |
| `height_m` | Altura máxima sobre el suelo (apex) | m |
| `crown_area_m2` | Área 2D convex hull de proyección de copa | m² |
| `n_points` | Total de puntos LiDAR asignados al árbol | integer |
| `point_density_2d` | Puntos por m² de área de copa | pts/m² |
| `point_density_3d` | Puntos por m³ de volumen de copa | pts/m³ |

---

## Parámetros

| Parámetro | Valor por defecto | Rol |
|---|---|---|
| `features.voxel_size_m` | 0.5 | Tamaño de voxel para volumen de copa (m) |
| `features.height_percentiles` | [10, 25, 50, 75, 90, 95] | Percentiles de altura a calcular |
| `features.min_points_per_tree` | 20 | Umbral mínimo de puntos por árbol (no elimina, solo informa) |
| `features.n_jobs` | 1 | Número de workers paralelos (1 = secuencial) |

---

## Diccionario de variables

El esquema completo se publica automáticamente en `data/06_reporting/features_dictionary.yaml` con 27 entradas. Cada entrada incluye:

- `description`: definición conceptual
- `unit`: unidad de medida
- `range`: rango esperado `[min, max]`
- `source`: `segmentation` (del GPKG) o `feature_extraction`
- `formula`: (opcional) fórmula de cálculo
- `params`: (opcional) parámetros usados

Ver referencia completa en `docs/reporting/outputs_reference.md` (Sección 19).

---

## Control de calidad

El reporte `features_qc_report.json` incluye:

- `status`: `"OK"` si missing rate global < 2 %, `"WARNING"` en caso contrario
- `n_trees_total`: total de árboles en el registro
- `n_trees_with_features`: árboles con features calculados
- `missing_rate_pct_overall`: porcentaje global de valores faltantes
- `feature_stats`: por feature: min, max, mean, median, std
- `params_used`: parámetros de la corrida

### Resultado de referencia

- `status = OK`
- `n_trees_total = 2442`, `n_trees_with_features = 2442`
- `missing_rate_pct_overall = 0.0`
- Tiempo de ejecución: ~3 min (54 tiles, n_jobs=1)

---

## Notas técnicas

### Voxelización para volumen de copa

Se optó por **voxel-based volume** en lugar de convex hull o alpha shape porque:

1. No requiere nuevas dependencias (solo numpy)
2. Es computacionalmente eficiente (ocupación en grilla regular)
3. Robusto ante distribuciones irregulares de puntos
4. Escala linealmente con el número de puntos

Limitación: el volumen es sensible al tamaño de voxel. Con `voxel_size_m = 0.5`, un árbol típico de 10 m de altura con copa de 5 m de ancho produce ~500–1000 voxeles ocupados.

### Solidity invariante

`crown_solidity = 1.0` para todos los árboles porque los polígonos de copa en `trees.gpkg` son **convex hulls** — el área del GPKG coincide con el área convex hull de los puntos. Este feature no es discriminativo en esta implementación pero se mantiene por compatibilidad con futuras versiones donde las copas puedan ser polígonos irregulares.

### Penetración de copa

`return_penetration_ratio` usa `return_number / number_of_returns` como proxy de densidad de follaje. Valores cercanos a 1.0 indican que la mayoría de los retornos son últimos retornos (poco follaje), mientras que valores más bajos indican múltiples retornos dentro de la copa (follaje denso).

### Asimetría horizontal de copa

`crown_asymmetry` = sqrt(skew_x² + skew_y²) cuantifica la asimetría de la distribución de puntos en el plano XY usando el tercer momento estandarizado (sesgo). Una copa perfectamente simétrica (e.g., distribución circular uniforme) produce asimetría ~0; copas con desplazamiento lateral de biomasa (por competencia asimétrica o iluminación direccional) producen valores > 0. Es invariante a rotación y escala.

### Excentricidad del ápex

`crown_eccentricity` = distancia(centroide XY, ápex) / radio_equivalente, donde radio_equivalente = sqrt(crown_area_m2 / π). Valores cercanos a 0 indican un ápex centrado; valores altos indican inclinación o competencia direccional.

---

## Tests

- **Archivo:** `tests/04_features/test_feature_computations.py`
- **Tests:** 31 tests unitarios
  - Volumen de copa: cilindro sintético (±15 %), cono (±20 %), árbol pequeño, vacío
  - Percentiles: valores conocidos en rango lineal
  - Estadísticos verticales: distribución normal, constante, vacío
  - HW ratio: árbol esbelto (5.0), achaparrado (1.0), inválido
  - Elongación: círculo (~1.0), elipse (~2.0), pocos puntos
  - Solidity: cuadrado (~1.0), pocos puntos
  - Intensidad: media/desvío/CV conocidos, vacío
  - Retornos: todos últimos retornos (1.0), vacío
  - Asimetría: nube simétrica (~0), asimétrica (> 0), pocos puntos, vacío, grilla simétrica
  - Excentricidad: centroide-ápex alineado (~0), desplazado (~1.0), pocos puntos, vacío

---

## Referencias

- Popescu, S. C., & Wynne, R. H. (2004). Seeing the trees in the forest: Using lidar and multispectral data fusion with local filtering and variable window size for estimating tree height. *Photogrammetric Engineering & Remote Sensing*, 70(5), 589–604.
- Meyer, F., & Beucher, S. (1990). Morphological segmentation. *Journal of Visual Communication and Image Representation*, 1(1), 21–46.
