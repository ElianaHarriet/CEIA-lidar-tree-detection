# Análisis de resultados y matrices de confusión: HU7 por grupo y HU8 por especie

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.
> Con 38 muestras a 7,0 metros: 23 del grupo dominante y 15 del subdominante, con 22 SCLO, 9 CAPA, 5 ASQU, 1 HAIM y 1 ANCO. Evaluación con reporte consolidado, *micro-F1*, precisión y exhaustividad.

## Introducción

Este documento resume el desempeño de los modelos entrenados para HU7 por grupos ecológicos y HU8 por especie como borrador. El propósito, con base en la planificación de octubre de 2025, es validar si la clasificación por grupo alcanza un nivel operativo para INTA Yuto y por qué la clasificación por especie requiere más datos. Para facilitar la lectura no técnica: *macro-F1* es el promedio no ponderado de la medida *F1* por clase; *micro-F1* es el promedio ponderado por cantidad de casos; precisión indica cuántos de los predichos como una clase realmente pertenecen a esa clase; exhaustividad indica cuántos de los casos reales fueron recuperados; y la matriz de confusión muestra los aciertos en la diagonal y los errores fuera de ella.

La evaluación combina validación cruzada espacial con tres particiones contiguas en Y, una prueba externa de 26 casos para entrenamiento y 12 para prueba sin fuga en una zona desconocida para el modelo, apartada exclusivamente para prueba al norte del predio, y el entrenamiento sobre las 38 muestras como referencia. La métrica primaria es *macro-F1* y las secundarias son *micro-F1*, precisión, exhaustividad y exactitud balanceada.

![Mapa de errores espaciales](../assets/error_map.png)
*Mapa de errores en la prueba externa. Cada punto corresponde a un árbol de prueba; el color indica acierto o error del modelo.*

## 1. Resumen ejecutivo

| HU | Nivel | Cantidad | Clases | Modelo con mejor validación cruzada en tres particiones | *macro-F1* en validación cruzada | Prueba externa con doce casos | Estado respecto del plan |
|---|---|---|---|---|---|---|---|
| HU7 | grupo con dominante y subdominante | 38 | dos | *Random Forest* con 111 características y parámetros 275, 16 y 6 con `balanced_subsample` | 0,705 con desvío 0,109 | 0,580 con matriz `[[3, 5], [0, 4]]` | cumple 0,50 y queda a 0,005 del 0,70 aspirado para familia, defendible con 38 muestras |
|  |  | 38 | dos | *Random Forest* con diez características anidadas | 0,59 | 0,58 | exploratorio con fuga |
|  |  | 38 | dos | *PointNet++* ajustado con 2.048 puntos y capas `32 64 128 256` | 0,567 con desvío 0,044 | 0,400 | por debajo de tabular |
| HU8 | especie con cinco clases | 38 | cinco | *Random Forest* tuneado con 425, 14 y 8 | 0,544 con desvío 0,059 | 0,611 con ocho SCLO, tres ASQU y un CAPA en prueba, sin HAIM ni ANCO | cumple 0,50 de HU8, no alcanza 0,60 aspirado; se mantiene como borrador con plan de muestreo |
|  |  | 38 | cinco | *XGBoost* | 0,452 con desvío 0,152 | 0,647 |  |
|  |  | 38 | cinco | *PointNet++* | 0,137 con desvío 0,014 | 0,14 |  |

Canónico para tesis en HU7: 0,705 con desvío 0,109 y 111 características con 50 ensayos queda como `consolidated_report.json` con `baseline_rf` 0,705. El valor de 0,78 con diez características queda fuera por fuga, ya que el *ranking* se calculó sobre las 38 muestras completas. El plan preveía 120 árboles, que no se alcanzó; con 38 muestras el techo honesto se ubica cerca de 0,70.

## 2. HU7 por grupo con dos clases

### 2.1 Métricas por partición con Random Forest 275, 16 y 6 y 111 características

| Partición | Casos en validación | *macro-F1* | *F1* por clase con dominante y subdominante | Matriz con filas reales y columnas predichas |
|---|---|---|---|---|
| cero | 13 con nueve y cuatro | 0,69 | 0,71 y 0,67 | partición sur, con mejor desempeño |
| uno | 13 con seis y siete | 0,85 | 0,86 y 0,83 | partición centro, más balanceada |
| dos | 12 con ocho y cuatro | 0,58 | 0,55 y 0,62 | partición norte con prueba externa más difícil y matriz `[[3, 5], [0, 4]]`, con cinco dominantes predichos como subdominantes |

Media en validación cruzada: 0,705 con desvío 0,109, *micro-F1* 0,711, precisión 0,875 para dominante y 0,591 para subdominante, exhaustividad 0,609 para dominante y 0,867 para subdominante, y confusión total `[[14, 9], [2, 13]]`. El error principal corresponde a nueve dominantes predichos como subdominantes, que refleja copas altas confundidas con intermedias.

Prueba externa 26 y 12 con la partición dos como prueba: 0,580 con precisión 1,0 para dominante y 0,444 para subdominante, exhaustividad 0,375 para dominante y 1,0 para subdominante, y matriz `[[3, 5], [0, 4]]`, con cinco dominantes predichos como subdominantes, lo que indica menor generalización al norte respecto de la media de validación cruzada. Entrenamiento sobre 38 muestras: 0,972 con precisión 0,958 para dominante y 1,0 para subdominante y matriz `[[23, 0], [1, 14]]`, que se usa solo como referencia de sobreajuste.

*PointNet++* por grupo: 0,567 con desvío 0,044 y particiones en 0,567, 0,513 y 0,621, con matrices como `[[8, 1], [3, 1]]`, por debajo del tabular, lo que confirma que con 38 muestras el modelo tridimensional no supera al tabular.

![Importancia SHAP por grupo](../assets/shap_beeswarm.png)
*Gráfico de importancia con SHAP. Cada punto es un árbol; el color indica el valor de la característica y la posición horizontal indica el aporte a la predicción. Valores positivos empujan hacia subdominante y negativos hacia dominante.*

### 2.2 Importancia de características y *SHAP* con Random Forest y 111 características

Los cinco valores más altos de *SHAP* medio absoluto, que corresponde a *SHapley Additive exPlanations*, son `saturation_mean` con 0,03, `intensity_cv` con 0,03, `height_m` con 0,02, `h_p95` con 0,02 y `h_mean` con 0,02, frente a importancia de Gini con 0,07, 0,06 y 0,06. *SHAP* corrige el sesgo de `height_m` como variable continua; la ganancia de *XGBoost* con `saturation_mean` en 0,11 confirma el hallazgo. El aporte estructural suma 0,21 con media por característica de 0,0077 contra RGB con 0,20 y media de 0,0024. La fuente combina `baseline_results_grupo/rf_metrics.json` y `shap_grupo`.

### 2.3 Errores típicos según el plan sección 8.5

* dominante a subdominante con nueve casos en validación cruzada y cinco en prueba externa: falsos positivos de subdominante y falsos negativos de dominante con cinco sobre doce en prueba externa, con emergentes entre 15 y 20 metros en 62 por ciento de ocho casos, área cercana a 380 metros cuadrados, densidad entre 150 y 220 en 44 por ciento de nueve casos, y concentración en la prueba externa de doce casos y en validación cruzada de 38 casos con `cv_errors.gpkg` de 96 kilobytes y tesela (4, 3) con 67 por ciento en tres casos;
* subdominante a dominante con dos casos en validación cruzada y cero en prueba externa: CAPA y ASQU altos con `height_m` y `area_m2` grandes;
* patrón espacial: la partición dos norte concentra subdominante con CAPA y acumula más errores de dominante a subdominante, con `error_map` de 48 kilobytes para doce casos y `scatter` de 43 kilobytes.

## 3. HU8 por especie con cinco clases

Distribución: 22 SCLO, 9 CAPA, 5 ASQU, 1 HAIM y 1 ANCO.

### 3.1 Métricas por partición con Random Forest 425, 14 y 8 ajustado

| Partición | Casos en validación | *macro-F1* | *F1* por clase con ANCO, ASQU, CAPA, HAIM y SCLO | Comentario |
|---|---|---|---|---|
| cero | 13 | 0,42 | 0,0, 0,3, 0,65, 0,0 y 0,86 | HAIM con un caso en entrenamiento y cero en validación |
| uno | 13 | 0,54 | 0,0, 0,4, 0,5, 0,0 y 0,93 | ANCO con un caso en validación y HAIM sin presencia |
| dos | 12 | 0,61 | 0,0, 0,4, 0,5, 0,0 y 0,93 | prueba externa con ocho SCLO, tres ASQU y un CAPA |

Media en validación cruzada: 0,54 con confusión `[[0, 1, 0, 0, 0], [0, 2, 2, 0, 1], [0, 0, 7, 0, 2], [0, 0, 1, 0, 0], [0, 1, 2, 0, 19]]`. La confusión principal es SCLO contra CAPA, con dos CAPA predichos como SCLO y un SCLO predicho como CAPA o ASQU, que refleja similitud en `height_m` y `h_p90` entre Fabaceae y Anacardiaceae.

Prueba externa 26 y 12: 0,61 con matriz `[[0, 0, 0, 0, 0], [0, 1, 2, 0, 0], [0, 0, 1, 0, 0], [0, 0, 0, 0, 0], [0, 1, 0, 0, 7]]`, sin HAIM ni ANCO en prueba, por lo que el valor resulta más alto que la media de validación cruzada.

*PointNet* por especie: 0,14 final con particiones en 0,13, 0,15 y 0,13 y matriz casi diagonal en SCLO; con cinco clases y una muestra por clase rara, el modelo no resulta aprendible.

### 3.2 Por qué no alcanza 0,60 de forma estable

El plan en HU8 línea 678 exige un mínimo por especie prioritaria dentro de las seis categorías; en su defecto se entrega análisis de factibilidad y plan de muestreo. Con una muestra para HAIM y ANCO, la *macro-F1* incluye dos ceros que arrastran el promedio a 0,54, aunque SCLO alcance 0,86 y CAPA 0,65. La prueba externa en 0,61 no resulta representativa porque la prueba no contiene las especies raras. Para un valor estable por encima de 0,60 se requiere al menos diez muestras para HAIM y ANCO, según `HU8_factibilidad.md` línea 4 con plan de muestreo.

## 4. Comparativa entre modelos

* el orden con 38 muestras es tabular con *Random Forest*, luego *XGBoost*, luego *LightGBM* y luego *PointNet++* en ambos niveles; el tabular gana con pocas muestras y *PointNet++* requiere al menos cien muestras por clase;
* el ajuste con 50 ensayos aporta 0,06, con grupo de 0,64 a 0,705 y especie de 0,424 a 0,544, con `balanced_subsample` como clave para el desbalance;
* RGB ya se encuentra incluido en las 111 características y `saturation_mean` en el primer lugar confirma el aporte, validado en ablación con 0,7238 contra 0,5575, con variación de menos 16,63 puntos según `consolidated_report.json`.

## 5. Reproducibilidad

Para reproducir los resultados desde `forest_lidar_pipeline/`:

```bash
# HU7 por grupo; para HU8 cambiar --taxonomy-level a especie y --output-dir a ..._especie
uv run python steps/08_model/train_baselines.py --taxonomy-level grupo --output-dir data/06_reporting/baseline_results_grupo
uv run python steps/08_model/tune_baselines.py --taxonomy-level grupo --output-dir data/06_reporting/tuning_results_grupo
uv run python steps/09_pointnet/train.py --taxonomy-level grupo --output-dir data/06_reporting/pointnet_results
uv run python steps/08_model/evaluate_holdout.py --taxonomy-level grupo --output-path data/06_reporting/holdout_grupo_111_tuned.json
# exportaciones
uv run python steps/08_model/predict_species.py --model-dir data/06_reporting/baseline_results_grupo --output-dir data/06_reporting/species_predictions
uv run python steps/08_model/export_predictions.py --predictions-path data/06_reporting/species_predictions/predictions.csv --geometries-path data/06_reporting/trees.gpkg --output-path data/06_reporting/species_predictions.gpkg
```

Antes de ejecutar, verificar que `params.yaml` define `train.taxonomy.level` y que `config/taxonomy.yaml` contiene los mapeos de especie a familia y grupo. El archivo `forest_lidar_pipeline/pyproject.toml` organiza las dependencias en grupo principal con `scikit-learn`, `xgboost`, `lightgbm`, `torch` y `pyarrow`, y en grupo de desarrollo y documentación con `pytest` y `sphinx` para esta wiki. La instalación se realiza con `uv sync --all-groups`.

Las etapas DVC asociadas son `train_baselines` con sufijo `_especie`, `train_pointnet` con sufijo `_especie`, `evaluate_holdout` y el parámetro `train.taxonomy.level` en `params.yaml`.

## 6. Limitaciones y próximos pasos

* datos: 38 muestras a 7,0 metros, que recupera cuatro etiquetas reales respecto de 5,0 metros, con el árbol 48 no recuperable por geometría nula. Para HU8 estable, priorizar en campo parcelas con HAIM y ANCO de las familias Bignoniaceae y Fabaceae en el pedemonte norte donde hoy faltan, con *GNSS* *RTK* por debajo de un metro;
* modelos: mantener la línea de base con 111 características como canónica en 0,705 y reservar diez características solo como exploratorio; *PointNet++* permanece como secundario hasta contar con al menos diez muestras por clase;
* entregables HU8: `baseline_results_especie`, `pointnet_results_especie`, `species_predictions_especie.gpkg` con `predicted_las_especie`, `holdout_especie_111.json` y `HU8_factibilidad.md` con `lab/HU8_especie_borrador.ipynb` (borrador, no entregable Charter §4) ya disponibles en `main`.

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
