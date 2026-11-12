# Bitácora técnica: detección y clasificación de árboles con *LiDAR* e inteligencia artificial

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Esta bitácora concentra la memoria técnica del proyecto desarrollado con INTA Yuto para la detección y la clasificación de árboles individuales en bosque nativo mediante *LiDAR*, que corresponde a *Light Detection and Ranging*, e inteligencia artificial (IA). El propósito, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie a partir de nubes de puntos *LiDAR* y datos de campo.

El proyecto se concentra en un caso de estudio de 200 a 300 hectáreas en Yungas, con un conjunto inicial de 120 árboles georreferenciados en campo. De ese conjunto, 38 árboles pudieron vincularse de forma confiable con la nube *LiDAR* mediante un umbral de 7,0 metros, y el pipeline segmentó 2442 árboles individuales en la zona de vuelo. La clasificación operativa por grupos ecológicos alcanzó un desempeño de referencia de 0,705 en *macro-F1* con spatial cross-validation, que corresponde al promedio no ponderado de la medida *F1* por clase, y de 0,580 en una zona de prueba no vista.

Esta carpeta documenta el contexto, la metodología y las decisiones relevantes de cada bloque de trabajo sin depender del historial de tickets. Sirve como base de redacción para la tesis y como referencia técnica del estado actual de la rama principal.

![Mapa de altura del bosque de Yuto con copas detectadas](assets/chm_yuto.png)
*Mapa de altura de copas generado a partir del vuelo LiDAR. Los colores varían desde tonos violetas para el suelo hasta amarillos para los árboles más altos. Las cruces indican la posición de cada árbol detectado.*

## Objetivos y alcance

### Objetivos

Los objetivos específicos acordados con INTA Yuto son:

* construir un flujo de trabajo modular, reproducible y escalable que integre datos *LiDAR*, imágenes RGB y etiquetas de campo;
* segmentar árboles individuales con alta precisión en la nube de puntos;
* calcular variables estructurales por árbol, como altura, volumen y cobertura de copa;
* clasificar cada árbol a nivel de familia botánica y, cuando los datos lo permitan, a nivel de especie;
* generar entregables listos para uso en investigación y monitoreo forestal, con reportes de desempeño y documentación para la reproducibilidad.

### Alcance

El alcance de esta primera versión incluye desde la carga y la validación de los datos hasta la generación de predicciones por árbol y de los reportes de desempeño. Quedan fuera de esta versión: la adquisición de nuevos vuelos, la recolección de nuevas etiquetas en campo, el desarrollo de una interfaz gráfica y el despliegue en infraestructura de producción. Esas instancias se abordan mediante la documentación técnica que permite al equipo desplegar la solución cuando lo considere oportuno. El análisis se limita a árboles de gran porte organizados en hasta seis categorías, sin incluir arbustos.

## Índice de la bitácora

| Directorio | Contenido | Estado |
|---|---|---|
| [00_contexto/metodologia.md](00_contexto/metodologia.md) | origen del proyecto, partes interesadas, decisiones de stack y configuración inicial | completo |
| [01_ingestion/metodologia.md](01_ingestion/metodologia.md) | incorporación del conjunto de datos, validaciones, pipeline DVC y resultados del bloque de ingesta | completo |
| [02_classification/metodologia.md](02_classification/metodologia.md) | clasificación suelo y vegetación de HU2, decisiones metodológicas y contrato de salida | completo |
| [03_preprocessing/metodologia.md](03_preprocessing/metodologia.md) | normalización de altura sobre el suelo, HU3: línea de base de suelo, filtro *hag_nn*, controles y reportes por tesela | completo |
| [04_segmentation/metodologia.md](04_segmentation/metodologia.md) | segmentación individual de árboles, HU5: detección de máximos con ventana variable y cuencas con marcadores, *F1* de 0,82, identificadores globales consolidados | completo |
| [05_rasterization/metodologia.md](05_rasterization/metodologia.md) | generación de modelo digital del terreno y de superficie: algoritmos TIN y *max-Z binning*, reportes por tesela | completo |
| [06_site_summary/site_summary.md](06_site_summary/site_summary.md) | resumen por sitio: conteo, densidad, cobertura de copas y exportación a GeoJSON | completo |
| [07_features/metodologia.md](07_features/metodologia.md) | extracción de características estructurales, HU5, y espectrales RGB, HU6, por árbol | completo |
| [08_model/metodologia.md](08_model/metodologia.md) | ablación de Random Forest estructural contra estructural más RGB, HU6, y líneas de base tabulares con spatial cross-validation, HU7 grupos y HU8 especie borrador con `config/taxonomy.yaml` | completo |
| [09_pointnet/metodologia.md](09_pointnet/metodologia.md) | clasificación con *PointNet++*, HU7 grupos y HU8 borrador, e infraestructura del cluster UNC | completo |

## Correspondencia entre carpetas

La numeración entre `steps/`, `data/` y `docs/` responde a decisiones históricas. Esta tabla clarifica la correspondencia:

| Etapa | `steps/` | `data/` | `docs/` | Etapas DVC |
|---|---|---|---|---|
| Ingesta | `01_ingestion` | `01_raw`, `01_raw_tiles`, `03_interim` | `01_ingestion` | `tiling`, `eda`, `denoise`, `ingest_labels`, `consistency_check` |
| Clasificación | `02_classification` | `04_features/classified_tiles` | `02_classification` | `classify_ground_veg` |
| Normalización | `03_normalization` | `04_features/normalized_tiles` | `03_preprocessing` | `check_ground_baseline`, `normalize_heights` |
| Rasterización | `04_rasterization` | `04_features/dtm`, `04_features/dsm` | `05_rasterization` | `generate_dtm`, `generate_dsm`, `cleanup_classified` |
| Segmentación | `05_segmentation` | `04_features/segmented_tiles`, `06_reporting` | `04_segmentation` | `segment_trees`, `validate_segmentation`, `consolidate_global_ids`, `generate_tree_outputs`, `clean_border_tiles` |
| Resumen por sitio | `06_site_summary` | `06_reporting` | `06_site_summary` | `generate_site_summary` |
| Extracción de características | `07_features` | `04_features`, `06_reporting` | `07_features` | `extract_features` |
| Integración RGB | `07_features` | `04_features`, `06_reporting` | `07_features` | `integrate_rgb` |
| Modelado | `08_model` | `06_reporting` | `08_model` | `spatial_join`, `train_model` de ablación, `spatial_split`, `load_tree_clouds_labeled`, `train_baselines` con sufijos `_grupo` para HU7 y `_especie` para HU8, `predict_species` con sufijo `_especie`, `organize_results`, `export_predictions` con sufijo `_especie`, `export_predicted_las` con sufijo `_especie`, `evaluate_holdout` con partición 26/12 (26 entrenamiento, 12 prueba) |
| Clasificación tridimensional | `09_pointnet` | `06_reporting` | `09_pointnet` | `train_pointnet` con sufijo `_especie`, `predict_pointnet` con sufijo `_especie`, `tune_pointnet` |

Nota: `data/` usa nombres funcionales como `raw`, `interim`, `features` y `reporting`, mientras que `steps/` y `docs/` usan numeración secuencial.

## Cómo leer esta carpeta

Para una lectura ordenada se sugiere el siguiente recorrido:

* comenzar por [00_contexto/metodologia.md](00_contexto/metodologia.md) para comprender el problema, el vínculo con INTA Yuto y las decisiones fundacionales;
* seguir con [01_ingestion/metodologia.md](01_ingestion/metodologia.md) para ver cómo se incorporó y validó el primer conjunto de datos real;
* continuar con [02_classification/metodologia.md](02_classification/metodologia.md) para ver la decisión de reutilizar la clasificación del proveedor en HU2;
* continuar con [03_preprocessing/metodologia.md](03_preprocessing/metodologia.md) para ver la normalización de altura sobre el suelo, HU3, y la generación de modelo digital del terreno y de superficie, HU4;
* continuar con [04_segmentation/metodologia.md](04_segmentation/metodologia.md) para ver la segmentación individual de árboles, HU5, y la validación contra etiquetas de campo;
* usar los README del pipeline solo como apoyo operativo;
* continuar con [08_model/metodologia.md](08_model/metodologia.md) para ver la ablación de características RGB, HU6, y las líneas de base tabulares con spatial cross-validation, HU7 grupos y HU8 especie borrador con `config/taxonomy.yaml`;
* continuar con [09_pointnet/metodologia.md](09_pointnet/metodologia.md) para ver la clasificación tridimensional con *PointNet++*, HU7 grupos con `taxonomy_level`, y el uso del cluster UNC.

## Documentación de apoyo

### Operación y reproducibilidad del pipeline

* `forest_lidar_pipeline/README.md` en el repositorio
* `forest_lidar_pipeline/steps/01_ingestion/README.md` en el repositorio
* `forest_lidar_pipeline/steps/02_classification/README.md` en el repositorio
* `forest_lidar_pipeline/steps/05_segmentation/README.md` en el repositorio
* `forest_lidar_pipeline/DATA_STRUCTURE.md` en el repositorio
* `forest_lidar_pipeline/DVC_GUIDE.md` en el repositorio

### Memoria de tesis

* [00_contexto/design_decisions.md](00_contexto/design_decisions.md)
* [00_contexto/development_timeline.md](00_contexto/development_timeline.md)
* [05_rasterization/metodologia.md](05_rasterization/metodologia.md)
* [reporting/outputs_reference.md](reporting/outputs_reference.md)
* `misc/thesis_structure.md` en el repositorio
* `misc/figures_index.md` en el repositorio

## Librerías y dependencias

El archivo `forest_lidar_pipeline/pyproject.toml` concentra las dependencias y las organiza en grupos. Las dependencias principales incluyen: `pdal` y `laspy` con `lazrs` para lectura de nubes, `rasterio` para rásters, `geopandas` y `shapely` para geometrías, `scikit-learn`, `xgboost` y `lightgbm` para modelado tabular, `torch` para *PointNet++*, y `dvc` con `dvc-task` para reproducibilidad. El grupo de desarrollo y documentación agrega `pytest`, `matplotlib`, `seaborn`, `sphinx` con `myst-parser` y `furo` para esta wiki. La instalación canónica es `uv sync --all-groups` desde `forest_lidar_pipeline/`, que instala ambos grupos y deja el entorno listo para `uv run dvc repro`.

## Herramientas para aprovechar los resultados

La carpeta `herramientas/` en la raíz reúne scripts de línea de comandos y un proyecto QGIS que trabajan sobre los resultados del pipeline (sin copias de datos: primero se corre el pipeline). Ver `herramientas/README.md` y `docs/entregables.md`.

Entre ellos hay dos que administrativa la autonomía de INTA Yuto: `empaquetar_entregables.py`, que arma un zip autocontenido con el mapa y un LEEME para entregar a terceros sin credenciales, y `verificar_reproducibilidad.py`, que compara una corrida contra los valores de referencia del proyecto. Las referencias viven en `herramientas/referencia_metricas.json`, versionadas: son el contrato de reproducibilidad y la base de las cifras que publica la wiki.

## Estructura del repositorio y autonomía de INTA Yuto

INTA Yuto opera desde `forest_lidar_pipeline/` con un único archivo `params.yaml`, el archivo `config/taxonomy.yaml` que mapea especie a grupo con 23 a 15, y `dvc.yaml` con alrededor de 30 etapas:

| Ruta | Canónica | Notas |
|---|---|---|
| `forest_lidar_pipeline/data/` | sí | `06_reporting/consolidated_report` con 0,705, partición `holdout` 26/12, `shap_grupo` y `error_analysis` |
| `herramientas/` | sí, sin datos | 8 CLI (`inspect_tree`, `field_disagreements`, `filter_trees`, `site_summary`, `compare_models`, `export_subset`, `render_productos`, `build_orthophoto`) + `make_qgis_project` (PyQGIS) + proyecto QGIS de 5 capas |
| `data/` en la raíz con 4,4 gigabytes y `lab/` con 995 megabytes | no | legado exploratorio previo a `steps/`, solo documental, historial de git intacto, ignorado en `.gitignore` línea 62 |
| `docs/` | sí, wiki con *Sphinx* y tema *furo* | `conf.py` con navegación de siete capítulos, búsqueda en español, carpeta `_build/html` y publicación en `GitHub Pages`; `forest_lidar_pipeline/` contiene solo código |
| `taller/`, `gestion_de_proyectos/` y `unc/` | complementos | memoria de tesis, plan con diagrama de Gantt, cluster Mendieta con *SLURM* |

Con esta organización, el equipo puede clonar el repositorio y ejecutar `uv sync --all-groups`, luego `uv run dvc repro` y finalmente `./serve_docs.sh` sin necesidad de tocar el legado.

## Estado actual

La documentación consolidada cubre:

* 00_contexto: origen del proyecto, partes interesadas y decisiones de stack;
* 01_ingestion: incorporación del conjunto de datos, validaciones y pipeline DVC;
* 02_classification: clasificación suelo y vegetación, HU2, y contrato de salida;
* 03_preprocessing: normalización de altura sobre el suelo, HU3, línea de base de suelo y parámetros;
* 04_segmentation: detección con ventana variable a nivel de píxel y cuencas con marcadores, *F1* de 0,82 y 2442 árboles tras deduplicación;
* 05_rasterization: modelo digital del terreno con interpolación TIN y modelo digital de superficie con *max-Z binning*, resolución de dos metros;
* 06_site_summary: tabla por sitio, densidad y cobertura de copas, exportación a GeoJSON;
* 07_features: 27 características estructurales como volumen, altura y forma, y 84 características espectrales RGB como media, desvío, percentiles e índices de vegetación, con control de calidad sin faltantes, diccionario publicado y matriz de correlación;
* 08_model: ablación de Random Forest estructural contra estructural más RGB, HU6 con RGB rechazado (caída de 16,63 puntos, umbral +2,0) y líneas de base tabulares con Random Forest, *XGBoost* y *LightGBM* con spatial cross-validation en tres particiones y 38 muestras a 7,0 metros con 23 del grupo dominante y 15 del subdominante; HU7 grupo con Random Forest en 0,705 ajustado y prueba externa 26/12 sin fuga en 0,580; HU8 especie borrador con cinco clases en 0,544 ajustado y prueba externa en 0,611;
* 09_pointnet: *PointNet++* con spatial cross-validation y parámetro `taxonomy_level`, HU7 con dos clases en 0,567 en validación cruzada, 0,400 en prueba externa y 0,696 en entrenamiento con 38, y HU8 con cinco clases en 0,137 (0,160 en prueba externa, 0,530 en entrenamiento); `config/taxonomy.yaml` centraliza el mapeo de especie a grupo; el ajuste y el entrenamiento de *PointNet* en Mendieta insumen menos de una hora en cola corta con prioridad.

Estado general: el pipeline DVC se encuentra limpio salvo la etapa `tune` que se marca como siempre modificada por diseño; la rama `hu8-especie` cuenta con informe de factibilidad y prueba externa como evaluación externa.

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
