# Bloque 09 — Clasificación de Especies/Grupos con PointNet++ (HU7/HU8)

> **Last Updated:** 2026-08-29
> **Purpose:** Clasificar árboles a partir de nubes de puntos LiDAR 3D usando PointNet++ con validación cruzada espacial (3 folds Y-contiguous). HU7 opera sobre **grupos ecológicos** (2 clases); HU8 draft mantiene especie (5 clases).

---

## Arquitectura del Módulo (`steps/09_pointnet/`)

| Archivo | Responsabilidad |
|---|---|
| `dataset.py` | `TreePointCloudDataset` — carga LAZ por árbol, sampling, normalización, `taxonomy_level` (grupo/familia/especie), split espacial |
| `model.py` | `PointNetPlusPlus` — red PointNet++ con LayerNorm, dropout configurable, in_channels variable (3 sin RGB, 6 con RGB) |
| `utils.py` | `compute_metrics` (macro-F1, accuracy, balanced_accuracy, per-class F1, confusion matrix), `EarlyStopping` |
| `train.py` | CLI + training loop con spatial CV, Adam, early stopping, persistence de checkpoints y métricas (`--taxonomy-level`) |
| `tune_pointnet.py` | Búsqueda Optuna de hiperparámetros (lr, dropout, batch, n_points, channels, use_rgb) |
| `predict.py` | Inferencia sobre los árboles etiquetados (`tree_clouds_labeled/`) con el modelo entrenado |
| `load_tree_clouds.py` | Extracción de nubes de puntos por árbol desde los tiles segmentados |

---

## Dataset

### TreePointCloudDataset

- Lee archivos LAZ individuales por árbol (`tree_clouds_labeled/{treeID}.laz`)
- Cada árbol se samplea a `n_points` fijos (default 2048) con o sin reemplazo
- Si el árbol tiene < n_points, se hace up-sampling con reemplazo
- Normalización: centrado en media cero y escalado a norma unitaria por nube
- Si `use_rgb=True`, las 3 coordenadas RGB (normalizadas a [0,1]) se concatenan → 6 canales
- `taxonomy_level` (`grupo`/`familia`/`especie`, default `grupo` vía `params.yaml → train.taxonomy.level`) elige la columna target en `fold_assignments.csv` (`Grupo`/`Familia`/`Especie`). `species_mapping` refleja las 2 clases de grupo o 5 de especie.
- `get_fold(fold_id)` devuelve subsets train/val según `fold_assignments.csv`

```python
# HU7 (grupo, default)
ds = TreePointCloudDataset(..., fold_path=".../fold_assignments.csv", taxonomy_level="grupo")  # 2 clases: Dominante/Subdominante (21/13)

# HU8 draft (especie)
ds = TreePointCloudDataset(..., taxonomy_level="especie")  # 5 clases: SCLO/CAPA/ASQU/HAIM/ANCO
```

### Split Espacial (Y-contiguous)

3 folds por banda contigua en Y (ver `steps/08_model/spatial_split.py:23`). Evita leakage espacial. Folds actuales para grupo: 0: 10 Dominante/2 Subdominante, 1: 4/7, 2: 7/4.

---

## Taxonomía

`config/taxonomy.yaml` (compartido con `08_model`):

- `species_to_family`: 5 mapeos (Apocynaceae, Fabaceae, Anacardiaceae, Bignoniaceae, Rubiaceae) — 1:1 con especie, no mejora balance
- `species_to_group`: HAIM/SCLO → Dominante (21), ASQU/ANCO/CAPA → Subdominante (13) — usado por HU7
- `params.yaml → train.taxonomy.level` controla el default; CLI `--taxonomy-level` lo sobreescribe para HU8

---

## Modelo: PointNet++

### Arquitectura

```
Input: (B, N, C) — B batch, N puntos, C canales (3 o 6)
  ↓
Set Abstraction (MLP: 3 → 32 → 32 → 64)
  ↓
Set Abstraction (MLP: 64 → 64 → 64 → 128)
  ↓
Set Abstraction (MLP: 128 → 128 → 256 → 512)
  ↓
Global Point Features (max pooling)
  ↓
Classifier: Linear(512, num_classes)  # 2 para grupo, 5 para especie
  ↓
Output: (B, num_classes) — logits
```

Canales ocultos configurables via `hidden_channels` (default: `32 64 128 256`).

### Hiperparámetros

| Parámetro | Default | Configurable |
|---|---|---|
| `n_points` | 2048 | params.yaml |
| `hidden_channels` | `32 64 128 256` | params.yaml |
| `dropout` | 0.7 | params.yaml |
| `learning_rate` | 0.001 | params.yaml |
| `weight_decay` | 0.001 | params.yaml |
| `batch_size` | 32 | params.yaml |
| `epochs` | 100 | params.yaml |
| `patience` | 10 | params.yaml |
| `use_rgb` | true | params.yaml |
| `taxonomy_level` | grupo | params.yaml / CLI |

### Regularización

- LayerNorm después de cada capa MLP
- Weight decay (L2)
- Early stopping con paciencia configurable (métrica: macro-F1)
- Dropout en clasificador

---

## Entrenamiento

### Spatial CV (k=3)

```
Para cada fold f en [0, 1, 2]:
    train_mask = fold_id != f   →  ~2/3 datos (22-23 / 34)
    val_mask   = fold_id == f   →  ~1/3 datos (11-12 / 34)

    Por época:
        1. train_epoch: forward + backward + step
        2. validate: evaluar en val set
        3. early_stopping.step(val_f1)

    Guardar mejor modelo (por val macro-F1)
```

Métrica de early stopping: macro-F1 en validation set. Para grupo es binario (Dominante/Subdominante); para especie es 5-clases.

### Métricas por Fold

Por cada fold se reportan:
- macro-F1, accuracy, balanced_accuracy
- Pérdida (cross-entropy)
- Confusion matrix, per-class F1

### Métricas Agregadas

- `mean_macro_f1` / `std_macro_f1`
- `balanced_accuracy`
- Checkpoints por fold: `fold_{id}_best.pt`

---

## Resultados

Con 34 árboles etiquetados, el rendimiento está acotado por n. El agrupamiento a 2 clases mejora la señal respecto a 5 especies.

### Baselines tabulares de referencia (spatial CV, 3 folds, `Grupo`)

| Modelo | macro-F1 | balanced_accuracy | n clases |
|---|---|---|---|
| RF | **0.5877** | 0.7190 | 2 (Dominante/Subdominante) |
| XGBoost | 0.4966 | — | 2 |
| LightGBM | 0.3700 | — | 2 |

A nivel especie (5 clases, HU8 draft): RF 0.2988, XGB 0.3910, LGBM 0.0864. Familia es 1:1 con especie (mismos valores).

### PointNet++ — estado actual

| Estado | Detalle |
|---|---|
| Código | Implementado, `taxonomy_level` soportado, tests pasan |
| Entrenamiento GPU | Cluster Mendieta operativo; re-entrenar con `taxonomy_level=grupo` (2 clases) mejora convergencia vs 5 |
| Local | `train.gpu_available: false` → placeholder `data/06_reporting/pointnet_results/metrics.json` |
| Dataset local | `TreePointCloudDataset` verifica 34 LAZ, 2 clases para grupo, 5 para especie |

Los checkpoints previos (2026-07-25, 5 clases) son incompatibles con el modelo de 2 clases; se reentrenan con `unc/deploy_pointnet.sh` que ahora propaga `train.taxonomy.level`.

Resultados agregados en `data/06_reporting/model_results/comparison.json` tras `dvc repro`.

### Tuning de hiperparámetros (Optuna)

`steps/09_pointnet/tune_pointnet.py` reutiliza `train_with_spatial_cv`:

| Parámetro | Espacio de búsqueda |
|---|---|
| `lr` | log-uniform `[1e-4, 1e-2]` |
| `weight_decay` | log-uniform `[1e-6, 1e-2]` |
| `dropout` | `[0.2, 0.8]` |
| `batch_size` | `{4, 8, 16}` |
| `n_points` | `{1024, 2048, 4096}` |
| `hidden_channels` | `{32 64 128 256, 64 128 256 512, 32 64 128}` |
| `use_rgb` | `{true, false}` |

Cada trial entrena 3 folds (GPU). Para HU8 draft añadir `--taxonomy-level especie` al comando Optuna.

### Workflow de deploy (GPU en Mendieta)

| Script | Rol |
|---|---|
| `unc/deploy_pointnet.sh --watch` | Sincroniza código+datos (incluye `config/taxonomy.yaml`), envía `train_pointnet.slurm`, espera y baja resultados |
| `unc/integrate_pointnet.sh <dir>` | Copia a `pointnet_results/`, `dvc commit train_pointnet`, luego `dvc repro organize_results export_predictions` |
| `unc/retry_fetch_and_integrate.sh` | Reintento resiliente |

Flujo típico:

```bash
# 1. Baselines HU7 (grupo)
cd forest_lidar_pipeline
uv run python steps/08_model/train_baselines.py --taxonomy-level grupo --output-dir data/06_reporting/baseline_results_grupo ...

# 2. PointNet HU7 (grupo) - placeholder local
uv run python steps/09_pointnet/train.py --taxonomy-level grupo --gpu-available false ...

# 3. HU8 draft (especie) para INTA - sin tocar HU7
uv run python steps/08_model/train_baselines.py --taxonomy-level especie --output-dir data/06_reporting/baseline_results_especie ...
uv run python steps/09_pointnet/train.py --taxonomy-level especie --output-dir data/06_reporting/pointnet_results_especie ...

# 4. Deploy Mendieta (entrenar real)
cd unc
./deploy_pointnet.sh --watch  # lee train.taxonomy.level=grupo por defecto
```

---

## Dependencias

- `torch >= 2.0` — PointNet++ backbone
- `laspy` — lectura LAZ
- `scikit-learn` — balanced_accuracy_score
- `joblib` — persistencia de modelos
- `config/taxonomy.yaml` — mapeos compartidos con 08_model
