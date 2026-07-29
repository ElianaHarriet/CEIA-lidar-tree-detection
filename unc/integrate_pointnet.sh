#!/bin/bash
# integrate_pointnet.sh — Integrate Mendieta PointNet++ results into local DVC pipeline
#
# Usage:
#   ./integrate_pointnet.sh <results-dir>
#
# Takes the results directory from deploy_pointnet.sh (or from a manual fetch),
# copies the trained weights + metrics into the DVC-managed pointnet_results/,
# commits them to DVC, and runs the remaining pipeline stages.
#
# Requirements:
#   - Run from the project root (where forest_lidar_pipeline/ lives)
#   - DVC must be installed and configured
#   - params.yaml must have train.gpu_available: false

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PIPELINE_DIR="${SCRIPT_DIR}/../forest_lidar_pipeline"
RESULTS_DIR="${1:-}"

info()  { printf "\033[1;34m[integrate]\033[0m %s\n" "$*"; }
ok()    { printf "\033[1;32m[  OK  ]\033[0m %s\n" "$*"; }
fail()  { printf "\033[1;31m[ FAIL ]\033[0m %s\n" "$*"; }

# ─── Validate args ───
if [ -z "$RESULTS_DIR" ]; then
    echo "Usage: $0 <results-dir>"
    echo ""
    echo "Examples:"
    echo "  $0 results_20260728_120000"
    echo "  $0 results_from_mendieta"
    exit 1
fi

if [ ! -d "$RESULTS_DIR/pointnet_results" ]; then
    fail "Directory $RESULTS_DIR/pointnet_results/ not found"
    echo "Expected structure:"
    echo "  $RESULTS_DIR/"
    echo "  └── pointnet_results/"
    echo "      ├── metrics.json"
    echo "      ├── confusion_matrices.csv"
    echo "      └── fold_*_best.pt"
    exit 1
fi

# ─── Config ───
POINTNET_TARGET="${PIPELINE_DIR}/data/06_reporting/pointnet_results"
PARAMS_FILE="${PIPELINE_DIR}/params.yaml"

# ─── Step 1: Verify gpu_available is false ───
if grep -q "gpu_available: true" "$PARAMS_FILE" 2>/dev/null; then
    fail "params.yaml has gpu_available: true — set it to false first!"
    echo "  Edit $PARAMS_FILE and change:"
    echo "    gpu_available: true  →  gpu_available: false"
    exit 1
fi

# ─── Step 2: Copy real results ───
info "Copying PointNet++ results to $POINTNET_TARGET..."
mkdir -p "$POINTNET_TARGET"
cp "$RESULTS_DIR"/pointnet_results/* "$POINTNET_TARGET/" 2>/dev/null || true

FILES_COPIED=$(ls -1 "$POINTNET_TARGET" 2>/dev/null | wc -l | tr -d ' ')
info "Copied $FILES_COPIED files to pointnet_results/"
ls -la "$POINTNET_TARGET" | sed 's/^/  /'

# Verify metrics.json exists
if [ ! -f "$POINTNET_TARGET/metrics.json" ]; then
    fail "metrics.json not found after copy — check $RESULTS_DIR/pointnet_results/"
    exit 1
fi

# ─── Step 3: Commit to DVC ───
info "Committing pointnet_results to DVC cache..."
cd "$PIPELINE_DIR"
uv run dvc commit train_pointnet 2>&1 | sed 's/^/  /'
ok "DVC commit complete"

# ─── Step 4: Run remaining pipeline ───
info "Running downstream stages..."
uv run dvc repro organize_results export_predictions 2>&1 | sed 's/^/  /'
ok "Pipeline complete!"
