# Bloque 09 — Clasificación de Especies con PointNet++ (HU7)

> **Last Updated:** 2026-08-05
> **Purpose:** Clasificar especies arbóreas a partir de nubes de puntos LiDAR 3D usando PointNet++ con validación cruzada espacial (3 folds Y-contiguous).

---

## Arquitectura del Módulo (`steps/09_pointnet/`)

| Archivo | Responsabilidad |
|---|---|
| `dataset.py` | `TreePointCloudDataset` — carga LAZ por árbol, sampling, normalización, multi-label, split espacial |
| `model.py` | `PointNetPlusPlus` — red PointNet++ con LayerNorm, dropout configurable, in_channels variable (3 sin RGB, 6 con RGB) |
| `utils.py` | `compute_metrics` (macro-F1, accuracy, balanced_accuracy, per-class F1, confusion matrix), `EarlyStopping` |
| `train.py` | CLI + training loop con spatial CV, Adam, early stopping, persistence de checkpoints y métricas |
| `tune_pointnet.py` | Búsqueda Optuna de hiperparámetros (lr, dropout, batch, n_points, channels, use_rgb) |
| `predict.py` | Inferencia de especie sobre los árboles etiquetados (`tree_clouds_labeled/`) con el modelo entrenado |
| `load_tree_clouds.py` | Extracción de nubes de puntos por árbol desde los tiles segmentados |

---

## Dataset

### TreePointCloudDataset

- Lee archivos LAZ individuales por árbol (`tree_clouds_labeled/{treeID}.laz`)
- Cada árbol se samplea a `n_points` fijos (default 2048) con o sin reemplazo
- Si el árbol tiene < n_points, se hace up-sampling con reemplazo
- Normalización: centrado en media cero y escalado a desvío unitario por coordenada
- Si `use_rgb=True`, las 3 coordenadas RGB (normalizadas a [0,1]) se concatenan como canales adicionales → 6 canales de entrada
- Multi-label: árboles con dos especies (ej. treeID 1932: SCLO + CAPA) generan dos entradas independientes
- `get_fold(fold_id)` devuelve subsets train/val según `fold_assignments.csv`

### Split Espacial (Y-contiguous)

A diferencia de stratified K-fold, los 3 folds se asignan por banda contigua en Y (coordenada geográfica). Esto evita leakage espacial: árboles geográficamente cercanos (misma zona Y) caen en el mismo fold, validando capacidad de generalización a zonas no vistas.

---

## Modelo: PointNet++

### Arquitectura

```
Input: (B, N, C) — batch B, N puntos, C canales (3 o 6)
  ↓
Set Abstraction (MLP: 3 → 32 → 32 → 64)
  ↓
Set Abstraction (MLP: 64 → 64 → 64 → 128)
  ↓
Set Abstraction (MLP: 128 → 128 → 256 → 512)
  ↓
Global Point Features (max pooling)
  ↓
Classifier: Linear(512, num_classes)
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

### Regularización

- LayerNorm después de cada capa MLP (reduce covariate shift vs BatchNorm para batch pequeños)
- Weight decay (L2 regularization)
- Early stopping con paciencia configurable
- Dropout en capas de clasificación

---

## Entrenamiento

### Spatial CV (k=3)

```
Para cada fold f en [0, 1, 2]:
    train_mask = fold_id != f   →  ~2/3 datos
    val_mask   = fold_id == f   →  ~1/3 datos

    Por época:
        1. train_epoch: forward + backward + step
        2. validate: evaluar en val set
        3. early_stopping.step(val_f1)

    Guardar mejor modelo (por val macro-F1)
```

Métrica de early stopping: macro-F1 en validation set.

### Métricas por Fold

Por cada fold se reportan:
- macro-F1, accuracy, balanced_accuracy
- Pérdida (cross-entropy)
- Confusion matrix
- Per-class F1

### Métricas Agregadas

- `mean_macro_f1` / `std_macro_f1`: promedio y desvío del macro-F1 entre folds
- `balanced_accuracy`: mean per-class recall
- Checkpoints por fold: `fold_{id}_best.pt`

---

## Resultados

Dada la limitada cantidad de datos etiquetados (36 árboles, 3 especies después de filtrar rareza), el rendimiento de PointNet++ está acotado. Los baselines tabulares (RF/XGB/LightGBM) con el mismo split espacial sirven como cota superior de referencia.

### Baselines tabulares (spatial CV, 3 folds)

| Modelo | macro-F1 | balanced_accuracy |
|---|---|---|
| RF | 0.5261 | 0.5856 |
| XGBoost | **0.5423** | 0.6157 |
| LightGBM | 0.1916 | 0.3889 |

Valores reales de `data/06_reporting/baseline_results/` y `data/06_reporting/model_results/comparison.json`.

### PointNet++ — estado actual

| Estado | Detalle |
|---|---|
| Código | Implementado (`steps/09_pointnet/`), tests pasan |
| Entrenamiento GPU | En ejecución en Mendieta (UNC) — cluster de nuevo operativo |
| Resultados actuales | Solían ser placeholder; ahora se reentrenan checkpoints compatibles |
| Local | `train.gpu_available: false` en `params.yaml` → `dvc repro` corre completo en CPU |

Los checkpoints previos de Mendieta (2026-07-25) eran de una arquitectura anterior e incompatibles con el modelo actual; se reentrenan con `deploy_pointnet.sh`.

Resultados agregados en `data/06_reporting/model_results/comparison.json` tras ejecutar `dvc repro`.

### Tuning de hiperparámetros (Optuna)

`steps/09_pointnet/tune_pointnet.py` corre una búsqueda Optuna (TPESampler) sobre la arquitectura y el entrenamiento, reutilizando `train_with_spatial_cv`:

| Parámetro | Espacio de búsqueda |
|---|---|
| `lr` | log-uniform `[1e-4, 1e-2]` |
| `weight_decay` | log-uniform `[1e-6, 1e-2]` |
| `dropout` | `[0.2, 0.8]` |
| `batch_size` | `{4, 8, 16}` |
| `n_points` | `{1024, 2048, 4096}` |
| `hidden_channels` | `{32 64 128 256, 64 128 256 512, 32 64 128}` |
| `use_rgb` | `{true, false}` |

Cada trial entrena los 3 folds espaciales (costo elevado — GPU). Se encola con `unc/tune_pointnet.slurm`, outputs en `data/06_reporting/pointnet_tuning/`.

### Workflow de deploy (GPU en Mendieta)

El pipeline corre completo en CPU excepto el entrenamiento de PointNet++ (requiere GPU). El split GPU/CPU se maneja con dos scripts:

| Script | Rol |
|---|---|
| `unc/deploy_pointnet.sh --watch` | Sincroniza código+datos a Mendieta, envía `train_pointnet.slurm`, espera y baja resultados |
| `unc/integrate_pointnet.sh <dir>` | Copia resultados reales a `pointnet_results/`, `dvc commit train_pointnet`, luego `dvc repro organize_results export_predictions` |
| `unc/retry_fetch_and_integrate.sh` | Reintento resiliente de fetch+integración (útil si Mendieta se cae) |

Flujo típico:

```bash
# 1. Baselines en local (CPU)
cd forest_lidar_pipeline
uv run dvc repro train_baselines predict_species

# 2. Correr stages con placeholder de PointNet en CPU
uv run dvc repro organize_results

# 3. Deploy a Mendieta (entrenar o tunear)
cd unc
./deploy_pointnet.sh --watch            # training estático train_pointnet
sbatch tune_pointnet.slurm              # tuning Optuna en GPU
sbatch train_pointnet.slurm              # entrenamiento con config final

# 4. Integrar resultados reales y completar pipeline
./integrate_pointnet.sh results_20260731_120000/
```

---

---

## Dependencias

- `torch >= 2.0` — PointNet++ backbone
- `laspy` — lectura LAZ
- `scikit-learn` — balanced_accuracy_score (para validación cruzada en baselines)
- `joblib` — persistencia de modelos
