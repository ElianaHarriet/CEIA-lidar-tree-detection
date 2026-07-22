# Bloque 09 — Clasificación 3D con PointNet++ (HU7)

> **Last Updated:** 2026-07-21
> **Purpose:** Clasificar especies arbóreas a nivel de familia usando nubes de puntos 3D por árbol con arquitectura PointNet++ y validación espacial intra-sitio (k=3 folds Y-contiguos).

---

## Objetivo

Desarrollar un clasificador basado en PointNet++ que opere directamente sobre las nubes de puntos 3D de cada árbol (X, Y, Z opcionalmente + RGB), extrayendo geometría local y global para predecir la especie. El modelo se evalúa con validación cruzada espacial de 3 folds contiguos por bandas Y y se compara contra baselines tabulares (RF/XGBoost/LightGBM).

**Criterio de aceptación (HU7):** macro-F1 ≥ 0.70 en validación espacial intra-sitio.

---

## Pipeline de datos

### `spatial_split` (Step 20)
- Lee `spatial_join.csv` (36 árboles etiquetados, 3 especies) y `trees.gpkg`
- Asigna k=3 folds contiguos por banda Y (Fold 0: Y baja, Fold 1: Y media, Fold 2: Y alta)
- Mergea con features tabulares → `labeled_features.parquet`
- Output: `fold_assignments.csv` (treeID, fold_id, tile_i, tile_j, Especie)

### `load_tree_clouds_labeled` (Step 21)
- Extrae nubes de puntos por árbol desde `segmented_tiles_dedup/` (54 tiles LAZ)
- Filtra por treeID de árboles etiquetados (35 treeID únicos, ~36 samples)
- Escribe un archivo LAZ por árbol en `tree_clouds_labeled/`
- **Caso multi-label:** treeID 1932 tiene 2 filas en fold_assignments (SCLO + CAPA). El DataLoader retorna 2 entradas (misma nube, distinta etiqueta)

### Outputs
| Output | Formato | Filas | Tamaño |
|--------|---------|-------|--------|
| `fold_assignments.csv` | CSV | 36 (1-2 por árbol) | 613 B |
| `labeled_features.parquet` | Parquet | 36 × 117 | 95 KB |
| `tree_clouds_labeled/` | 35 LAZ | ~10K-100K pts/árbol | 32 MB |

---

## Módulos de código

### `steps/09_pointnet/dataset.py` — Carga de datos

```python
class TreePointCloudDataset(Dataset):
    def __init__(self, cloud_dir, fold_path, n_points=2048, use_rgb=False)
```

- Lee `fold_assignments.csv` y los LAZ de `tree_clouds_labeled/`
- Cada entrada del dataset = (treeID, species_idx, fold_id, laz_path)
- Multi-label: si un treeID tiene 2 especies (ej. treeID 1932), se crean 2 entradas
- **Sampleo:** reduce/submuestrea cada nube a `n_points` puntos (con reemplazo si es necesario)
- **Normalización:** centrado en origen (restar media) y escalado por distancia máxima
- **RGB opcional:** si `use_rgb=True`, concatena canales RGB normalizados [0,1]
- `get_fold(fold_id)`: retorna subsets de entrenamiento/validación por fold
- `class_weights`: pesos balanceados por support de cada especie (inverso a frecuencia)

### `steps/09_pointnet/model.py` — Arquitectura PointNet++

```python
class PointNetPlusPlus(nn.Module):
    def __init__(self, num_classes=3, in_channels=3, dropout=0.5)
```

**Arquitectura (PointNet-style con max-pooling global):**
| Capa | Entrada → Salida | Descripción |
|------|-----------------|-------------|
| MLP1 | C → 64 | Linear + LayerNorm + ReLU |
| MLP2 | 64 → 128 | Linear + LayerNorm + ReLU |
| MLP3 | 128 → 256 | Linear + LayerNorm + ReLU |
| MLP4 | 256 → 512 | Linear + LayerNorm + ReLU |
| MaxPool | (B,N,512) → (B,512) | Permutation-invariant global feature |
| FC1 | 512 → 256 | Linear + LayerNorm + ReLU + Dropout(0.5) |
| FC2 | 256 → 128 | Linear + LayerNorm + ReLU + Dropout(0.5) |
| FC3 | 128 → num_classes | Output logits |

Usa LayerNorm en lugar de BatchNorm para soportar batch_size=1 (útil en inferencia).

### `steps/09_pointnet/utils.py` — Utilidades

- `compute_metrics(y_pred, y_true, num_classes)`: macro-F1, accuracy, per-class F1, matriz de confusión
- `EarlyStopping(patience=10)`: detiene training si no hay mejora

### `steps/09_pointnet/train.py` — Training loop + CLI

```python
train_with_spatial_cv(model_fn, dataset, n_folds=3, epochs=100, ...)
```
- Por cada fold: entrena en 2 folds, valida en 1 fold
- Optimizer: Adam (lr=1e-3, weight_decay=1e-4)
- Loss: CrossEntropy con class weights balanceados
- Early stopping: patience=10 épocas
- Retorna métricas agregadas (mean/std macro-F1) y por fold
- Persiste `metrics.json`, `confusion_matrices.csv`, checkpoints `fold_{id}_best.pt`

#### CLI flags

| Flag | Default | Descripción |
|------|---------|-------------|
| `--cloud-dir` | (requerido) | Directorio con LAZ por árbol |
| `--fold-path` | (requerido) | CSV con fold assignments |
| `--output-dir` | (requerido) | Directorio de resultados |
| `--n-points` | 2048 | Puntos por árbol |
| `--use-rgb` | False | Incluir canales RGB |
| `--epochs` | 100 | Épocas de entrenamiento |
| `--batch-size` | 32 | Batch size |
| `--lr` | 0.001 | Learning rate |
| `--dropout` | 0.5 | Dropout rate |
| `--weight-decay` | 1e-4 | Weight decay (Adam) |
| `--patience` | 10 | Paciencia early stopping |
| `--seed` | None | Semilla aleatoria |
| `--n-folds` | 3 | Folds de CV espacial |
| `--device` | auto-detect | cuda/cpu |
| `--params` | params.yaml | Ruta a configuración |

Los valores se resuelven por cascada: CLI flag > params.yaml > default de código.

#### Outputs

```
data/06_reporting/pointnet_results/
├── metrics.json              # macro-F1 por fold + agregado
│   ├── fold_results[].val_metrics  # macro_f1, accuracy, loss, per_class_f1, confusion_matrix
│   ├── mean_macro_f1              # promedio entre folds
│   ├── std_macro_f1               # desviación estándar
│   └── config                     # hiperparámetros usados
├── confusion_matrices.csv   # matriz en formato tidy: fold,actual_class,predicted_class,count
├── fold_0_best.pt           # mejores pesos fold 0
├── fold_1_best.pt           # mejores pesos fold 1
└── fold_2_best.pt           # mejores pesos fold 2
```

---

## Distribución de especies

| Especie | Código | Count | % |
|---------|--------|-------|---|
| _Schingosi_ (sombra de toro) | SCLO | 21 | 58.3% |
| _Capsicum_ (ají del monte) | CAPA | 8 | 22.2% |
| _Astronium_ (urunday) | ASQU | 5 | 13.9% |
| _Anadenanthera_ (cebil) | ANCO | 1 | 2.8% |
| _Handroanthus_ (lapacho) | HAIM | 1 | 2.8% |
| **Total** | | **36** | **100%** |

Desbalance significativo. Se usan class weights en la loss.

---

## Validación espacial

k=3 folds contiguos por banda Y (Fold 0: Y baja, Fold 1: Y media, Fold 2: Y alta). Cada fold retiene ~12 árboles para validación. La partición Y-contigua asegura que árboles cercanos espacialmente no estén en train y val a la vez, evitando data leakage.

---

## Baselines tabulares (Block 3)

### Módulos

- `steps/08_model/train_model.py`:
  - `train_rf()`, `train_xgb()`, `train_lgbm()` — entrenamiento individual
  - `evaluate_spatial_cv(X, y, fold_path, model_type)` — CV espacial con los mismos 3 folds Y-contiguos que PointNet++
  - `_XGBWrapper` — wrapper que decodifica labels para compatibilidad con XGBoost en folds parciales
- `steps/08_model/train_baselines.py` — CLI que entrena modelos seleccionados y persiste métricas

### Resultados (36 árboles, 3 folds espaciales, n_estimators=100)

| Modelo | macro-F1 |
|--------|----------|
| Random Forest | 0.51 |
| XGBoost | **0.54** |
| LightGBM | 0.19 |
| **Mejor** | **XGBoost** |

Resultados preliminares. El desbalance de clases (SCLO=21, CAPA=8, ASQU=5, ANCO=1, HAIM=1) limita el rendimiento.

### DVC Stage

```yaml
train_baselines:
  cmd: uv run python steps/08_model/train_baselines.py ...
  deps:
    - data/04_features/tree_features_with_rgb.parquet
    - data/06_reporting/fold_assignments.csv
  outs:
    - data/06_reporting/baseline_results/
```

Output: `baseline_results/{rf,xgb,lgbm}_metrics.json` + `summary.json`

---

## PointNet++ en Mendieta

### SLURM script: `unc/train_pointnet.slurm`

```bash
python steps/09_pointnet/train.py \
    --cloud-dir data/04_features/tree_clouds_labeled \
    --fold-path data/06_reporting/fold_assignments.csv \
    --output-dir data/06_reporting/pointnet_results \
    --n-points 2048 --n-folds 3 --epochs 100 \
    --batch-size 8 --lr 0.001 --dropout 0.5 \
    --seed 42 --device cuda
```

### Instrucciones de ejecución (usando tools de `unc/`)

```bash
# 1. Transferir datos + código a Mendieta
./unc/transfer_data.sh

# 2. Encolar el trabajo
./unc/tools.sh submit unc/train_pointnet.slurm

# 3. Monitorear
./unc/tools.sh jobs          # listar jobs activos
./unc/tools.sh status JOBID  # detalle de un job
./unc/tools.sh logs JOBID    # ver output del job

# 4. Bajar resultados (post-ejecución)
rsync -avz -e "ssh -i ~/.ssh/id_ed25519_ceia" \
    eharriet@mendieta.ccad.unc.edu.ar:~/ceia-proyecto/data/06_reporting/pointnet_results/ \
    forest_lidar_pipeline/data/06_reporting/pointnet_results/
```

### Outputs esperados

```
data/06_reporting/pointnet_results/
├── metrics.json              # macro-F1 por fold + agregado
├── confusion_matrices.csv    # matriz en formato tidy
├── fold_0_best.pt            # checkpoint fold 0
├── fold_1_best.pt            # checkpoint fold 1
└── fold_2_best.pt            # checkpoint fold 2
```

---

## Comparación de modelos

Luego de obtener los resultados de PointNet++, se compararán los 4 modelos:

| Modelo | Tipo | Datos | macro-F1 |
|--------|------|-------|----------|
| Random Forest | Tabular | 116 features (estructura + RGB) | 0.51 |
| XGBoost | Tabular | 116 features | 0.54 |
| LightGBM | Tabular | 116 features | 0.19 |
| PointNet++ | 3D | Nubes de puntos (XYZ) | *pendiente* |

**Criterio de aceptación HU7:** macro-F1 ≥ 0.70.
