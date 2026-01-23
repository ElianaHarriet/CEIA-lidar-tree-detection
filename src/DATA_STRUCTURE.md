# Data Structure and MLOps Pipeline - Forest LiDAR TFM

This document outlines the data architecture and workflow for the forest species classification project. The structure is designed to handle ~80GB of raw data efficiently, allowing for modular and reproducible processing.

## 🛠 Pipeline Architecture

The project leverages **DVC** for data versioning and **uv** for dependency management. The workflow is divided into incremental stages where each folder represents a specific state of the information.

---

## 📂 Directory Structure

### 01. Raw Data (`data/01_raw/`)
* **Content:** Original point clouds in `.laz` format (compressed).
* **Input:** Files of ~3GB per flight (approx. 9GB uncompressed).
* **Note:** This folder is **immutable**. Original files must never be modified.
* **Tracking:** Managed by DVC.

### 02. External Data (`data/02_external/`)
* **Content:** Vector layers (Shapefiles) provided by INTA.
    * `tree_centers.shp`: GPS coordinates of tree stems.
    * `tree_crowns.shp`: Digitized crown polygons.
* **Input:** Field surveys and manual labeling.

### 03. Interim Data (`data/03_interim/`)
* **Content:** Individual tree "Crops" or clips.
* **Process:** The ingestion script intersects the global `.laz` files with the stage 02 polygons to extract only the points belonging to labeled trees.
* **Output:** Thousands of small `.laz` files (e.g., `tree_id_001.laz`).
* **Purpose:** Massive data reduction from Gigabytes to Megabytes of actual interest.

### 04. Features (`data/04_features/`)
* **Content:** Tensors ready for Deep Learning.
* **Process:** 1. Height normalization (Z - Ground = 0).
    2. Subsampling/Voxelization (e.g., fixing 2048 or 4096 points per tree).
* **Output:** `.npy` or `.h5` files.
* **Purpose:** Ultra-fast loading speeds for GPU training.

### 05. Models (`data/05_models/`)
* **Content:** Training output artifacts.
* **Output:** PyTorch checkpoints (`.pth`), configuration files, and training logs.

### 06. Reporting (`data/06_reporting/`)
* **Content:** Evaluation results.
* **Output:** Confusion matrices, classification reports by species, and classified point cloud visualizations.

---

## 🚀 Quick Commands (Makefile)

Use these commands to maintain consistency:

* `make setup`: Syncs the virtual environment using `uv`.
* `make status`: Checks the data status in DVC and DagsHub.
* `make run-ingest`: Executes the tree extraction node (Node 01 -> 03).

---

## 📋 Next Steps (March 2026)
1.  **Geometry Validation:** Ensure the Coordinate Reference System (CRS) of the `.laz` files and Shapefiles match before cropping.
2.  **Class Balance:** Analyze species distribution in `data/03_interim/` to adjust training weights.