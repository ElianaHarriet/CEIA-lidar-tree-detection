#!/bin/bash
# watch_and_integrate.sh — Wait for Mendieta SLURM job, then auto-integrate results
set -euo pipefail
JOB_ID="${1:-1162708}"
MAX_WAIT="${2:-240}"
waited=0
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PIPELINE_DIR="${SCRIPT_DIR}/../forest_lidar_pipeline"
RSH="ssh -i $HOME/.ssh/id_ed25519_ceia"
HOST="eharriet@mendieta.ccad.unc.edu.ar"
REMOTE_PATH="~/ceia-proyecto/forest_lidar_pipeline/data/06_reporting/pointnet_results"
info()  { printf "\033[1;34m[watch]\033[0m %s\n" "$*"; }
ok()    { printf "\033[1;32m[  OK  ]\033[0m %s\n" "$*"; }
fail()  { printf "\033[1;31m[ FAIL ]\033[0m %s\n" "$*"; }
info "Watching job $JOB_ID on Mendieta (poll every 60s, max ${MAX_WAIT}m)..."
while [ $waited -lt $MAX_WAIT ]; do
    JOB_STATE=$($RSH -o LogLevel=ERROR -o ConnectTimeout=10 $HOST "squeue -j $JOB_ID -o '%T' --noheader 2>/dev/null" || echo "")
    if [ -z "$JOB_STATE" ]; then
        info "Job $JOB_ID finished!"
        break
    fi
    case "$JOB_STATE" in
        COMPLETED|COMPLETING)
            ok "Job $JOB_ID completed!"
            break
            ;;
        FAILED|CANCELLED|TIMEOUT|NODE_FAIL)
            fail "Job $JOB_ID failed: $JOB_STATE"
            exit 1
            ;;
        RUNNING|CONFIGURING)
            waited=$((waited + 1))
            if [ $((waited % 2)) -eq 1 ]; then
                info "Running for ${waited}m..."
            fi
            sleep 60
            ;;
        PENDING)
            waited=$((waited + 1))
            if [ $((waited % 2)) -eq 1 ]; then
                REASON=$($RSH -o LogLevel=ERROR $HOST "squeue -j $JOB_ID -o '%R' --noheader 2>/dev/null" || echo "unknown")
                info "Pending ($REASON) — ${waited}m"
            fi
            sleep 60
            ;;
        *)
            waited=$((waited + 1))
            sleep 60
            ;;
    esac
done
if [ $waited -ge $MAX_WAIT ]; then
    fail "Timeout after ${MAX_WAIT}m — job did not finish"
    exit 1
fi
info "Downloading results from Mendieta..."
mkdir -p /tmp/pn_results_${JOB_ID}
$RSH $HOST "ls -la $REMOTE_PATH/" 2>/dev/null
rsync -avz --rsh="$RSH" "${HOST}:${REMOTE_PATH}/" "/tmp/pn_results_${JOB_ID}/" 2>&1 | sed 's/^/  /'
ok "Downloaded to /tmp/pn_results_${JOB_ID}/"
info "Copying to pointnet_results/..."
cp /tmp/pn_results_${JOB_ID}/* "$PIPELINE_DIR/data/06_reporting/pointnet_results/"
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
info "Git status:"
cd "$SCRIPT_DIR/.."
git status --short
echo ""
ok "=== SPRINT COMPLETE ==="
