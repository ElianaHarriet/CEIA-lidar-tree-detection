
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
  baselines: n_estimators en 100
  taxonomy:
    level: grupo
    mapping_path: config/taxonomy.yaml
```

El valor `max_distance_m` pasó de 5,0 a 7,0 metros. Con esa tolerancia se recuperaron cuatro árboles adicionales, dos de quebracho colorado y dos de otra especie, lo que llevó el conjunto vinculado de 34 a 38 árboles. Los pliegues espaciales se organizan en tres grupos de 13, 13 y 12 árboles con corte por coordenada norte.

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
| Ajustar la profundidad del Random Forest | `train.baselines` y la etapa de ajuste | `tune_baselines` |
| Usar información RGB en PointNet | `train.use_rgb` y `hidden_channels` | `train_pointnet` |
| Habilitar placa gráfica | `train.gpu_available` y el script de cluster | `train_pointnet` |
| Cambiar la partición norte y sur | `holdout_assignments.csv` y `train.final_eval` | `evaluate_holdout_grupo_rf`, `evaluate_holdout_especie_rf` (y el resto de `evaluate_holdout_*`) |

## Integración con DVC

El archivo `dvc.yaml` declara cada etapa con su comando, sus parámetros y sus salidas. Un ejemplo de la etapa de vínculo espacial:

```yaml
stages:
  spatial_join:
    cmd: uv run python steps/08_model/spatial_join.py --max-distance ${train.spatial_join.max_distance_m}
    params: [train.spatial_join.max_distance_m, train.taxonomy]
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
* La etapa `tune` está marcada como `always_changed`, por lo que siempre ejecuta las 50 pruebas. Es un comportamiento esperado.
* La taxonomía en `grupo` no coincide con la familia botánica: cinco especies se reparten en cuatro familias, porque ANCO y CAPA comparten Fabaceae. Se mantiene el nombre `grupo` para no confundir el alcance con una clasificación por familia en sentido taxonómico amplio.

La página de [resultados](resultados.md) muestra cómo se evalúan los cambios de configuración en las métricas.
