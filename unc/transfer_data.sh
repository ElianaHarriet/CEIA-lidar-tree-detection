#!/bin/bash
# Transfer data and code to Mendieta (UNC Supercómputo)
# Usage: ./transfer_data.sh [dry-run]

set -euo pipefail

: "${UNC_USER:=eharriet}"
KEY="${HOME}/.ssh/id_ed25519_ceia"
CLUSTER="mendieta"
REMOTE_HOST="${UNC_USER}@${CLUSTER}.ccad.unc.edu.ar"
REMOTE_DIR="~/ceia-proyecto"
PIPELINE_DIR="forest_lidar_pipeline"
RSH="ssh -i ${KEY}"

DRY_RUN=""
if [ "${1:-}" = "dry-run" ]; then
    DRY_RUN="--dry-run"
fi

echo "=== Transferring PointNet++ data to $CLUSTER ==="

# Tree point clouds (labeled)
echo ">>> tree_clouds_labeled/"
rsync -avz --rsh="$RSH" $DRY_RUN \
    --progress \
    "${PIPELINE_DIR}/data/04_features/tree_clouds_labeled/" \
    "${REMOTE_HOST}:${REMOTE_DIR}/data/04_features/tree_clouds_labeled/"

# Labeled features + fold assignments
echo ">>> labeled features + folds"
rsync -avz --rsh="$RSH" $DRY_RUN \
    "${PIPELINE_DIR}/data/06_reporting/fold_assignments.csv" \
    "${PIPELINE_DIR}/data/06_reporting/labeled_features.parquet" \
    "${REMOTE_HOST}:${REMOTE_DIR}/data/06_reporting/"

# PointNet++ code
echo ">>> steps/09_pointnet/"
rsync -avz --rsh="$RSH" $DRY_RUN \
    "${PIPELINE_DIR}/steps/09_pointnet/" \
    "${REMOTE_HOST}:${REMOTE_DIR}/steps/09_pointnet/"

# Baseline models code
echo ">>> steps/08_model/"
rsync -avz --rsh="$RSH" $DRY_RUN \
    "${PIPELINE_DIR}/steps/08_model/" \
    "${REMOTE_HOST}:${REMOTE_DIR}/steps/08_model/"

# SLURM scripts
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
echo ">>> train_pointnet.slurm"
rsync -avz --rsh="$RSH" $DRY_RUN \
    "${SCRIPT_DIR}/train_pointnet.slurm" \
    "${REMOTE_HOST}:~/ceia-proyecto/unc/train_pointnet.slurm"

echo "=== Done ==="
