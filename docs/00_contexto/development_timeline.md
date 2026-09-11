# Línea de tiempo de desarrollo

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.

## Introducción

Este documento registra la evolución del proyecto desde el acta de constitución hasta el *pipeline* productivo con clasificación por grupos ecológicos. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas e identificar la cantidad de individuos por especie en bosques nativos, a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo.

El caso de estudio se concentra en un sitio de 200 a 300 hectáreas en Yungas, Jujuy, con un conjunto inicial de 120 árboles georreferenciados, de los que 38 se vincularon de forma confiable con la nube *LiDAR* mediante un umbral de 7,0 metros. El alcance se limita a árboles de gran porte organizados en hasta seis categorías y a datos de una única campaña *LiDAR*, sin análisis multitemporal. Tras segmentar 2442 árboles individuales, el proyecto cierra en septiembre de 2026 con validación cruzada espacial, prueba externa y explicabilidad con *SHAP*.

## Objetivos y alcance de este documento

* sintetizar hitos por *sprint* desde la planificación hasta la wiki con *Sphinx*;
* dejar trazabilidad de decisiones de segmentación, características y modelado con métricas de referencia;
* servir como guía cronológica para la lectura de la bitácora técnica.

## Vista general

| *Sprint* o bloque | Resultado principal |
|---|---|
| *Sprint* 0 | Definición de alcance con INTA y acta aprobada |
| *Sprint* 1 | Configuración técnica (*Python* + *DVC* + *uv*) y arquitectura de datos |
| *Sprint* 2 | Ingesta del primer conjunto real y controles de consistencia |
| *Sprint* 3 | Clasificación operativa (0, 2 y 7) y normalización con altura sobre el suelo |
| *Sprint* 4 | Rasterización *DTM* y *DSM* y mejoras de robustez |
| *Sprint* 5 | Segmentación *VWF* y *watershed*, validación formal y resumen por sitio |
| *Sprint* 6 | Extracción de características estructurales y espectrales RGB (HU5 y HU6) |
| *Sprint* 7 | Estudio de ablación RGB con validación en cinco particiones |
| *Sprint* 8 | Líneas de base tabulares y *PointNet++* por grupos ecológicos (HU7) |
| *Sprint* 9 | Borrador por especie y prueba externa sin fuga (HU8) |
| *Sprint* 10 | Análisis de errores, reporte consolidado y explicabilidad con *SHAP* |
| *Sprint* 11 | Wiki con *Sphinx*, bitácora punta a punta y cierre de tesis |

---

## *Sprint* 0 (planificación)

### Entregables

- Acta del proyecto aprobada.
- Alineación con partes interesadas (INTA y dirección académica).
- Definición inicial de entregas de datos de campo.

### Decisiones clave

- Enfoque por etapas reproducibles con trazabilidad documental.
- Objetivo técnico: detección de árbol individual como requisito previo a clasificación de especie.

---

## *Sprint* 1 (configuración y exploración)

### Entregables

- Estructura de repositorio y *pipeline* base.
- Análisis exploratorio inicial sobre conjuntos de demostración y herramientas en *R* y *Python*.
- Integración con *DVC* y remotos.

### Decisiones clave

- *Stack* definitivo: *Python* con *PDAL* y *laspy* más *DVC* y *uv*.
- Patrón de reportes *JSON* por etapa para entrega y aseguramiento de calidad.

---

## *Sprint* 2 (ingesta real)

### Entregables

- *Pipeline* de ingesta de punta a punta sobre `IA LIDAR Data 001.las`.
- Reconciliación entre `Copa.shp` y `Arboles.shp`.
- Reportes de *denoise*, etiquetas y consistencia en `data/06_reporting`.

### Riesgos y bloqueadores resueltos

- Corrección de sistema de referencia a EPSG:5346.
- Identificador huérfano en árbol 48 documentado sin bloquear el *pipeline*.

---

## *Sprint* 3 (clasificación y normalización)

### Entregables

- Etapa `classify_ground_veg` con contrato estable de salida.
- Auditoría de línea de base de suelo (`ground_baseline_report.json`).
- Normalización con altura sobre el suelo con autodetección para teselas ya normalizadas.

### Decisiones clave

- Reutilizar clasificación de proveedor (INTA) en lugar de reclasificar desde cero.
- Separar estado `WARNING` de `ERROR` para robustez operativa.

---

## *Sprint* 4 (rasterización)

### Entregables

- *DTM* por interpolación con red irregular de triángulos.
- *DSM* por *max-Z binning* con relleno de huecos.
- Limpieza automática de intermedios clasificados.

### Resultados

- *DTM*: 52 con `OK` y 2 con `WARNING` (bordes).
- *DSM*: 54 con `OK`.

---

## *Sprint* 5 (segmentación y consolidación)

### Entregables

- Migración de *LMF* con media por tesela a *VWF* por píxel y *watershed*.
- Validación formal contra `Copa.shp`.
- Consolidación de identificadores globales y deduplicación de bordes.
- Producto final `trees.gpkg` y resumen por sitio.

### Evolución de métricas (validación formal)

| Versión | Exhaustividad | Precisión | F1 |
|---|---:|---:|---:|
| v1 (*LMF* con media por tesela) | 0,9574 | 0,3169 | 0,4762 |
| v2 (*VWF* y *watershed*) | 0,8511 | 0,7843 | 0,8163 |

### Hitos cuantitativos

- 2.671 árboles detectados antes de deduplicación.
- 2442 árboles únicos en salida consolidada.

---

## *Sprint* 6 (características HU5 y HU6)

### Entregables

- Etapa `extract_features` con 27 variables estructurales y control de calidad en `features_qc_report.json`.
- Etapa `integrate_rgb` con 84 variables espectrales y control en `rgb_qc_report.json`.
- Tabla `tree_features_with_rgb.parquet` con 2442 filas y 113 columnas y diccionario en `features_dictionary.yaml`.
- Corrección de preservación de RGB en teselado (formato siete) y en *denoise* (`extra_dims` en `all`).

### Métricas

- 2442 de 2442 árboles con RGB válido, con 0,12 por ciento de valores faltantes y estado `OK`.

---

## *Sprint* 7 (ablación HU6)

### Entregables

- Etapa `train_model` con estudio entre solo estructural y estructural más RGB.
- Reporte `ablation_report.json` y `consolidated_report.json` con sección de ablación.

### Resultados consolidados de septiembre de 2026

| Métrica | Solo estructural | Estructural más RGB |
|---|---|---|
| *macro-F1* | 0,7238 con desvío 0,2613 | 0,5575 con desvío 0,1968 |
| Exactitud | 0,7905 | 0,7524 |
| Cantidad de características | 27 | 111 |

Variación de menos 16,63 puntos, por debajo del umbral de 2 puntos, por lo que `rgb_accepted` resulta falso. La alta dimensionalidad con 38 muestras domina y se reporta como hallazgo no canónico para revalidación con más datos.

---

## *Sprint* 8 (HU7 por grupos ecológicos)

### Entregables

- Etapas `spatial_join` con 38 vínculos a 7,0 metros y `spatial_split` con tres particiones contiguas en Y.
- `train_baselines` por grupo con *Random Forest*, *XGBoost* y *LightGBM* y `tune_baselines` con 50 ensayos.
- `train_pointnet` con *PointNet++* con 2.048 puntos y capas ocultas `32 64 128 256`.

### Resultados

- HU7 por grupo con dos clases y validación cruzada espacial en tres particiones: *Random Forest* tuneado con 275, 16 y 6 con 0,705 y desvío 0,109 y prueba externa con 0,580 y matriz `[[3, 5], [0, 4]]`.
- *PointNet++* por grupo con 0,567 y desvío 0,044, por debajo del tabular con 38 muestras.
- Taxonomía con `config/taxonomy.yaml` con 23 dominantes y 15 subdominantes.

---

## *Sprint* 9 (HU8 borrador por especie)

### Entregables

- `train_baselines_especie` y `pointnet_results_especie` con cinco clases (22 SCLO, 9 CAPA, 5 ASQU, 1 HAIM y 1 ANCO).
- `evaluate_holdout` con partición 26 para entrenamiento y 12 para prueba sin fuga.

### Resultados

- HU8 por especie: *Random Forest* tuneado con 425, 14 y 8 con 0,544 y desvío 0,059 y prueba externa con 0,611 no representativa por ausencia de HAIM y ANCO en prueba.
- Informe `HU8_factibilidad.md` con plan de muestreo hacia al menos 58 muestras.

---

## *Sprint* 10 (reportes, errores y *SHAP*)

### Entregables

- `generate_consolidated_report` con `consolidated_report.json` y figuras de matrices.
- `analyze_errors` con `error_map.png` y `error_scatter_height_area.png`.
- `explain_shap_grupo` con *TreeSHAP* sobre *Random Forest* con 38 por 111, `shap_values.parquet` con 80 kilobytes, `shap_beeswarm.png` con 152 kilobytes y `shap_bar.png` con 51 kilobytes.

### Hallazgos

- Partición dos norte concentra errores con tesela (4, 3) con 67 por ciento en tres casos.
- *SHAP* medio absoluto: `saturation_mean` con 0,029, `intensity_cv` con 0,026 y `height_m` con 0,022.

---

## *Sprint* 11 (wiki y cierre)

### Entregables

- Wiki navegable con *Sphinx* con *myst-parser*, *sphinx-design* y tema *Furo*, con 13 páginas de bitácora y tres informes.
- `docs/conf.py` con `myst_enable_extensions` y `sphinxcontrib.mermaid` para diagramas.
- Bitácora punta a punta con metodología, referencias cruzadas y guía de operación.

### Criterios de cierre

- `uv run --with sphinx --with myst-parser --with sphinx-design --with furo --with sphinxcontrib-mermaid sphinx-build -b html docs docs/_build/html` sin errores.
- `uv run dvc status` en `Data and pipelines are up to date` para etapas reproducibles.

---

## Lecciones de gestión técnica

1. El patrón de *sentinels* en *JSON* evita acoplamientos frágiles entre etapas.
2. Las decisiones de estado (`OK`, `WARNING` y `ERROR`) impactan tanto como el algoritmo.
3. La deduplicación entre teselas debe tratarse como parte del núcleo del *pipeline*.
4. Documentar decisiones en paralelo al código acelera la escritura de tesis.
5. La validación cruzada espacial y la prueba externa sin fuga resultan imprescindibles con pocas muestras.

---

## Referencias

- [metodologia.md](metodologia.md)
- [design_decisions.md](design_decisions.md)
- [../01_ingestion/metodologia.md](../01_ingestion/metodologia.md)
- [../04_segmentation/metodologia.md](../04_segmentation/metodologia.md)
- [../08_model/metodologia.md](../08_model/metodologia.md)
- [../09_pointnet/metodologia.md](../09_pointnet/metodologia.md)

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
