
# Configuración

> Esta página explica dónde se configuran los parámetros del pipeline y qué librerías intervienen. El objetivo es que cada ajuste quede versionado y reproducible con un solo comando.

## Un único archivo de parámetros

El archivo `forest_lidar_pipeline/params.yaml` concentra todos los parámetros. Al modificar un valor y ejecutar `uv run dvc repro`, solo se reejecutan las etapas afectadas.

```yaml
tiling: teselado en 100 por 100 metros con solape de 15 metros (ver forest_lidar_pipeline/params.yaml)
filters: hag_nn con hag_neighbors en 8
segmentation: window_size_a en 3,0 y window_size_b en 0,75
train:
  gpu_available: false
  n_points: 2048
  batch_size: 32
  learning_rate: 0.001
  epochs: 100
  dropout: 0,7
  patience: 10
  spatial_join: {max_distance_m: 7.0}
  spatial_split: {n_folds: 3}
  ablation: threshold_pp en 2,0
  baselines:
    random_state: 42
    por_defecto: {n_estimators: 100, max_depth: 10, ...}
    grupo:
      rf:   {n_estimators: 275, max_depth: 16, ...}
      xgb:  {n_estimators: 325, max_depth: 6, ...}
      lgbm: {n_estimators: 175, max_depth: 15, ...}
    especie:
      rf:   {n_estimators: 425, max_depth: 14, ...}
  taxonomy:
    level: grupo
    mapping_path: config/taxonomy.yaml
```

El valor `max_distance_m` pasó de 5,0 a 7,0 metros. Con esa tolerancia se recuperaron cuatro árboles adicionales, dos de quebracho colorado y dos de otra especie, lo que llevó el conjunto vinculado de 34 a 38 árboles. Los pliegues espaciales se organizan en tres grupos de 13, 13 y 12 árboles con corte por coordenada norte.

## Configuración de los modelos

La tabla `train.baselines` de `params.yaml` es **la única definición** de los hiperparámetros de los modelos base. La usan las tres etapas que entrenan o evalúan un modelo:

| Etapa | Qué hace con la tabla |
|---|---|
| `train_baselines` | Entrena los tres modelos con validación cruzada espacial y guarda el modelo y las métricas |
| `evaluate_holdout_*` | Evalúa en la zona norte que el modelo no vio |
| `evaluate_train_all_*` | Evalúa sobre los 38 árboles etiquetados |

Por eso el comando de una etapa y el artefacto que produce siempre coinciden: no hay números escondidos en el comando ni en etapas congeladas. Para cambiar el comportamiento de un modelo se edita la tabla y se vuelve a correr el pipeline:

```bash
# cambiar train.baselines.grupo.rf.n_estimators y reentrenar
uv run dvc repro train_baselines
```

Los valores que hay hoy son los que encontró el ajuste de hiperparámetros (Optuna, 50 ensayos, semilla 42). El ajuste **no es una etapa del pipeline**: es una herramienta que propone valores y se copian a mano a la tabla.

```bash
make tune   # propone valores para train.baselines
```

La ablación tiene su propia configuración (`train.ablation`), a propósito: compara conjuntos de variables con un modelo constante, para que la diferencia sea por las variables y no por el ajuste de hiperparámetros.

## Taxonomía

El archivo `config/taxonomy.yaml` define cómo se agrupan las especies.

```yaml
species_to_family:
  SCLO: Anacardiaceae
  CAPA: Fabaceae
  ASQU: Apocynaceae
  HAIM: Bignoniaceae
  ANCO: Fabaceae
species_to_group:
  SCLO: Dominante
  HAIM: Dominante
  ASQU: Codominante
  ANCO: Codominante
  CAPA: Codominante
expected_species: [SCLO, CAPA, ASQU, HAIM, ANCO]
expected_groups: [Dominante, Codominante]
```

El grupo dominante reúne 23 individuos que emergen del dosel superior. El codominante reúne 15 individuos de estratos más bajos. Cambiar `level` de `grupo` a `especie` en `params.yaml` activa la clasificación en cinco clases. El archivo de taxonomía es el único lugar donde se edita la definición de grupos.

## Qué tocar según el objetivo

| Objetivo | Dónde se modifica | Qué etapa se reejecuta |
|---|---|---|
| Cambiar la tolerancia de vínculo espacial | `train.spatial_join.max_distance_m` | `spatial_join` con 38 árboles a 7,0 metros |
| Redefinir el grupo dominante | `config/taxonomy.yaml` en `species_to_group` | `train_baselines` |
| Ajustar la profundidad del Random Forest | `train.baselines.<nivel>.rf` | `train_baselines` |
| Buscar mejores hiperparámetros | `make tune` propone valores | se copian a `train.baselines` y se corre `train_baselines` |
| Usar información RGB en PointNet | `train.use_rgb` y `hidden_channels` | `train_pointnet` |
| Habilitar placa gráfica | `train.gpu_available: true` **solo dentro del cluster** (ver `unc/`); en local se deja en `false` | `train_pointnet` |
| Cambiar la partición norte y sur | `holdout_assignments.csv` y `train.baselines` | `evaluate_holdout_grupo_rf`, `evaluate_holdout_especie_rf` (y el resto de `evaluate_holdout_*`) |

## Empezar de cero

Para borrar todo lo generado y reconstruir el pipeline desde el vuelo crudo:

```bash
make clean
uv run dvc repro
```

`make clean` borra las carpetas de resultados y **conserva** las dos entradas: el vuelo LiDAR (`data/01_raw/`) y las etiquetas de campo (`data/02_external/`). Es la forma de comprobar que el pipeline se puede rehacer entero sin heredar nada de una corrida anterior.

Después de una corrida, `uv run dvc status` tiene que salir vacío: si muestra etapas pendientes, algo no quedó al día.

## Integración con DVC

El archivo `dvc.yaml` declara cada etapa con su comando, sus parámetros y sus salidas. Un ejemplo de la etapa de vínculo espacial:

```yaml
stages:
  spatial_join:
    cmd: uv run python steps/08_model/spatial_join.py --labels-path data/02_external/Arboles/Arboles.shp --apices-path data/06_reporting/trees.gpkg --output-path data/06_reporting/spatial_join.csv --max-distance-m ${train.spatial_join.max_distance_m}
    params: [train.spatial_join]
```

De este modo, al cambiar un parámetro en `params.yaml`, el comando `uv run dvc repro` detecta el cambio y reejecuta solo lo necesario. Para forzar una etapa:

```bash
uv run dvc repro spatial_join
uv run dvc repro -f train_baselines
```

## Librerías y dependencias

El archivo `forest_lidar_pipeline/pyproject.toml` declara las dependencias en dos grupos.

### Procesamiento de datos LiDAR y geoespacial

* `pdal` y `laspy[lazrs]` leen y escriben nubes de puntos en formato LAS y LAZ.
* `rasterio` genera y manipula rasters de terreno y superficie.
* `geopandas` y `shapely` gestionan geometrías y operaciones con GeoPackage y GeoJSON.
* `scipy` y `scikit-image` aplican filtros, morfología y segmentación.

### Modelado

* `scikit-learn`, `xgboost` y `lightgbm` implementan los modelos tabulares sobre las 111 variables por árbol.
* `optuna` busca hiperparámetros. En este proyecto se usaron 50 pruebas por modelo.
* `torch`, `torchvision` y `torchaudio` implementan PointNet++. Esta dependencia es opcional y solo se activa con placa gráfica.

### Reproducibilidad, tablas y visualización

* `dvc`, `dvc-task` y `dagshub` versionan datos y pipelines.
* `hydra-core` organiza la configuración.
* `pyarrow` y `pyyaml` gestionan tablas y archivos de parámetros.
* `matplotlib` y `seaborn` generan figuras para los reportes.
* `shap` calcula explicabilidad con valores SHAP.

### Documentación y pruebas

* `Sphinx` con `myst-parser` y tema `furo` genera esta wiki en GitHub Pages con búsqueda en español.
* `pytest`, `pytest-cov` e `hypothesis` ejecutan pruebas automatizadas.

La instalación con `uv sync --all-groups` descarga todas las dependencias. La primera instalación demora varios minutos. Las actualizaciones posteriores son incrementales.

## Consejos de uso

* Antes de reejecutar etapas pesadas como `tiling` o `generate_dtm`, ejecutar `uv run dvc repro --dry` para ver qué se reejecutará.
* La taxonomía en `grupo` no coincide con la familia botánica: cinco especies se reparten en cuatro familias, porque ANCO y CAPA comparten Fabaceae. Se mantiene el nombre `grupo` para no confundir el alcance con una clasificación por familia en sentido taxonómico amplio.
* El ajuste de hiperparámetros ya no es una etapa del pipeline: es `make tune`, una herramienta que propone valores para la tabla y se copian a mano. Así el pipeline no depende de resultados congelados y se puede rehacer desde cero.
* Ningún artefacto lleva marcas de tiempo. Los tiempos de ejecución van al log, no al archivo, porque si no el hash del artefacto cambiaría en cada corrida y el repositorio nunca quedaría al día.

La página de [resultados](resultados.md) muestra cómo se evalúan los cambios de configuración en las métricas.
