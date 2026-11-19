# AGENTS.md

## Repository layout
- `forest_lidar_pipeline/` — Python + DVC pipeline for LiDAR processing
- `docs/` — Technical log and methodology reference
- `unc/` — UNC Supercómputo cluster scripts (Mendieta)

## Working directory
Run pipeline, tests, and DVC commands from `forest_lidar_pipeline/`.

## Setup
- `uv sync --all-groups` or `make setup`
- If uv complains about virtual env: `unset VIRTUAL_ENV`

## Commands
### Pipeline (DVC)
- `uv run dvc repro` — full pipeline
- `uv run dvc repro <stage>` — single stage
- `uv run dvc status`, `uv run dvc dag`

### Tests
- `uv run pytest` — all tests
- `uv run pytest tests/path/test_file.py -v` — single file
- `uv run pytest -m "not slow"` — fast pass
- `uv run pytest --cov=steps --cov-report=html` — coverage

### Linting
No canonical lint command configured. Validation via pytest + DVC.

## Architecture
### Dataflow
1. Ingestion → tiling, EDA, denoise, labels, consistency
2. Classification → ground/vegetation classification
3. Normalization → HeightAboveGround via hag_nn
4. Rasterization → DTM, DSM
5. Segmentation → CHM + VWF + NMS + watershed → per-point treeID
6. Site summary → per-site tree counts and coverage
7. Feature extraction → 27 structural + 84 RGB features per tree
8. Ablation study (HU6) → RF structural vs structural+RGB comparison
9. **Species classification (HU7)** — PointNet++ + baselines

### HU7 — Species classification with spatial CV
#### Implemented modules (`steps/09_pointnet/`)
- `dataset.py` — `TreePointCloudDataset`: loads LAZ + fold assignments, sampling, normalization, multi-label, spatial CV split
- `model.py` — `PointNetPlusPlus`: PointNet-style classifier with LayerNorm, configurable in_channels/dropout
- `utils.py` — `compute_metrics`, `EarlyStopping`
- `train.py` — `train_epoch`, `validate`, `train_with_spatial_cv`: k-fold CV training with Adam, early stopping

#### Implemented DVC stages
- `spatial_split` — k=3 Y-contiguous folds + labeled feature merge (`steps/08_model/spatial_split.py`)
- `load_tree_clouds_labeled` — per-tree LAZ extraction (`steps/09_pointnet/load_tree_clouds.py`)
- `train_pointnet` — PointNet++ training with spatial CV, CLI, params.yaml wiring, result persistence, DVC stage (`steps/09_pointnet/train.py`)
- `train_baselines` — RF/XGBoost/LightGBM with spatial CV (`steps/08_model/train_baselines.py`)
- `train_model` (ablation) — RF structural vs structural+RGB comparison (`steps/08_model/ablation.py`)
- `predict_species` — inference on all 2,442 trees using best model (`steps/08_model/predict_species.py`)
- `organize_results` — per-model folders + comparison (calls `compare_models` internally) (`steps/08_model/organize_results.py`)
- `export_predictions` — GeoPackage export with tree geometries (`steps/08_model/export_predictions.py`)

#### Implemented modules (`steps/08_model/train_model.py`)
- `train_rf` — Random Forest classifier
- `train_xgb` — XGBoost classifier with label encoding wrapper (`_XGBWrapper`)
- `train_lgbm` — LightGBM classifier
- `train_on_all` — train any model type on ALL labeled data (no CV)
- `evaluate_cv` — cross-validation with StratifiedKFold (for ablation)
- `evaluate_spatial_cv` — cross-validation using spatial fold_assignments.csv

#### Model persistence
`train_baselines` now saves trained models to `baseline_results_grupo/{rf,xgb,lgbm}_model.joblib` (`--output-dir data/06_reporting/baseline_results_grupo`; the especie stage writes to `baseline_results_especie/`).
- RF is pickled directly (RandomForestClassifier)
- XGB uses `_XGBWrapper` wrapper — **must import `train_model` before `joblib.load`**
- LGBM is pickled directly (LGBMClassifier)
- Metrics JSON includes `model_path` field pointing to saved model

#### predict_species
- CLI: `--feature-path`, `--model-dir`, `--output-dir`, `--model-type` (optional, defaults to best from summary.json)
- Output: `predictions.csv` (treeID, predicted_species, proba columns) + `prediction_report.json`
- Uses best model from `summary.json` by default; specify `--model-type rf|xgb|lgbm` to override
- Handles `_XGBWrapper` pickle via `sys.path.insert` + import in the script itself

### HU7 — Deploy workflow (PointNet++ on GPU)

The pipeline runs end-to-end on CPU except for PointNet++ training (needs GPU).
Two scripts handle the GPU/CPU split:

```
                         ┌──────────────────────┐
                         │  params.yaml          │
                         │  gpu_available: false  │
                         └───────┬──────────────┘
                                 │
                    ┌────────────┴────────────┐
                    ▼                         ▼
         CPU (local)                  GPU (Mendieta)
         ┌──────────────────┐    ┌──────────────────────┐
         │ dvc repro         │    │ ./deploy_pointnet.sh │
         │ train_baselines   │    │                      │
         │  (RF/XGB/LightGBM)│    │ 1. sync code+data    │
         │ predict_species   │    │ 2. submit SLURM job  │
         │  (baselines only) │    │ 3. wait for results  │
         └──────────────────┘    │ 4. download to dir   │
                                 └──────────┬───────────┘
                                            │
                              ┌─────────────┘
                              ▼
                    ┌─────────────────────────┐
                    │ ./integrate_pointnet.sh  │
                    │ <results-dir>            │
                    │                          │
                    │ 1. cp real results into  │
                    │    pointnet_results/     │
                    │ 2. dvc commit            │
                    │    train_pointnet        │
                    │ 3. dvc repro             │
                    │    organize_results      │
                    │    export_predictions    │
                    └─────────────────────────┘
```

#### Scripts

| Script | What it does |
|---|---|
| `unc/deploy_pointnet.sh` | Syncs code+data to Mendieta, submits `train_pointnet.slurm`, optionally watches+fetches |
| `unc/integrate_pointnet.sh <dir>` | Copies downloaded results into `pointnet_results/`, runs `dvc commit`, then `dvc repro` downstream |
| `unc/retry_fetch_and_integrate.sh` | Resilient retry of fetch+integration (handles transient Mendieta outages) |

#### Typical workflow

```bash
# 1. Run baselines locally (CPU)
cd forest_lidar_pipeline
uv run dvc repro train_baselines predict_species

# 2. Set GPU flag for local skip
#    params.yaml → train.gpu_available: false

# 3. Run placeholder-able stages
uv run dvc repro organize_results  # uses placeholder pointnet

# 4. Deploy PointNet++ to Mendieta
cd unc
./deploy_pointnet.sh --watch

# 5. Integrate results + complete pipeline
./integrate_pointnet.sh results_20260728_120000/
```

## Configuration
`params.yaml` is the single source for:
- `train.gpu_available` — set `false` to skip PointNet++ GPU training (creates placeholder output **only when no prior real result exists**, letting `dvc repro` run fully on CPU without clobbering Mendieta results; set `true` only inside the cluster)
- `train.spatial_split` — fold params
- `train.ablation` — RF ablation params
- `train.baselines` — baseline model params
- `train.use_rgb` — enable RGB channels in PointNet++ (boolean, passed via `--use-rgb true/false`)
- `train.hidden_channels` — PointNet++ MLP channel sizes (string, e.g. `"32 64 128 256"`)
- `train.batch_size`, `learning_rate`, `epochs`, `dropout`, `weight_decay`, `patience`, `n_points`, `device` — pre-wired for HU7
