
# Pipeline en siete etapas

> El pipeline transforma la nube de puntos adquirida mediante un vuelo con dron equipado con sensor LiDAR en un mapa con la ubicación y la copa de cada árbol. Esta página explica el flujo en lenguaje accesible y deriva los detalles técnicos a la bitácora.

Esta guía funciona como lectura previa a la ejecución. Permite entender qué hace cada etapa, qué datos entran y qué archivos genera, sin necesidad de abrir código.

## Visión general

El sistema sigue un flujo modular con siete etapas. La figura muestra el camino crítico con líneas continuas y los usos opcionales con líneas punteadas, como el análisis de biomasa.

```{mermaid}
flowchart LR
    A[01 Ingestion<br/>tiling eda denoise<br/>etiquetas 48] --> B[02 Clasificación<br/>suelo y vegetación]
    B --> C[03 Normalización<br/>altura sobre el suelo]
    C --> D[04 Raster<br/>DTM TIN y DSM Max-Z 2 m]
    D --> E[05 Segmentación<br/>VWF y watershed<br/>2442 arboles]
    E --> F[06 y 07 Características<br/>27 estructurales y 84 RGB]
    F --> G[08 y 09 Modelado<br/>grupo y especie<br/>SHAP 38 por 111]
    G --> H[Reportes<br/>consolidado error shap<br/>GPKG y LAZ]
```

## Etapas en detalle

### 01 Ingestión

Carga el vuelo LiDAR en formato LAS y las etiquetas de campo en formato shapefile. Valida el sistema de coordenadas, la densidad de puntos y la consistencia de identificadores. Divide el vuelo en teselas para procesar por bloques.

Salida: `01_raw_tiles` con 54 teselas.

### 02 Clasificación de puntos

Separa puntos de suelo y de vegetación. Esta separación es necesaria para estimar la altura real de cada árbol respecto al terreno.

### 03 Normalización

Calcula, para cada punto de la nube, su altura sobre el suelo. Para eso resta, punto por punto, la altura del terreno. A nivel conceptual usa los mismos dos modelos que la rasterización, el del terreno (*Digital Terrain Model* o DTM) y el de la superficie (*Digital Surface Model* o DSM), y su diferencia (*normalized DSM* o nDSM), pero el resultado queda en la nube de puntos, no en una imagen. De este modo, un árbol en una loma y otro en un valle se comparan con la misma referencia.

### 04 Rasterización

Convierte esos mismos modelos en dos imágenes tipo raster de dos metros por celda, que se abren como mapas en un visor GIS y son insumo directo para delimitar copas:

* **Raster del terreno (DTM):** mediante interpolación TIN, que une los puntos de suelo con triángulos para estimar la altura del suelo en cada celda. Representa el suelo desnudo sin vegetación, con la forma del relieve.
* **Raster de la superficie (DSM):** mediante *binning* de altura máxima, que conserva el punto más alto por celda, en bosque la copa. Representa la envolvente superior de la vegetación.

### 05 Segmentación de árboles individuales

Delimita cada árbol en la nube de puntos mediante dos pasos complementarios: detección de ápices con *Variable Window Filter* (VWF), que adapta el tamaño de la ventana de búsqueda a la altura local del árbol para no confundir ramas con copas, y delimitación de copas con *watershed* controlado por marcadores, que expande cada ápice sobre el modelo de altura hasta encontrar los valles entre copas. En conjunto se los abrevia como VWF y *watershed*. El método asigna un identificador único por árbol y alcanza F1 de 0,816 en validación.

Salida: `trees.gpkg` con 2442 individuos.

### 06 y 07 Resumen y características

Calcula el resumen por sitio, con densidad y cobertura de copa, y extrae 27 variables estructurales por árbol, como altura, área y volumen de copa, forma y densidad de puntos, junto con 84 variables espectrales RGB cuando aportan valor. El conjunto resultante tiene 113 columnas por árbol (111 features más `treeID` y `qc_flag`).

Salida: `tree_features.parquet` y `tree_features_with_rgb.parquet`.

### 08 y 09 Modelado

Entrena modelos de clasificación para asignar cada árbol a un grupo ecológico y, de forma experimental, a una especie. La validación se realiza con spatial split para medir la generalización a zonas no vistas. La explicabilidad se aborda con importancia de variables y valores SHAP.

## Datos de entrada

* **Vuelo:** archivo `IA_LIDAR_Data_001.las` de 4,2 gigabytes con 131 millones de puntos, sistema EPSG:5346. Al procesar por 54 teselas con solape, el conteo acumulado es 217,3 millones (214,2 tras limpieza): la diferencia es doble conteo de bordes entre teselas, no puntos nuevos.
* **Etiquetas:** de 120 árboles georreferenciados en campo, 48 llegaron a `Arboles.shp` con 47 polígonos en `Copa.shp`. Luego del vínculo espacial con tolerancia de 7,0 metros, 38 árboles quedan asociados de forma confiable y se organizan en tres pliegues espaciales de 13, 13 y 12 árboles, con un conjunto de prueba de 26 para entrenamiento y 12 para evaluación en una zona desconocida para el modelo, apartada exclusivamente para prueba al norte del predio.
* **Taxonomía:** archivo `config/taxonomy.yaml` que define el mapeo de especies a grupos. Quebracho colorado y lapacho forman el grupo dominante con 23 individuos; las tres especies restantes forman el codominante con 15.

## Parámetros principales

El archivo `forest_lidar_pipeline/params.yaml` es el único punto de configuración. Los parámetros relevantes para el flujo son:

```yaml
train:
  gpu_available: false
  n_points: 2048
  batch_size: 32
  spatial_join: {max_distance_m: 7.0}
  spatial_split: {n_folds: 3}
  taxonomy: {level: grupo}
```

Cambiar `max_distance_m` modifica cuántos árboles se vinculan. Cambiar `taxonomy.level` de `grupo` a `especie` activa la clasificación en cinco clases. `gpu_available` se deja en `false` en local: solo se pone en `true` dentro del cluster de Mendieta, donde hay GPU (ver `unc/deploy_pointnet.sh`).

## Salidas por etapa

| Etapa | Etapa DVC | Archivo generado | Uso |
|---|---|---|---|
| Teselado | `tiling` | `01_raw_tiles` con 54 teselas | Entrada para todo el flujo |
| Nube normalizada | `normalize_heights` | `04_features/normalized_tiles` con 54 teselas | Altura sobre el suelo |
| Modelos del terreno | `generate_dtm` y `generate_dsm` | `04_features/dtm` y `dsm` de dos metros | Base para segmentación |
| Árboles segmentados | `segment_trees` | `04_features/segmented_tiles` y `trees.gpkg` | Mapa de individuos |
| Características | `extract_features` | `04_features/tree_features*.parquet` | Tabla para modelado |
| Reporte consolidado | `generate_consolidated_report` | `06_reporting/consolidated_report` | Métricas y matrices |
| Análisis de errores | `analyze_errors` | `06_reporting/error_analysis` | Mapas de error |
| Explicabilidad | `explain_shap_grupo` | `06_reporting/shap_grupo` | Importancia de variables |
| Entregables | `export_predictions` | `06_reporting/species_predictions.gpkg` y `predicted_las` | Archivos para QGIS |

Para la referencia completa de etapas, ver `forest_lidar_pipeline/dvc.yaml` con 57 etapas definidas.

## Imagen de referencia

![Mapa de altura del bosque de Yuto con copas detectadas](assets/chm_yuto.png)
*El mapa de altura del bosque muestra, en violeta, las zonas bajas y en amarillo los árboles más altos. Las cruces señalan cada árbol segmentado. La escala vertical indica altura en metros.*

La página de [configuración](config.md) explica cómo modificar los parámetros sin reescribir código.
