# HU8: informe de factibilidad a nivel de especie (cinco clases, n en 38)

> Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.
> Integrado en `main` tras la rama `hu8-especie`.
> Datos: `fold_assignments.csv` con 38 filas (SCLO 22, CAPA 9, ASQU 5, HAIM 1 y ANCO 1) con `max_distance_m` en 7,0 metros (frente a 34 con 5,0 metros, con cuatro vínculos adicionales: dos CAPA y dos SCLO). Grupo con 23 dominantes y 15 codominantes.

## Introducción

Este documento evalúa la factibilidad de la clasificación a nivel de especie con cinco clases y entrega el plan de muestreo para INTA Yuto. El propósito del proyecto, con base en la planificación acordada en octubre de 2025, es dotar al equipo técnico de una herramienta automatizada que permita clasificar especies arbóreas a partir de nubes de puntos *LiDAR*, que corresponde a *Light Detection and Ranging*, y datos de campo. Con 38 árboles vinculados a 7,0 metros, HAIM y ANCO con una muestra no resultan aprendibles y HU8 se mantiene como borrador.

## Objetivos y criterios

* verificar si HU8 por especie alcanza los umbrales del acta con 38 muestras;
* reportar métricas con spatial cross-validation sin fuga y prueba externa;
* dejar plan de muestreo con criterio de parada reproducible.

## 1. Condición de datos frente al acta HU8

El acta HU8 exige un mínimo de muestras por especie prioritaria dentro de seis categorías; en su defecto se entrega análisis de factibilidad con plan de muestreo y curación.

| Especie | n | Estado | Comentario |
|---|---|---|---|
| SCLO (quebracho colorado, *Anacardiaceae*) | 22 | suficiente | Suficiente para validación cruzada con tres particiones y prueba externa |
| CAPA (guayacán, *Fabaceae*) | 9 | limitado | Tres particiones con tres por validación, justo |
| ASQU (quebracho blanco, *Apocynaceae*) | 5 | mínimo | Uno a dos por validación, alta varianza |
| HAIM (lapacho, *Bignoniaceae*) | 1 | insuficiente | Un solo ejemplar en partición cero, F1 en 0 en dos particiones |
| ANCO (cebil, *Fabaceae*) | 1 | insuficiente | Idéntico a HAIM, F1 en 0 |

**Conclusión de factibilidad:** con n en 1, HAIM y ANCO no son aprendibles con spatial cross-validation (`train_model.py` línea 76 filtra menos que tres particiones en `evaluate_cv` pero `evaluate_spatial_cv` las mantiene y dan F1 en 0). El acta se cumple entregando este informe y plan, sin exigir *macro-F1* mayor o igual que 0,60 en estas dos clases.

## 2. Métricas HU8 (mismos modelos y evaluación que HU7, solo `taxonomy_level`)

**Spatial cross-validation con tres particiones contiguas en Y** (`train_baselines_especie` y `pointnet_results_especie`, mismos `params.yaml` con `train.spatial_split` que HU7):

| Modelo | *macro-F1* | Desvío | Exactitud balanceada | Cantidad de clases | Fuente |
|---|---|---|---|---|---|
| *Random Forest* por defecto con 100, 10 y 2 | 0,424 | 0,06 | 0,42 | cinco | `baseline_results_especie/rf_metrics.json` |
| ***Random Forest* tuneado con 425, 14 y 8 con *balanced* y 50 ensayos** | **0,544** | 0,059 | 0,73 | cinco | `tuning_results_especie/summary.json` |
| *XGBoost* por defecto | 0,452 | 0,20 | 0,48 | cinco | corrida histórica, no la que produce el pipeline |
| *XGBoost* tuneado con 175, 11 y 0,32 | 0,524 | no aplica | no aplica | cinco |  |
| *LightGBM* | 0,226 | 0,049 | 0,31 | cinco | `baseline_results_especie/lgbm_metrics.json` |
| *PointNet++* tuneado con 12 por 60 | 0,185 | no aplica | no aplica | cinco | `pointnet_tuning_especie/summary.json` con 1.024 puntos y capas `32 64 128 256` |
| *PointNet++* final con 60 épocas | 0,137 | 0,01 | 0,17 | cinco | `pointnet_results_especie/metrics.json` con particiones 0,13, 0,15 y 0,13 |

**F1 por clase con *Random Forest* tuneado y prueba externa con 26 para entrenamiento y 12 para prueba con `evaluate_holdout` y 0,611:** SCLO 0,93, CAPA 0,50, ASQU 0,40, HAIM 0,0 y ANCO 0,0 en `holdout_especie_111.json`. En validación cruzada completa HAIM y ANCO en 0,0 en dos particiones, por eso *macro-F1* no supera 0,60. La prueba externa con 0,611 y n de prueba en 12 (ocho SCLO, tres ASQU y un CAPA, cero HAIM y ANCO en prueba) resulta **no representativa** (prueba sin clases raras).

**Umbral del acta:** HU8 con mayor o igual que 0,50 **se cumple** con *Random Forest* tuneado con 0,544 (y prueba externa con 0,611), pero el umbral aspirado con mayor o igual que 0,60 **no** con validación cruzada honesta (0,544 menor que 0,60). Se reporta como limitación, no como fallo de *pipeline*.

## 3. Análisis de errores

* **Matriz `baseline_results_especie/rf_metrics.json`:** SCLO contra CAPA es la confusión principal (CAPA con nueve se confunde con SCLO con 22 por altura y volumen similar; ver `feature_importances` con `height_m` y `h_p90`); ASQU se separa mejor (*Apocynaceae* con `intensity_cv`).
* **Espacial:** partición uno (centro, cuatro SCLO, cuatro CAPA, dos ASQU y un ANCO) es la más difícil (*macro* 0,40 contra 0,54), indica heterogeneidad norte y sur; la spatial cross-validation resulta clave frente a aleatoria.
* ***PointNet++*:** 0,137 con cinco clases confirma que con n de 38 y una muestra por clase rara, el modelo tridimensional no aporta sobre tabular.

## 4. Plan de muestreo y curación para INTA (para alcanzar n mayor o igual que diez por especie prioritaria)

**Objetivo:** pasar de n en 38 (una HAIM y una ANCO) a n mayor o igual que 58 para que cada partición tenga al menos tres casos de cada especie prioritaria y *macro-F1* resulte estable. El incremento de 20 muestras se distribuye como diez HAIM y diez ANCO: cada una pasa de una a once.

**Justificación de n en 58:** con cinco clases y tres particiones contiguas en Y, se requieren al menos diez muestras de cada especie prioritaria —HAIM y ANCO, las dos insuficientes— para asegurar tres a cuatro casos por partición y estimar *macro-F1* con desvío por debajo de 0,10. HAIM y ANCO con una cada una requieren diez adicionales cada una para llegar a once y superar el filtro de rareza de cinco muestras. CAPA con nueve y ASQU con cinco quedan fuera del incremento: la sección 1 los caracteriza como *limitado* y *mínimo* y el plan de campo prioriza HAIM y ANCO; si tras la iteración hacen falta, se sumarán en un segundo bloque. El cálculo es 38 más 20 = 58, que permite prueba externa con al menos dos por clase rara. Cada bloque de diez se basa en que el desvío actual con una muestra es no estimable y con diez el intervalo de confianza para *F1* por clase deja de incluir cero.

1. **Priorizar parcelas con HAIM y ANCO** (*Bignoniaceae* y *Fabaceae*) en pedemonte norte (particiones cero y uno) donde hoy faltan; usar `species_predictions_especie.gpkg` (CAPA 1.229, ASQU 631, SCLO 573 y ANCO nueve) para guiar campo a zonas con alta probabilidad de HAIM y ANCO según modelo actual (aunque con baja confianza, indica focos).
2. **Protocolo de curación:** remedición con *GNSS* *RTK* por debajo de un metro, foto de copa y DAP, validación cruzada con `Copa.shp` y `trees.gpkg`; subir a `data/02_external/Arboles/` y volver a ejecutar `spatial_join` con `max-distance-m` en 7,0 y `spatial_split`.
3. **Criterio de parada:** volver a entrenar `tune_baselines_especie` con 50 ensayos; si HAIM y ANCO alcanzan F1 mayor o igual que 0,40 por clase y *macro* mayor o igual que 0,60 en validación cruzada, cerrar HU8; si no, iterar.

## 5. Reproducibilidad HU8

```bash
# Líneas de base por especie (CPU)
uv run python steps/08_model/train_baselines.py --taxonomy-level especie --output-dir data/06_reporting/baseline_results_especie
uv run python steps/08_model/tune_baselines.py --taxonomy-level especie --output-dir data/06_reporting/tuning_results_especie
# PointNet++ por especie (GPU en Mendieta)
sbatch unc/tune_pointnet_especie.slurm   # 12 por 60, corto
sbatch unc/train_pointnet_especie.slurm  # 60 épocas
# Predicción y exportaciones
uv run python steps/08_model/predict_species.py --model-dir data/06_reporting/baseline_results_especie --output-dir data/06_reporting/species_predictions_especie
uv run python steps/08_model/export_predictions.py --predictions-path data/06_reporting/species_predictions_especie/predictions.csv --geometries-path data/06_reporting/trees.gpkg --output-path data/06_reporting/species_predictions_especie.gpkg
uv run python steps/08_model/evaluate_holdout.py --taxonomy-level especie --output-path data/06_reporting/holdout_especie_111.json
```

**Entregables HU8 en `main`:** `baseline_results_especie/` con `tuning_results_especie/` y `pointnet_results_especie/` con `species_predictions_especie` en *csv* y *gpkg* con `predicted_las_especie/` y `holdout_especie_111.json` y este informe. Etapas *DVC* con `train_baselines_especie` etc. en `dvc.yaml` para `dvc repro`.

## 6. Limitaciones y próximos pasos

* Con n en 1, HAIM y ANCO no son evaluables; el informe cumple el acta con análisis de factibilidad y plan.
* *PointNet++* con cinco clases no supera tabular con n menor que 50; mantener como borrador hasta n mayor o igual que diez por especie prioritaria.
* Hold-out y ajuste ya están automatizados: `create_holdout` como etapa y `make tune` para la tabla `train.baselines`, con spatial cross-validation honesta para grupo y especie con mismo código y distinto `target_col`.

*Documento actualizado en septiembre de 2026 con los resultados de la primera versión del proyecto.*
