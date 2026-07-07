# Bloque 07 — Extracción de Features (HU5 + HU6)

> **Last Updated:** 2026-06-30
> **Purpose:** Documentación técnica de la extracción de variables estructurales (HU5) y espectrales RGB (HU6) por árbol individual a partir de nubes de puntos LiDAR segmentadas.

---

## Objetivo

A partir de los tiles segmentados (con `treeID` y `HeightAboveGround`) y el registro vectorial de árboles (`trees.gpkg`), calcular un conjunto de variables estructurales por árbol que alimenten los modelos de clasificación taxonómica (HU7/HU8).

---

## Etapas DVC

### HU5 — Estructurales

- `extract_features` → `data/04_features/tree_features.parquet` + `data/04_features/tree_features.csv` + `data/06_reporting/features_dictionary.yaml` + `data/06_reporting/features_qc_report.json`

Orden operativo:

1. Consume tiles deduplicados de `data/04_features/segmented_tiles_dedup/`
2. Consume registro vectorial `data/06_reporting/trees.gpkg`
3. Procesa cada tile por separado (paralelizable vía `n_jobs`)
4. Fusiona features por árbol con datos base del GPKG
5. Genera control de calidad y diccionario de variables

### HU6 — Espectrales RGB

- `integrate_rgb` → `data/04_features/tree_features_with_rgb.parquet` + `data/06_reporting/rgb_qc_report.json`

Orden operativo:

1. Lee features existentes de `tree_features.parquet`
2. Lee tiles deduplicados de `data/04_features/segmented_tiles_dedup/`
3. Por cada tile, extrae valores `red`/`green`/`blue` (16-bit nativos del LAS) y los agrupa por `treeID`
4. Calcula estadísticos RGB por árbol (media, desvío, percentiles, ratios)
5. Fusiona features RGB con tabla base y escribe Parquet + reporte QC

---

## Algoritmo — HU5 (Estructurales)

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
| `features.rgb.enable` | true | Activa/desactiva extracción RGB |
| `features.rgb.scale_8bit` | true | Normaliza 16-bit → 8-bit (÷256) |
| `features.rgb.brightness_threshold` | 0.5 | Umbral de brillo normalizado [0,1] para clasificar puntos como soleados vs sombreados |
| `features.rgb.percentiles` | [10, 25, 50, 75, 90, 95] | Percentiles RGB a calcular |

---

## Algoritmo — HU6 (Espectrales RGB)

**Módulo principal:** `steps/07_features/rgb_integration.py`
**Funciones de cómputo:** `steps/07_features/feature_computations.py` (`compute_rgb_stats()`)

### Fundamento

Cada punto LiDAR en el LAS crudo (point format 3) contiene valores `red`/`green`/`blue` en 16-bit (0–65535), capturados por el sensor durante el vuelo. La etapa `integrate_rgb` extrae estos valores por árbol y los normaliza a 8-bit (0–255) dividiendo por 256.

### Flujo de procesamiento

1. **Carga de features existentes** — Lee `tree_features.parquet` para obtener `treeID` y datos base.
2. **Lectura chunked de tiles LAZ** — Itera cada tile con `laspy.open()`, extrayendo `red`/`green`/`blue` y `treeID`.
3. **Agrupación por árbol** — Filtra puntos con `treeID != -1` (no ruido) y agrupa por ID.
4. **Cómputo de stats RGB** — Por árbol: media, desvío, mediana, percentiles (10/25/50/75/90/95), ratios R/G, R/B, G/B.
5. **Fusión con tabla estructural** — Merge con `tree_features.parquet` vía `treeID` (left join).
6. **Control de calidad** — Calcula tasa de NaN por columna; reporta stats por canal.
7. **Exportación** — Escribe `tree_features_with_rgb.parquet` (113 columnas) y `rgb_qc_report.json`.

### Funciones de cómputo

| Función | Features | Descripción |
|---|---|---|
| `compute_rgb_stats` | `mean_*`, `std_*`, `median_*`, `p10_*`–`p95_*`, `ratio_rg`, `ratio_rb`, `ratio_gb` | Estadísticos RGB 8-bit por árbol con scale_8bit y percentiles configurables |
| `compute_vegetation_indices` | `gli`, `vari`, `exg`, `exgr`, `ndi`, `tgi`, `rgbvi`, `veg` | Índices de vegetación visibles (GLI, VARI, ExG, ExGR, NDI, TGI, RGBVI, VEG) |
| `compute_normalized_rgb` | `r_norm`, `g_norm`, `b_norm`, `brightness`, `saturation_mean`, `saturation_std` | RGB normalizado e invariante a brillo |
| `compute_spectral_texture` | `skew_r/g/b`, `kurt_r/g/b`, `range_r/g/b`, `corr_rg/rb/gb` | Textura espectral intra-copa (asimetría, colas, rango, correlaciones entre canales) |
| `compute_apex_rgb` | `apex_r`, `apex_g`, `apex_b` | RGB en el punto más alto del árbol (ápice) |
| `compute_vertical_rgb` | `upper_r/g/b`, `lower_r/g/b`, `gradient_r/g/b` | RGB estratificado verticalmente (mitad superior/inferior de la copa) |
| `compute_sunlit_shaded` | `sunlit_fraction`, `sunlit_r/g/b_mean`, `shaded_r/g/b_mean` | Clasificación soleado/sombreado por brillo, RGB separado por clase |
| `compute_spectral_correlations` | `corr_hag_r/g/b`, `corr_intensity_r/g/b` | Correlaciones RGB-altura e RGB-intensidad |
| `compute_crown_base` | `crown_base_height`, `ground_fraction_under_crown` | Altura base de copa y fracción de suelo bajo la copa (usa classification dim) |
| `compute_scan_features` | `intensity_corrected_mean` | Intensidad corregida por ángulo de escaneo |

### Variables RGB (84 features total)

#### Base (30 features — Bloque 1)

| Variable | Descripción | Unidad |
|---|---|---|
| `mean_r`, `mean_g`, `mean_b` | Media del canal por árbol | 8-bit (0–255) |
| `std_r`, `std_g`, `std_b` | Desvío estándar intra-copa | 8-bit |
| `median_r`, `median_g`, `median_b` | Mediana del canal | 8-bit |
| `p10_r`–`p95_r`, `p10_g`–`p95_g`, `p10_b`–`p95_b` | Percentiles 10/25/50/75/90/95 por canal | 8-bit |
| `ratio_rg`, `ratio_rb`, `ratio_gb` | Ratios entre canales (R/G, R/B, G/B) | adimensional |

#### Índices de vegetación (8 features)

| Variable | Descripción | Fórmula |
|---|---|---|
| `gli` | Green Leaf Index | mean((2G-R-B)/(2G+R+B)) |
| `vari` | Visible Atmospherically Resistant Index | mean((G-R)/(G+R-B)) |
| `exg` | Excess Green | mean(2G-R-B) |
| `exgr` | Excess Green minus Excess Red | mean(ExG-(1.4R-G)) |
| `ndi` | Normalized Difference Index | mean((G-R)/(G+R)) |
| `tgi` | Triangular Greenness Index | mean(-0.5[(R-B)(R-G)-(R-B)(G-B)]) |
| `rgbvi` | RGB Vegetation Index | mean((G²-RB)/(G²+RB)) |
| `veg` | Vegetative Index | mean(G/(R^0.667·B^0.333)) |

#### RGB normalizado (6 features)

| Variable | Descripción | Unidad |
|---|---|---|
| `r_norm`, `g_norm`, `b_norm` | Reflectancia normalizada R/(R+G+B) | adimensional |
| `brightness` | Brillo medio (R+G+B)/3 | 8-bit |
| `saturation_mean`, `saturation_std` | Saturación media y desvío max(RGB)-min(RGB) | 8-bit |

#### Textura espectral (12 features)

| Variable | Descripción |
|---|---|
| `skew_r`, `skew_g`, `skew_b` | Asimetría de la distribución espectral por canal |
| `kurt_r`, `kurt_g`, `kurt_b` | Curtosis de la distribución espectral por canal |
| `range_r`, `range_g`, `range_b` | Rango (max-min) del canal dentro de la copa |
| `corr_rg`, `corr_rb`, `corr_gb` | Correlación de Pearson entre pares de canales |

#### RGB del ápice (3 features)

| Variable | Descripción |
|---|---|
| `apex_r`, `apex_g`, `apex_b` | Valor RGB en el punto más alto del árbol |

#### Estratificación vertical (9 features)

| Variable | Descripción |
|---|---|
| `upper_r`, `upper_g`, `upper_b` | Media del canal en la mitad superior de la copa |
| `lower_r`, `lower_g`, `lower_b` | Media del canal en la mitad inferior de la copa |
| `gradient_r`, `gradient_g`, `gradient_b` | Diferencia upper - lower (gradiente vertical) |

#### Soleado/sombreado (7 features)

| Variable | Descripción |
|---|---|
| `sunlit_fraction` | Fracción de puntos clasificados como soleados |
| `sunlit_r/g/b_mean` | Media del canal en puntos soleados |
| `shaded_r/g/b_mean` | Media del canal en puntos sombreados |

#### Correlaciones espectral-estructurales (6 features)

| Variable | Descripción |
|---|---|
| `corr_hag_r`, `corr_hag_g`, `corr_hag_b` | Correlación RGB-altura sobre el suelo |
| `corr_intensity_r`, `corr_intensity_g`, `corr_intensity_b` | Correlación RGB-intensidad LiDAR |

#### Base de copa (2 features)

| Variable | Descripción | Unidad |
|---|---|---|
| `crown_base_height` | Altura mínima de puntos vegetación (base de copa) | m |
| `ground_fraction_under_crown` | Fracción de puntos clase suelo bajo la copa | adimensional |

#### Ángulo de escaneo (1 feature)

| Variable | Descripción |
|---|---|
| `intensity_corrected_mean` | Intensidad media corregida por ángulo de escaneo |

### Pipeline RGB — preservación de datos

El LAS crudo tiene point format 3 con RGB nativo. El RGB se pierde en dos puntos del pipeline histórico:

- **tiling** (`steps/01_ingestion/tiling.py`): convertía format 3 → format 6 (sin RGB). Corregido: format 3 → format 7.
- **denoise** (`steps/01_ingestion/denoise_data.py`): PDAL sin `extra_dims: "all"` descartaba dimensiones extra. Corregido: agregado `"extra_dims": "all"`.

Tras la corrección, 2442/2442 árboles tienen features RGB válidas (tasa NaN = 0.12%, OK bajo el umbral de 2%).

---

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
- `missing_rate_pct_overall = 0.12`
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
- **Tests:** 69 tests unitarios (31 estructurales + 38 RGB extendido)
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
  - RGB stats: valores conocidos, vacío, punto único, todo cero
  - RGB _run_qc: todo válido, todo NaN, parcial, DF vacío
  - Índices de vegetación: vegetación (>0), suelo (<0), vacío, punto único
  - RGB normalizado: valores conocidos, vacío, punto único
  - Textura espectral: distribución conocida, color constante, vacío, pocos puntos
  - RGB ápice: conocido, vacío, punto único
  - RGB vertical: copa superior más brillante, vacío, punto único
  - Soleado/sombreado: todo brillante, todo oscuro, mixto, vacío
  - Correlaciones espectrales: perfecta, nula, vacía, punto único
  - Base de copa: mixto, todo suelo, toda vegetación, vacío
  - Scan features: valores conocidos, vacío, punto único

---

## Downstream: estudio de ablación HU6

El archivo `tree_features_with_rgb.parquet` (2442 árboles × 113 columnas) es consumido por el pipeline de ablación en `steps/08_model/`. Ver [metodología de ablación](../08_model/metodologia.md) para el análisis de contribución incremental de features RGB frente a features estructurales.

---

## Referencias

- Popescu, S. C., & Wynne, R. H. (2004). Seeing the trees in the forest: Using lidar and multispectral data fusion with local filtering and variable window size for estimating tree height. *Photogrammetric Engineering & Remote Sensing*, 70(5), 589–604.
- Meyer, F., & Beucher, S. (1990). Morphological segmentation. *Journal of Visual Communication and Image Representation*, 1(1), 21–46.
