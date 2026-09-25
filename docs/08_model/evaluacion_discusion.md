# Evaluación y discusión: HU7 por grupo y HU8 por especie

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.
> Síntesis en texto para la memoria, con base en el *sprint* 11 de generación de reportes, análisis de errores y *SHAP* por grupo, con 38 muestras a 7,0 metros, reporte consolidado, análisis de errores y `shap_grupo`.

## Introducción

Este documento sintetiza la evaluación del sprint 11, que consolida métricas, analiza errores y explica el modelo con *SHAP*, que corresponde a *SHapley Additive exPlanations*. El propósito es responder si HU7 por grupos ecológicos alcanza un nivel operativo para INTA Yuto y por qué HU8 por especie permanece como borrador. Para facilitar la lectura no técnica: *macro-F1* es el promedio no ponderado de la medida *F1* por clase; precisión indica aciertos entre los predichos como una clase; exhaustividad indica aciertos entre los casos reales; y la matriz de confusión muestra aciertos en la diagonal y confusiones fuera de ella.

El caso de estudio comprende 38 árboles vinculados a 7,0 metros, con 23 del grupo dominante y 15 del subdominante, y 2442 árboles segmentados para predicción. La evaluación combina validación cruzada espacial con tres particiones contiguas en Y y una prueba externa de 26 casos para entrenamiento y 12 para prueba en una zona desconocida para el modelo, apartada exclusivamente para prueba al norte del predio, sin fuga de hiperparámetros. Las dependencias se concentran en `forest_lidar_pipeline/pyproject.toml` con `scikit-learn`, `xgboost`, `lightgbm`, `shap` y `pyarrow` en el grupo principal, y `sphinx` con `myst-parser` para esta wiki.

![Mapa de errores en la prueba externa](../assets/error_map.png)
*Mapa de errores en la prueba externa con doce casos. Cada punto es un árbol de prueba; el color indica acierto o error. La partición norte concentra la mayoría de los errores.*

## 1. Reporte consolidado

### 1.1 HU7 por grupo con dos clases

El mejor resultado para HU7 corresponde a *Random Forest* con 111 características y parámetros 275, 16 y 6 con `balanced_subsample`:

* validación cruzada espacial con tres particiones: *macro-F1* 0,705 con desvío 0,109, *micro-F1* 0,711, precisión 0,875 para dominante y 0,591 para subdominante, exhaustividad 0,609 para dominante y 0,867 para subdominante, y matriz `[[14, 9], [2, 13]]`;
* prueba externa con 26 y 12 al norte: 0,580 con precisión 1,0 para dominante y 0,444 para subdominante, exhaustividad 0,375 para dominante y 1,0 para subdominante, y matriz `[[3, 5], [0, 4]]`;
* entrenamiento sobre 38 muestras como referencia de sobreajuste: 0,972 con matriz `[[23, 0], [1, 14]]`.

La validación espacial contigua en Y resulta clave porque la partición norte es más difícil, con ocho dominantes y cuatro subdominantes, frente a la partición centro con 0,845. La variabilidad con desvío 0,109 se reporta de forma explícita y refleja heterogeneidad norte y sur, no inestabilidad del *pipeline*.

### 1.2 HU8 por especie con cinco clases

HU8 por especie cuenta con 22 SCLO, 9 CAPA, 5 ASQU, 1 HAIM y 1 ANCO:

* validación cruzada espacial con tres particiones: *macro-F1* 0,54 con desvío 0,06, *micro-F1* 0,71, precisión 0,0 para ANCO, 0,50 para ASQU, 0,58 para CAPA, 0,0 para HAIM y 0,86 para SCLO;
* prueba externa con 26 y 12: 0,61 con ocho SCLO, tres ASQU y un CAPA en prueba y cero casos de HAIM y ANCO, por lo que el valor no resulta representativo.

Con una muestra para HAIM y ANCO, la *macro-F1* incluye dos ceros no aprendibles y el resultado se mantiene como borrador con `HU8_factibilidad` y requisito de al menos 58 muestras totales para estabilidad.

## 2. Errores y patrones espaciales

### 2.1 Tipificación de falsos positivos y falsos negativos

El análisis une `fold_assignments.csv` con `trees.gpkg` y `holdout_grupo_111_tuned.json` en `error_analysis/errors.csv` con doce casos de prueba externa, `error_by_tile.csv`, `error_report.json`, `error_map.png` con coordenadas x e y y `error_scatter_height_area.png`.

* dominante a subdominante con cinco casos sobre doce en prueba externa: falsos positivos de subdominante y falsos negativos de dominante, con emergentes entre 15 y 20 metros en 62 por ciento de ocho casos, sin errores entre 12 y 15 metros ni entre 20 y 50 metros, lo que indica confusión entre emergentes medios e intermedios;
* densidad entre 150 y 220 en 44 por ciento de nueve casos y entre 220 y 300 en 33 por ciento de tres casos, sin poder discriminante claro;
* tesela (4, 3) con 67 por ciento de error en tres casos al norte, donde se concentra subdominante con CAPA;
* en validación cruzada con 38 casos, ese mismo patrón de cinco dominantes a subdominantes se repite en `cv_errors.gpkg` de 96 kilobytes;
* por especie, ASQU a CAPA con dos casos y SCLO a ASQU con un caso, con confusión SCLO contra CAPA por similitud en `height_m` y `h_p90` entre Anacardiaceae y Rubiaceae.

### 2.2 Umbrales de decisión

El Random Forest usa `argmax` con umbral 0,5 sin ajuste post hoc y sin calibración, dado que 38 muestras resultan insuficientes para una calibración confiable, según lo previsto en el plan sección 8.5 línea 961.

## 3. Explicabilidad con *SHAP* por grupo

El análisis con *TreeSHAP* sobre *Random Forest* con 38 por 111 genera `shap_values.parquet` de 38 por 111 y 80 kilobytes, `shap_rank.csv`, `importance_comparison.csv`, `permutation` con 50 repeticiones sobre la prueba externa de doce casos y `shap_by_group.json` con aporte estructural contra RGB, además de `shap_beeswarm.png`, `shap_bar.png` con 51 kilobytes y gráficos de dependencia.

Principales hallazgos:

* *SHAP* medio absoluto para subdominante: `saturation_mean` con 0,029, `intensity_cv` con 0,026 y `height_m` con 0,022, frente a importancia de Gini con 0,07, 0,06 y 0,06. *SHAP* corrige el sesgo de `height_m` como variable continua;
* ganancia de *XGBoost* con `saturation_mean` en 0,11 confirma el hallazgo del plan sección 8.5 para *Random Forest* y *XGBoost*;
* aporte estructural con suma 0,21 y media por característica 0,0077 contra RGB con 0,20 y media 0,0024: RGB aporta pero no domina;
* permutación honesta con 50 repeticiones sobre la prueba externa de 0,580 con `height_m` en 0,06;
* gráfico de enjambre con dominante en valores negativos de *SHAP* y gráfico de barras con *ranking* consistente;
* dependencia de `saturation_mean` con umbral cercano a 0,15 que separa grupos, con *cluster* entre 15 y 19 metros y 380 metros cuadrados en `error_scatter`.

## 4. Discusión

El mejor resultado de 0,705 queda a 0,005 del umbral de 0,70 previsto para familia y resulta defendible con 38 muestras frente a las 120 previstas en el plan. La prueba externa en 0,580 muestra menor generalización al norte respecto de la media de validación cruzada, lo que se explica por el desbalance geográfico en Y. *PointNet++* con 0,567 permanece por debajo del tabular con menos de 50 muestras, lo que confirma que el modelado tabular gana con pocos datos. RGB ya se encuentra integrado en las 111 características y `saturation_mean` en el primer lugar valida el criterio de HU6, aunque la ablación consolidada muestra variación de menos 16,63 puntos por sobreajuste con 38 muestras.

Para HU8, HAIM y ANCO con una muestra exigen un plan de muestreo hacia al menos 58 muestras totales, con diez casos adicionales de HAIM y ANCO con *GNSS* *RTK* por debajo de un metro en el pedemonte norte, para alcanzar 0,60 de forma estable según `HU8_factibilidad.md`.

## 4b. Varianza por semillas

El Charter exige reporte de varianza por semillas, no solo entre pliegues. Se ejecutó RF tuneado con semillas 42, 1, 7 y 123 (`data/06_reporting/seed_variance_report.json`): grupo 0,682 de media con desvío 0,037 (por semilla: 0,7054, 0,6466, 0,6466, 0,7298); especie 0,457 con desvío 0,052 (0,5438, 0,4409, 0,4028, 0,4411). Conclusión: HU7 es limítrofe según la semilla (dos de cuatro corridas bajo 0,70) y HU8 es inestable, lo que refuerza el plan de muestreo. Reproducir con `steps/08_model/train_baselines.py` variando `--seed` (configs de `train.final_eval` en `params.yaml`).

## 5. Entregables

Los entregables asociados a esta evaluación son:

* `consolidated_report.json` con 20 kilobytes y `consolidated_report.md` con 5,0 kilobytes;
* `error_analysis/errors.gpkg` con 96 kilobytes;
* `shap_grupo/shap_values.parquet` con 80 kilobytes;
* `species_predictions.gpkg` con 492 kilobytes y 2442 árboles;
* `predicted_las/` con 2.443 archivos LAZ.

La reproducción se realiza con `dvc repro` para `consolidated_report`, `error_analysis` y `shap_grupo`, con detalle prolijo para capítulos cuatro y cinco en `docs/08_model/analisis_HU7_HU8.md` línea 20. Las fuentes primarias son `forest_lidar_pipeline/data/06_reporting/consolidated_report/consolidated_report.md`, `error_analysis/error_report.md`, `shap_grupo/shap_report.md` y `HU8_factibilidad.md`.

## 6. Cómo reproducir

Antes de ejecutar, verificar que `params.yaml` define `train.taxonomy.level` y `train.gpu_available`, y que `config/taxonomy.yaml` contiene los mapeos de especie a familia y grupo. La instalación usa `uv sync --all-groups` desde `forest_lidar_pipeline/`, que instala el grupo principal y el de desarrollo y documentación según `pyproject.toml`.

Comandos de referencia:

```bash
uv run dvc repro consolidated_report
uv run dvc repro error_analysis
uv run dvc repro shap_grupo
uv run python steps/08_model/evaluate_holdout.py --taxonomy-level grupo --output-path data/06_reporting/holdout_grupo_111_tuned.json
```

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
