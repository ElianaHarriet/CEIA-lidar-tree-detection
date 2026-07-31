#!/bin/bash
# retry_fetch_and_integrate.sh — Retry download from Mendieta + integrate PointNet++
# Retries every 5 min for up to MAX_RETRIES attempts.
set -euo pipefail
JOB_ID="${1:-1162708}"
MAX_RETRIES="${2:-48}"  # 48 * 5min = 4 hours
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PIPELINE_DIR="${SCRIPT_DIR}/../forest_lidar_pipeline"
RSH="ssh -i $HOME/.ssh/id_ed25519_ceia -o ConnectTimeout=30 -o ServerAliveInterval=15 -o LogLevel=ERROR"
HOST="eharriet@mendieta.ccad.unc.edu.ar"
REMOTE_PATH="~/ceia-proyecto/forest_lidar_pipeline/data/06_reporting/pointnet_results"
info()  { printf "\033[1;34m[retry]\033[0m %s\n" "$*"; }
ok()    { printf "\033[1;32m[  OK  ]\033[0m %s\n" "$*"; }
fail()  { printf "\033[1;31m[ FAIL ]\033[0m %s\n" "$*"; }

for attempt in $(seq 1 $MAX_RETRIES); do
    info "Attempt $attempt/$MAX_RETRIES — testing connection to Mendieta..."
    if $RSH $HOST "hostname" 2>/dev/null; then
        ok "Connected to Mendieta!"
        info "Checking job $JOB_ID status..."
        JOB_STATE=$($RSH $HOST "squeue -j $JOB_ID -o '%T' --noheader 2>/dev/null" || echo "")
        if [ -n "$JOB_STATE" ]; then
            info "Job $JOB_ID is still $JOB_STATE — waiting 5 minutes..."
            sleep 300
            continue
        fi
        info "Job $JOB_ID is done. Checking results..."
        if ! $RSH $HOST "ls -la $REMOTE_PATH/metrics.json" 2>/dev/null; then
            fail "No metrics.json found on Mendieta"
            exit 1
        fi
        info "Downloading results..."
        mkdir -p "/tmp/pn_results_${JOB_ID}"
        rsync -avz --rsh="$RSH" --timeout=120 \
            "${HOST}:${REMOTE_PATH}/" "/tmp/pn_results_${JOB_ID}/" 2>&1 | sed 's/^/  /'
        ok "Downloaded to /tmp/pn_results_${JOB_ID}/"
        info "Copying to pointnet_results/..."
        rsync -avz --rsh="$RSH" \
            "/tmp/pn_results_${JOB_ID}/" \
            "$PIPELINE_DIR/data/06_reporting/pointnet_results/" 2>&1 | sed 's/^/  /'
        ok "Copied"
        info "Committing to DVC..."
        cd "$PIPELINE_DIR"
        uv run dvc commit -f train_pointnet 2>&1 | sed 's/^/  /'
        ok "DVC commit done"
        info "Running predict_pointnet + organize_results..."
        uv run dvc repro predict_pointnet organize_results 2>&1 | sed 's/^/  /'
        ok "Pipeline complete"
        info "Pushing to S3..."
        uv run dvc push 2>&1 | sed 's/^/  /'
        ok "DVC push done"
        echo ""
        info "=== SPRINT COMPLETE ==="
        info "Remaining git changes:"
        cd "$SCRIPT_DIR/.."
        git status --short
        exit 0
    else
        info "Connection failed — retrying in 5 minutes (attempt $attempt/$MAX_RETRIES)..."
        sleep 300
    fi
done
fail "Max retries ($MAX_RETRIES) reached — Mendieta never responded"
exit 1
