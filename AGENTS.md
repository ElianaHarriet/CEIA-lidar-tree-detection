# AGENTS.md

This file provides guidance to WARP (warp.dev) when working with code in this repository.

## Repository layout and scope
- `forest_lidar_pipeline/` is the primary codebase: Python + DVC pipeline for LiDAR processing, segmentation, and reporting.
- `docs/` is the technical project log and methodology reference (thesis-oriented narrative, stage decisions, and results).
- `lab/` is a separate experimental area (mainly R/renv workflow) and is not part of the production DVC pipeline.

## Working directory assumptions
- Run pipeline, tests, and DVC commands from `forest_lidar_pipeline/`.
- Most relative paths in scripts and DVC stages assume that directory as CWD.

## Setup and environment
- Install dependencies:
  - `uv sync --all-groups`
  - or `make setup` (uses `uv sync --dev`)
- If `uv` reports virtual environment mismatch:
  - `unset VIRTUAL_ENV`

## Core pipeline commands (DVC)
- Reproduce full pipeline:
  - `uv run dvc repro`
  - or `make repro`
- Reproduce a single stage (with required upstream deps):
  - `uv run dvc repro <stage_name>`
- Common stage targets:
  - `tiling`, `eda`, `denoise`, `ingest_labels`, `consistency_check`
  - `classify_ground_veg`, `check_ground_baseline`, `normalize_heights`
  - `generate_dtm`, `generate_dsm`, `cleanup_classified`
  - `param_sweep`, `segment_trees`, `validate_segmentation`
  - `consolidate_global_ids`, `generate_tree_outputs`, `clean_border_tiles`
  - `extract_features`, `integrate_rgb`
   - `spatial_join`, `train_model`, `spatial_split`, `load_tree_clouds_labeled`
   - `generate_site_summary`
- Inspect pipeline status and graph:
  - `uv run dvc status` (or `make status`)
  - `uv run dvc dag` (or `make dag`)
  - `uv run dvc repro --dry`

## Test commands
- Run all tests:
  - `uv run pytest`
  - or `make test`
- Run a single test file:
  - `uv run pytest tests/test_ingestion/test_tiling.py -v`
- Run a single test function:
  - `uv run pytest tests/test_ingestion/test_tiling.py::TestGetTileIndices::test_single_tile_center_point`
- Fast test pass (skip slow):
  - `uv run pytest -m "not slow"`
  - or `make test-fast`
- Coverage:
  - `uv run pytest --cov=steps --cov-report=html`
  - or `make test-cov`

## Linting/static checks
- There is no canonical lint command configured in `Makefile` or `pyproject.toml` at this time.
- Validation in this repository is currently centered on pytest suites plus DVC stage reproduction.

## High-level architecture
The `forest_lidar_pipeline` project is a stage-based LiDAR workflow orchestrated in `dvc.yaml`, with operational parameters centralized in `params.yaml`.

### End-to-end dataflow
1. Ingestion (`steps/01_ingestion/`):
   - tile raw LAS/LAZ, run EDA, denoise, ingest labels, and perform crown-level consistency checks.
2. Classification (`steps/02_classification/`):
   - validate provider classes, remove noise class, produce `classified_tiles`.
3. Normalization (`steps/03_normalization/`):
   - generate Height Above Ground (`filters.hag_nn`) and normalization report.
4. Rasterization (`steps/04_rasterization/`):
   - build DTM and DSM rasters.
5. Segmentation (`steps/05_segmentation/`):
   - optional hyperparameter sweep (`param_sweep`) generates `segmentation_params.yaml`.
   - `segment_trees.py` builds CHM, applies VWF + NMS + watershed, writes per-point `treeID`.
   - downstream validation and ID consolidation ensure metric quality and global ID integrity.
   - `generate_tree_outputs.py` creates `trees.gpkg` (`apices` + `crowns`) and dedup metadata.
   - `clean_border_tiles.py` applies dedup decisions back into tile-level LAZ outputs.
7. Feature extraction and RGB integration (`steps/07_features/`):
   - `extract_features.py` computes 27 structural features per tree (height metrics, crown shape, intensity, returns).
   - `rgb_integration.py` adds 84 RGB spectral features per tree (per-channel stats, vegetation indices, texture, vertical stratification).
   - `feature_dictionary.py` holds the schema for all 111 features + 5 base columns.
   - Outputs: `tree_features.parquet` (structural), `tree_features_with_rgb.parquet` (structural + RGB).
8. Ablation study (`steps/08_model/`):
   - `spatial_join.py` links field labels (Arboles.shp) to pipeline `treeID` via nearest-neighbor spatial join.
   - `train_model.py` provides Random Forest training, stratified k-fold CV evaluation, and feature importance extraction.
   - `ablation.py` orchestrates the ablation study (structural-only vs structural+RGB).
   - `train.py` is the end-to-end DVC stage entry point: loads features, joins labels, runs ablation, writes `ablation_report.json`.
   - Output: `data/06_reporting/ablation_report.json`, `data/06_reporting/spatial_join.csv`.

### Artifact conventions
- Main stage outputs are in:
  - `data/04_features/` for processed geometric products (`normalized_tiles`, `dtm`, `dsm`, `segmented_tiles`, `segmented_tiles_dedup`)
  - `data/06_reporting/` for JSON sentinels/reports and vector outputs (`trees.gpkg`, `site_summary_*`)
- Many stages depend on prior JSON report files as sentinels; if a sentinel is missing/outdated, downstream stages will re-run.

### Important module boundaries
- `steps/05_segmentation/` is split by responsibilities:
  - segmentation (`segment_trees.py`)
  - metrics/validation (`validate_segmentation.py`)
  - ID integrity (`consolidate_global_ids.py`)
  - output building + dedup helpers (`generate_tree_outputs.py`, `border_dedup.py`, `tree_data_collector.py`, `report_utils.py`)
- `steps/06_site_summary/generate_site_summary.py` consumes both tile data and `trees.gpkg`, then cross-checks counts against `tree_outputs_report.json`.

### HU7 — Species classification with spatial CV
- `steps/08_model/spatial_split.py` builds spatial CV folds (Y-contiguous bands) and merges labels with features.
  - DVC stage: `spatial_split`
  - Outputs: `fold_assignments.csv` (fold per tree), `labeled_features.parquet` (features + fold_id).
- `steps/09_pointnet/` will contain the PointNet++ implementation: data loading, model definition, training, and evaluation.
- Implemented stages:
  - `spatial_split` — spatial CV fold assignment + labeled feature merge
  - `load_tree_clouds_labeled` — extract per-tree point clouds from `segmented_tiles_dedup/`
  - `train_pointnet` (planned) — PointNet++ training + evaluation + comparison against baselines

### Configuration
- `params.yaml` is the single source for operational thresholds and algorithm settings:
  - classification classes/thresholds
  - normalization behavior
  - rasterization resolution/method
  - segmentation hyperparameters and dedup distance
  - site summary expectation thresholds
  - train: spatial join distance and ablation parameters (n_splits, threshold_pp, n_estimators, random_state, class_weight, max_depth, min_samples_leaf)
  - train: model_type, batch_size, learning_rate, epochs, validation_split, device (pre-wired for HU7)

## Existing instruction files check
- No existing `AGENTS.md` or `WARP.md` was found in this repository when this file was created.
- No `CLAUDE.md`, `.cursorrules`, `.cursor/rules/`, or `.github/copilot-instructions.md` was found.
