#!/bin/bash
# Transfer data and code to Mendieta (UNC Supercómputo)
# Usage:
#   ./transfer_data.sh              Full sync
#   ./transfer_data.sh dry-run      Preview without transferring
#   ./transfer_data.sh quick        Skip large data (code + config only)
#   ./transfer_data.sh results      Download results from cluster
#
# Idempotent: uses --ignore-existing for data, --delete for code

set -euo pipefail

: "${UNC_USER:=eharriet}"
KEY="${HOME}/.ssh/id_ed25519_ceia"
HOST="${UNC_USER}@mendieta.ccad.unc.edu.ar"
REMOTE_DIR="~/ceia-proyecto"
REMOTE_PIPELINE="${REMOTE_DIR}/forest_lidar_pipeline"
PIPELINE_DIR="forest_lidar_pipeline"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
RSH="ssh -i $KEY"

MODE="${1:-full}"

info()  { printf "\033[1;34m[transfer]\033[0m %s\n" "$*"; }

case "$MODE" in
    dry-run)
        info "DRY RUN — no files will be transferred"
        RSYNC_EXTRA="--dry-run"
        ;;

    quick)
        info "Quick sync (code + config only)"
        RSYNC_EXTRA=""
        ;;

    results)
        info "Downloading results from cluster"
        mkdir -p "results_from_mendieta"
        rsync -avz --rsh="$RSH" --progress \
            "${HOST}:${REMOTE_PIPELINE}/data/06_reporting/pointnet_results/" \
            "results_from_mendieta/pointnet_results/" 2>/dev/null || info "No pointnet_results found"
        rsync -avz --rsh="$RSH" \
            "${HOST}:~/setup_env_pointnet.log" \
            "results_from_mendieta/" 2>/dev/null || true
        info "Results in results_from_mendieta/"
        exit 0
        ;;

    full|*)
        info "Full sync (data + code + config)"
        RSYNC_EXTRA=""
        ;;
esac

info "Creating remote directories..."
ssh -i "$KEY" -o LogLevel=ERROR "$HOST" "mkdir -p ${REMOTE_DIR}/unc ${REMOTE_PIPELINE}/data/04_features/tree_clouds_labeled ${REMOTE_PIPELINE}/data/06_reporting ${REMOTE_PIPELINE}/steps/09_pointnet ${REMOTE_PIPELINE}/steps/08_model"

# ── Data (ignore-existing = don't re-transfer large files) ──
if [ "$MODE" != "quick" ]; then
    info ">>> tree_clouds_labeled/ (labeled LAZ per tree)"
    rsync -avz --rsh="$RSH" $RSYNC_EXTRA \
        --ignore-existing --progress \
        "${PIPELINE_DIR}/data/04_features/tree_clouds_labeled/" \
        "${HOST}:${REMOTE_PIPELINE}/data/04_features/tree_clouds_labeled/"

    info ">>> labeled features + folds"
    rsync -avz --rsh="$RSH" $RSYNC_EXTRA \
        "${PIPELINE_DIR}/data/06_reporting/fold_assignments.csv" \
        "${PIPELINE_DIR}/data/06_reporting/labeled_features.parquet" \
        "${HOST}:${REMOTE_PIPELINE}/data/06_reporting/"
fi

# ── Code (delete = remove stale files) ──
info ">>> steps/09_pointnet/ (delete stale)"
rsync -avz --rsh="$RSH" $RSYNC_EXTRA \
    --delete \
    "${PIPELINE_DIR}/steps/09_pointnet/" \
    "${HOST}:${REMOTE_PIPELINE}/steps/09_pointnet/"

info ">>> steps/08_model/"
rsync -avz --rsh="$RSH" $RSYNC_EXTRA \
    --delete \
    "${PIPELINE_DIR}/steps/08_model/" \
    "${HOST}:${REMOTE_PIPELINE}/steps/08_model/"

# ── Config ──
info ">>> SLURM scripts"
rsync -avz --rsh="$RSH" $RSYNC_EXTRA \
    "${SCRIPT_DIR}/train_pointnet.slurm" \
    "${SCRIPT_DIR}/setup_and_train.slurm" \
    "${SCRIPT_DIR}/tune_pointnet.slurm" \
    "${HOST}:${REMOTE_DIR}/unc/"

info ">>> params.yaml + taxonomy"
rsync -avz --rsh="$RSH" $RSYNC_EXTRA \
    "${PIPELINE_DIR}/params.yaml" \
    "${PIPELINE_DIR}/config/taxonomy.yaml" \
    "${HOST}:${REMOTE_PIPELINE}/params.yaml" \
    "${HOST}:${REMOTE_PIPELINE}/config/taxonomy.yaml" 2>/dev/null || \
rsync -avz --rsh="$RSH" $RSYNC_EXTRA \
    "${PIPELINE_DIR}/params.yaml" \
    "${HOST}:${REMOTE_PIPELINE}/params.yaml"
# ensure taxonomy.yaml on remote (create dir if needed)
ssh -i "$KEY" -o LogLevel=ERROR "$HOST" "mkdir -p ${REMOTE_PIPELINE}/config" 2>/dev/null || true
rsync -avz --rsh="$RSH" $RSYNC_EXTRA \
    "${PIPELINE_DIR}/config/taxonomy.yaml" \
    "${HOST}:${REMOTE_PIPELINE}/config/taxonomy.yaml" 2>/dev/null || true

info ">>> deploy.sh"
rsync -avz --rsh="$RSH" $RSYNC_EXTRA \
    "${SCRIPT_DIR}/deploy.sh" \
    "${HOST}:${REMOTE_DIR}/unc/"

info "Done."
