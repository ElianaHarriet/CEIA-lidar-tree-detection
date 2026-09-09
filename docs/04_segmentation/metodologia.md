# Bloque 04: segmentación individual de árboles

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este bloque documenta la segmentación de árboles individuales que convierte la nube continua en unidades discretas asignables a especie. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR*. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. La evaluación se realiza con validación espacial dentro del sitio y con métricas como *macro-F1*, que corresponde al promedio no ponderado de la medida *F1* por clase.

A partir de las teselas normalizadas con altura sobre el suelo en `data/04_features/normalized_tiles/`, este bloque detecta y delimita árboles individuales y asigna a cada punto de vegetación un identificador único. El resultado es un conjunto de teselas en formato LAZ enriquecidas con las dimensiones `HeightAboveGround` y `treeID` y reportes reproducibles por árbol.

## Objetivos de este bloque

* detectar ápices individuales sobre el modelo de altura de copas;
* delinear copas con contornos topográficos en lugar de radios fijos;
* asignar cada punto de vegetación a un árbol con identificador global único;
* validar la segmentación contra etiquetas de campo y exportar capas vectoriales por árbol.

## Contexto y decisión metodológica

La segmentación de árboles individuales es el paso que convierte la nube continua en unidades discretas que luego pueden clasificarse por especie. Existen tres familias de enfoques:

| Enfoque | Descripción | Consideración para este proyecto |
|---|---|---|
| modelo de altura de copas con máximos locales | ráster de altura máxima y detección de cimas como árboles | estándar en teledetección forestal, simple y reproducible, sin necesidad de datos etiquetados |
| divisorias de aguas | segmentación de cuencas sobre el modelo invertido | requiere preprocesamiento adicional y mayor sensibilidad a parámetros |
| aprendizaje profundo con *PointNet++* o U-Net tridimensional | segmentación de instancias directa sobre la nube | requiere gran cantidad de teselas etiquetadas punto a punto, no disponibles en esta etapa |

Se optó por ventana variable por píxel con divisorias de aguas controlado por marcadores, según Popescu y Wynne 2004 y Meyer y Beucher 1990, porque:

1. no requiere datos de entrenamiento etiquetados;
2. reemplaza el filtro de máximos locales con ventana adaptativa por media de tesela, que producía *F1* de 0,48 por sobresegmentación, con ventana por píxel y elimina la ambigüedad en doseles mixtos;
3. las divisorias de aguas marcan contornos topográficos de copa en lugar de radio fijo y reducen la sobresegmentación sin sacrificar exhaustividad;
4. tres filtros posteriores, con suavizado gaussiano, supresión de no máximos en ápices y filtro de área mínima de copa, permiten ajuste paramétrico fino mediante barrido reproducible.

Evolución del algoritmo:

| Versión | Detección | Asignación | *F1* |
|---|---|---|---|
| v1 inicial | filtro de máximos locales con media de tesela y `maximum_filter` | árbol k-d con radio fijo | 0,48 |
| v2 con ticket [86ahb3acr](https://app.clickup.com/t/86ahb3acr) | ventana variable por píxel con suavizado gaussiano y supresión de no máximos | divisorias de aguas con filtro de área | 0,82 |

## Dependencias y librerías

El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en dos grupos. Para este bloque se usan `numpy` y `scipy` para construcción del modelo de altura de copas, filtro gaussiano y `maximum_filter`, `scikit-image` para divisorias de aguas, `laspy` con `lazrs` para lectura y escritura de archivos `.laz`, `shapely` y `geopandas` para envolventes convexas y exportación vectorial, y `pyproj` para sistema de referencia. La instalación se realiza con `uv sync --all-groups` desde `forest_lidar_pipeline/`.

## Algoritmo

### Paso uno: construcción del modelo de altura de copas

El modelo de altura de copas es un ráster bidimensional donde cada celda contiene la altura máxima sobre el suelo de todos los puntos que caen dentro de esa celda.

Implementación con binning de máximo Z vectorizado y sin bucles en Python mediante `np.maximum.at` sobre índice aplanado:

```python
flat_idx = iy * nx + ix
max_per_cell = np.full(nx * ny, -np.inf, dtype=np.float64)
np.maximum.at(max_per_cell, flat_idx, hag)
chm = max_per_cell.reshape(ny, nx)
chm[chm == -np.inf] = np.nan
```

Las celdas sin puntos quedan como `NaN`. La resolución del modelo es configurable con `chm_resolution` en 0,5 metros.

### Paso uno b: suavizado gaussiano del modelo

Antes de la detección de cimas, el modelo puede suavizarse con filtro gaussiano mediante `chm_smooth_sigma`. Esto reduce falsos picos por rugosidad de canopia sin desplazar las cimas reales. El modelo suavizado se usa solo para detección de ápices; las divisorias de aguas usan el modelo original para preservar contornos topográficos reales.

```python
if sigma > 0:
    nan_mask = np.isnan(chm)
    chm_smoothed = gaussian_filter(np.where(nan_mask, 0.0, chm), sigma=sigma)
    chm_for_detection = np.where(nan_mask, np.nan, chm_smoothed)
```

Con `chm_smooth_sigma` en 3,0, que corresponde a la configuración actual, el filtro equivale a un radio cercano a 1,5 metros con píxel de 0,5 metros.

### Paso dos: detección de cimas con ventana variable por píxel

Cada píxel del modelo recibe su propia ventana de búsqueda proporcional a su altura local. En lugar de calcular una ventana única por tesela, cada píxel compite con su vecindario inmediato:

```
w(h) = max(3, floor((a + b · h) / (4 · res)) · 4 + 1)
```

donde `a` es `window_size_a`, `b` es `window_size_b`, `h` es la altura del píxel y `res` es la resolución del modelo. La cuantización a múltiplos de cuatro píxeles con resultado siempre impar reduce el número de llamadas a `maximum_filter` cerca de cuatro veces con error máximo de tres píxeles, que equivale a 1,5 metros.

La intuición: en doseles mixtos con árboles altos y sotobosque bajo, el filtro con media de tesela calculaba una ventana demasiado pequeña para los árboles altos y fragmentaba sus copas en múltiples falsos picos. La ventana variable por píxel asigna la ventana correcta a cada árbol con independencia de sus vecinos.

```python
raw_windows = (window_size_a + window_size_b * chm_filtered) / resolution
window_pixels = np.maximum((raw_windows.astype(int) // 4) * 4 + 1, 3)

peak_mask = np.zeros(chm_filtered.shape, dtype=bool)
for w in np.unique(window_pixels[chm_filtered >= hmin]):
    local_max = maximum_filter(chm_filtered, size=int(w))
    peak_mask |= (chm_filtered == local_max) & (window_pixels == int(w)) & (chm_filtered >= hmin)
```

Salida: lista de diccionarios con `treeID`, `x`, `y` y `z` con identificadores globales únicos asignados de forma secuencial desde `id_offset + 1`.

### Paso dos b: supresión de ápices cercanos con no máximos

Algunos píxeles adyacentes al ápice real pueden detectarse como cimas secundarias si la cuantización los deja fuera del radio suprimido. La supresión por distancia `apex_nms_dist` corrige estos artefactos:

1. ordena los ápices por altura descendente;
2. construye un árbol k-d con `cKDTree` sobre coordenadas XY;
3. para cada ápice en orden, marca como suprimidos los ápices con radio menor que `apex_nms_dist` mediante consultas por radio con costo `n log n`;
4. renumera los ápices conservados con identificadores contiguos anclados al mínimo original.

```python
spatial_idx = cKDTree(coords)
for i in range(len(sorted_tops)):
    if suppressed[i]: continue
    kept_idx.append(i)
    for j in spatial_idx.query_ball_point(coords[i], min_dist):
        if j > i: suppressed[j] = True
```

### Paso tres: delineación de copas por divisorias de aguas

Los ápices detectados con ventana variable se usan como marcadores para divisorias de aguas sobre el modelo invertido. Los contornos siguen los valles del modelo, que corresponden a zonas entre copas, en lugar de un radio fijo.

```python
markers = np.zeros(chm.shape, dtype=np.int64)
for t in tree_tops:
    ix = int((t["x"] - x_min) / resolution)
    iy = int((t["y"] - y_min) / resolution)
    markers[iy, ix] = t["treeID"]
labels = watershed(-chm_filled, markers=markers, mask=(chm_filled >= hmin))
```

El resultado es una imagen de etiquetas donde cada píxel tiene el `treeID` de la copa que lo contiene y cero si no queda asignado o está por debajo de `hmin`.

### Paso tres b: filtro de copas pequeñas

Las copas con área en píxeles por debajo del umbral `min_crown_area_m2` se eliminan. Esto remueve fragmentos ruidosos que sobreviven al suavizado y a la supresión de no máximos.

Tras el filtro, los identificadores de etiquetas y ápices se renumeran de forma contigua para no dejar huecos que rompan el contrato entre teselas con `id_offset`.

### Paso cuatro: asignación de puntos *LiDAR* a copas

Cada punto de vegetación con altura sobre el suelo mayor o igual que `min_veg_height` se mapea a la celda correspondiente y toma su etiqueta del arreglo de etiquetas:

```python
ix = np.clip(((x - x_min) / resolution).astype(int), 0, labels.shape[1] - 1)
iy = np.clip(((y - y_min) / resolution).astype(int), 0, labels.shape[0] - 1)
tree_ids[assigned] = labels[iy, ix]
```

Los puntos con etiqueta cero, por estar debajo de `hmin` o fuera de cualquier copa, quedan con `treeID` en menos uno.

## Parámetros en `params.yaml` dentro de `segmentation`

| Parámetro | Valor actual | Descripción |
|---|---|---|
| `chm_resolution` | 0,5 | resolución del modelo de altura de copas en metros |
| `hmin` | 3,0 | altura mínima para detectar una cima en metros |
| `window_size_a` | 3,0 | término independiente de la ventana variable en metros, con barrido en ticket [86ahb3acr](https://app.clickup.com/t/86ahb3acr) |
| `window_size_b` | 0,75 | pendiente de la ventana variable en metros por metro, con barrido en el mismo ticket |
| `max_crown_radius` | 4,0 | conservado por compatibilidad y no usado por divisorias de aguas |
| `min_veg_height` | 2,0 | altura mínima para considerar un punto como vegetación en metros |
| `watershed_compactness` | 0,1 | compacidad de divisorias de aguas, con cero para contorno topográfico y mayor que cero para coronas más circulares |
| `chm_smooth_sigma` | 3,0 | sigma del filtro gaussiano sobre el modelo antes de la ventana variable en píxeles, con cero para desactivar |
| `apex_nms_dist` | 0,8 | distancia mínima entre ápices en supresión de no máximos en metros, con cero para desactivar |
| `min_crown_area_m2` | 10,0 | área mínima de copa para conservarla en metros cuadrados, con cero para desactivar |

Selección de parámetros: todos los parámetros variables se optimizaron mediante barrido aleatorio con semilla fija en 42 sobre 50 combinaciones del espacio de búsqueda más una búsqueda local alrededor del mejor resultado con `scripts/python/param_sweep_segmentation.py` y etapa `param_sweep`. El criterio fue *F* con beta en 0,5 máximo, que pondera precisión el doble que exhaustividad, sobre los 47 polígonos de `Copa.shp`.

## Contrato de entrada y salida

### Entrada

Archivos `data/04_features/normalized_tiles/*.laz` con puntos normalizados. Dos tipos posibles:

| Tipo | Z en el archivo | Dimensión extra `HeightAboveGround` |
|---|---|---|
| ya normalizado con autodetección | Z con altura sobre el suelo | no presente |
| normalizado por PDAL | Z con elevación absoluta | presente como dimensión extra |

El módulo maneja ambos casos: si `HeightAboveGround` está en las dimensiones extra, la usa; si no, usa `las.z` de forma directa.

### Salida

Archivos `data/04_features/segmented_tiles/*.laz` con dos dimensiones extra añadidas, con independencia del tipo de entrada:

| Dimensión | Tipo | Descripción |
|---|---|---|
| `HeightAboveGround` | `float64` | altura sobre el suelo del punto |
| `treeID` | `int64` | identificador del árbol asignado, con menos uno si no queda asignado |

Archivo `data/06_reporting/segmentation_report.json` como centinela de DVC:

```json
{
  "status": {
    "overall": "OK",
    "tiles": {"total": 54, "ok": 54, "warning": 0, "error": 0}
  },
  "summary": {
    "total_trees": 2671,
    "total_id_range": [1, 2671],
    "total_veg_points": 148032361,
    "total_assigned_points": 137077971,
    "pct_assigned": 92.6,
    "params": { "...": "..." }
  },
  "per_tile": [ "..." ]
}
```

## Problemas encontrados y resoluciones

### Z contra altura sobre el suelo en teselas con autodetección

Problema: la etapa de normalización hace pasaje directo con `already_normalized_autodetected` sin añadir la dimensión `HeightAboveGround` cuando las teselas ya tienen Z cercano a altura sobre el suelo. Las 54 teselas del conjunto caen en este caso y la segmentación fallaba al no encontrar la dimensión.

Resolución: lógica de respaldo explícita al leer la entrada con verificación de dimensiones extra y uso de `las.z` cuando no existe `HeightAboveGround`. La salida siempre escribe `HeightAboveGround` como dimensión explícita.

### Escritura directa del archivo LAS

Problema: la implementación inicial creaba un objeto `LasData` nuevo y copiaba todos los arreglos de puntos antes de añadir `HeightAboveGround` y `treeID`. Para teselas de tres a cinco millones de puntos duplicaba el pico de memoria.

Resolución: el objeto cargado se modifica de forma directa y se escribe sin copias intermedias.

### Vectorización del modelo de altura de copas

Problema: la primera versión iteraba punto por punto en Python y resultaba el cuello de botella principal.

Resolución: reemplazo por `np.maximum.at` sobre índice aplanado con costo lineal y vectorizado.

### Semántica de mayor o igual contra mayor en umbrales

Problema: `chm > hmin` en la máscara de picos pero `chm >= hmin` en el filtro de celdas válidas dejaba fuera a una celda exactamente en `hmin`.

Resolución: uniformidad con `>= hmin` en todos los puntos.

### Ventana con media de tesela y sobresegmentación en doseles mixtos

Problema: la ventana adaptativa por media de tesela producía ventanas demasiado pequeñas para árboles altos cuando la tesela contenía vegetación baja. Un árbol de 15 metros en una tesela con media de 3,5 metros recibía una ventana cercana a nueve píxeles, lo que fragmentaba su copa si el modelo tenía cimas secundarias cercanas. Resultado con *F1* de 0,48 y precisión de 0,32.

Resolución: reemplazo por ventana variable por píxel. Cada píxel de 15 metros recibe ventana propia cercana a 21 píxeles y suprime de forma correcta las cimas secundarias dentro de la copa.

### Colisiones de identificadores entre teselas tras supresión de no máximos

Problema: la supresión calculaba `id_offset` como el identificador del ápice más alto en orden de altura, pero los identificadores se asignan en orden ráster y no por altura, lo que dejaba huecos y colisiones con la tesela siguiente.

Resolución: anclaje al mínimo identificador de la entrada original con `min(treeID) - 1` cuando existe al menos un ápice y cero en caso contrario.

### Huecos de identificadores tras filtro de copas pequeñas

Problema: después de eliminar copas pequeñas, los identificadores conservados quedaban no contiguos y el avance de `id_offset` con `n_trees` asumía un rango compacto, lo que producía colisiones.

Resolución: construcción de un arreglo de remapeo vectorizado que renumera de forma contigua y actualiza etiquetas y ápices sin huecos.

### Costo cuadrático de la supresión de no máximos en teselas densas

Problema: la implementación inicial calculaba distancias con `np.hypot` sobre recortes de coordenadas y resultaba cuadrática en teselas con miles de ápices.

Resolución: reemplazo por `cKDTree.query_ball_point` sobre el mismo conjunto de coordenadas con costo `n log n`.

### Reproducibilidad del barrido de parámetros

Problema: `random.sample` sin semilla producía subconjuntos distintos en cada ejecución.

Resolución: semilla global en 42 con `random.seed` antes de cada muestreo y registro de la semilla en `param_sweep_results.json`.

## Resultado observado

### Versión dos con ventana variable y divisorias de aguas

Corrida de referencia con parámetros óptimos del barrido y valores `hmin` en 3,0, `window_size_a` en 3,0, `window_size_b` en 0,75, `sigma` en 3,0, `nms_dist` en 0,8, área mínima en 10,0 metros cuadrados y compacidad en 0,1:

| Métrica | Valor |
|---|---|
| exhaustividad | 0,85 |
| precisión | 0,78 |
| *F1* | 0,82 |
| estado | `WARNING` por precisión por debajo de 0,80 |

### Versión uno con media de tesela como referencia histórica

| Métrica | Valor |
|---|---|
| exhaustividad | 0,96 |
| precisión | 0,32 |
| *F1* | 0,48 |
| estado | `WARNING` |

## Validación contra etiquetas de campo

### Validación preliminar con `Arboles.shp` con 48 puntos GPS

Se realizó una primera validación espacial al cruzar los ápices detectados contra `Arboles.shp` con 48 árboles medidos por INTA Yuto. Para cada árbol de campo se buscó el ápice detectado más cercano. Un árbol se considera encontrado si hay un ápice a menos de `d` metros.

| Umbral | Árboles encontrados | Exhaustividad |
|---|---|---|
| tres metros | 37 de 48 | 76,6 por ciento |
| cinco metros | 46 de 48 | 95,7 por ciento |
| siete metros | 47 de 48 | 97,9 por ciento |

Esta validación confirma alta sensibilidad de detección. Su limitación es que usa un umbral fijo de distancia y no penaliza la sobresegmentación.

### Validación formal con `Copa.shp` con 47 polígonos

Implementada en `steps/05_segmentation/validate_segmentation.py` al cruzar los ápices detectados con los 47 polígonos de `Copa.shp`.

Flujo interno:

1. extracción de ápices con punto de mayor altura sobre el suelo por par de `treeID` y tesela sobre todas las teselas segmentadas;
2. filtro al rectángulo envolvente del área etiquetada con `Copa.shp`;
3. deduplicación entre teselas para ápices que caen en la misma celda de un metro y provienen de teselas distintas, con conservación del de mayor altura;
4. unión espacial con `within` de cada ápice al polígono de copa que lo contiene.

Definición de métricas:

* exhaustividad con coronas con al menos un ápice sobre total de coronas;
* precisión con coronas con al menos un ápice sobre total de ápices dentro de alguna corona;
* *F1* como media armónica de exhaustividad y precisión.

Umbrales: exhaustividad mayor o igual que 0,80, precisión mayor o igual que 0,80 y *F1* mayor o igual que 0,75.

Resultados con versión dos y ventana variable con divisorias de aguas:

| Métrica | Valor | Umbral | Estado |
|---|---|---|---|
| exhaustividad | 0,85 | mayor o igual que 0,80 | cumple |
| precisión | 0,78 | mayor o igual que 0,80 | por debajo de 0,80 |
| *F1* | 0,82 | mayor o igual que 0,75 | cumple |

Estado general con `WARNING` por precisión por debajo de 0,80. La precisión techo del algoritmo en este conjunto se estabiliza cerca de 0,78 y la sobresegmentación residual se origina en nueve de los 47 polígonos que contienen dos o más ápices. La mejora es clara respecto de *F1* de 0,48 de la versión uno.

## Salidas por árbol

### Objetivo

Convertir las teselas LAZ segmentadas con `treeID` global consolidado por `consolidate_global_ids` en capas vectoriales por árbol individual para análisis, visualización y trazabilidad en etapas posteriores.

### Implementación

El módulo `steps/05_segmentation/generate_tree_outputs.py` recorre todas las teselas en `data/04_features/segmented_tiles/` y, para cada `treeID`, calcula:

| Atributo | Descripción |
|---|---|
| `height_m` | altura del ápice con máximo de altura sobre el suelo |
| `n_points` | cantidad total de puntos *LiDAR* asignados al árbol |
| `area_m2` | área de la envolvente convexa en coordenadas proyectadas |

### Salida principal con `data/06_reporting/trees.gpkg`

GeoPackage con dos capas:

| Capa | Geometría | Columnas |
|---|---|---|
| `apices` | punto | `treeID`, `height_m`, `n_points` |
| `crowns` | polígono o geometría degenerada para copas con dos o menos puntos | `treeID`, `area_m2`, `n_points`, `height_m` |

Sistema de referencia heredado de `params.yaml` con `ingest.crs_target` y valor por defecto `EPSG:5346`.

### Reporte de control

Además del GeoPackage, el módulo escribe `data/06_reporting/tree_outputs_report.json` con resumen reproducible:

```json
{
    "status": "OK",
    "n_trees": 2442,
    "crs": "EPSG:5346",
    "border_dedup": {
        "n_trees_before": 2671,
        "n_trees_after": 2442,
        "pairs_found": 356,
        "removed": 229,
        "dropped_ids": [14, 27, "..."],
        "tiles_checked": 54,
        "apex_dist_threshold_m": 10.0
    },
    "height_stats": { "count": 2442, "min": 4.32, "max": 23.22, "mean": 13.52, "...": "..." },
    "area_stats": { "count": 2442, "...": "..." },
    "n_points_stats": { "count": 2442, "...": "..." },
    "outputs": {
        "gpkg": "data/06_reporting/trees.gpkg",
        "layers": {"apices": 2442, "crowns": 2442},
        "report_json": "data/06_reporting/tree_outputs_report.json"
    }
}
```

### Deduplicación de árboles de borde

Problema: un árbol cuya copa cruza el límite entre dos teselas aparece en ambas con identificadores distintos. Sin gestión, el GeoPackage contendría dos entradas para el mismo árbol físico y duplicaría métricas de altura, conteo de puntos y área de copa.

Algoritmo:

1. extrae el ápice de cada par de `treeID` y tesela como el punto con mayor altura sobre el suelo por árbol en cada tesela;
2. construye un árbol k-d sobre las coordenadas XY de todos los ápices;
3. llama a `cKDTree.query_pairs` con `apex_dist_threshold_m` en 10,0 para encontrar todos los pares de ápices a menos de diez metros;
4. para cada par de ápices de distinta tesela descarta el de menor `n_points`, que resulta menos informativo, y lleva su `treeID` a `dropped_ids`;
5. escribe `dropped_ids` en `border_dedup.dropped_ids` del reporte para consumo en la etapa siguiente.

Parámetro: `segmentation.dedup_apex_dist_m` en 10,0 en `params.yaml`.

Resultado de referencia:

| Paso | Cantidad |
|---|---|
| árboles antes de deduplicación | 2671 |
| pares de borde encontrados | 356 |
| árboles descartados | 229 |
| árboles en salida con `trees.gpkg` | 2442 |

### Integración con DVC

Etapa agregada al pipeline:

```yaml
generate_tree_outputs:
    cmd: uv run python steps/05_segmentation/generate_tree_outputs.py
    deps:
        - data/06_reporting/global_ids_report.json
        - data/04_features/segmented_tiles/
    outs:
        - data/06_reporting/trees.gpkg
        - data/06_reporting/tree_outputs_report.json
```

Esta definición fuerza que la exportación por árbol se ejecute solo después de consolidar identificadores globales y garantiza unicidad y consistencia entre teselas.

## Limpieza de teselas LAZ y consistencia con el GeoPackage

Objetivo: las teselas originales en `data/04_features/segmented_tiles/` aún contienen ambos identificadores para árboles de borde. Este paso escribe versiones limpias en `data/04_features/segmented_tiles_dedup/` donde los puntos de `dropped_ids` tienen `treeID` en menos uno y hace que las teselas resulten consistentes con el GeoPackage.

Implementación:

1. lee `border_dedup.dropped_ids` de `data/06_reporting/tree_outputs_report.json`;
2. para cada tesela LAZ lee el archivo con `laspy`, construye una máscara booleana sobre `treeID`, asigna `treeID` en menos uno para los puntos cuyo identificador pertenece a `dropped_ids` y escribe la tesela resultante en `segmented_tiles_dedup/` con la misma estructura de dimensiones;
3. si ningún punto de la tesela pertenece a `dropped_ids`, copia la tesela sin modificaciones.

Resultado de referencia:

| Teselas con parche | 49 de 54 |
|---|---|
| puntos reasignados a `treeID` en menos uno | 7639869 |
| teselas sin cambios | cinco |

Integración con DVC:

```yaml
clean_border_tiles:
  desc: "Step 15: Remove border-duplicate treeIDs from segmented LAZ tiles"
  cmd: uv run python steps/05_segmentation/clean_border_tiles.py
  deps:
    - data/04_features/segmented_tiles/
    - data/06_reporting/tree_outputs_report.json
    - steps/05_segmentation/clean_border_tiles.py
  outs:
    - data/04_features/segmented_tiles_dedup/
```

Esta etapa corre solo después de `generate_tree_outputs`, que produce `tree_outputs_report.json` con `dropped_ids`, y garantiza que el directorio de salida quede coherente con el GeoPackage.

## Reproducibilidad

Para ejecutar segmentación y validación se usa:

```bash
uv run dvc repro segment_trees validate_segmentation generate_tree_outputs clean_border_tiles
uv run pytest tests/test_segmentation/ -q
uv run dvc status
```

Criterio de consistencia: el pipeline queda en estado `Data and pipelines are up to date`, los reportes en formato JSON quedan disponibles con `segmentation_report.json`, `segmentation_validation_report.json` y `tree_outputs_report.json`, y todas las teselas quedan con estado `OK` o `WARNING` sin `ERROR`.

## Alternativas consideradas

| Aspecto | Alternativa | Razón de descarte |
|---|---|---|
| detección de ápices | filtro de máximos locales con media de tesela | sobresegmentación alta en doseles mixtos |
| delineación de copas | radio fijo o Voronoi | menor ajuste a gradientes reales del modelo de altura de copas |
| resolución del modelo | 0,25 metros o 1,0 metro | 0,25 metros incrementa ruido y 1,0 metro pierde detalle de ápices |
| deduplicación de borde | heurísticas por rectángulo envolvente | menor robustez que criterio espacial por distancia de ápices |

## Lecciones aprendidas

1. El salto a ventana variable por píxel con divisorias de aguas mejora la *F1* sin cambiar insumos base.
2. El barrido reproducible con semilla fija simplifica la comparación entre versiones.
3. La deduplicación entre teselas es parte del algoritmo y no un postproceso opcional.
4. Mantener identificadores globales contiguos evita errores silenciosos en métricas agregadas.

## Referencias cruzadas

* preprocesamiento y normalización con altura sobre el suelo: [../03_preprocessing/metodologia.md](../03_preprocessing/metodologia.md)
* rasterización con *DTM* y *DSM*: [../05_rasterization/metodologia.md](../05_rasterization/metodologia.md)
* salidas y esquemas de reportes: [../reporting/outputs_reference.md](../reporting/outputs_reference.md)
* resumen por sitio: [../06_site_summary/site_summary.md](../06_site_summary/site_summary.md)

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
