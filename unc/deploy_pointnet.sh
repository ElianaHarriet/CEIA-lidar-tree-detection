#!/bin/bash
# deploy_pointnet.sh — Deploy PointNet++ to Mendieta for GPU training
# Usage:
#   ./deploy_pointnet.sh              Sync + submit (default)
#   ./deploy_pointnet.sh --sync-only  Sync data/code, don't submit
#   ./deploy_pointnet.sh --fetch      Download results from last run
#   ./deploy_pointnet.sh --watch      Submit and wait for completion
#
# After Mendieta finishes, use integrate_pointnet.sh to wire results into DVC.

set -euo pipefail

: "${UNC_USER:=eharriet}"
KEY="${HOME}/.ssh/id_ed25519_ceia"
HOST="${UNC_USER}@mendieta.ccad.unc.edu.ar"
SSH="ssh -i $KEY -o LogLevel=ERROR -o ConnectTimeout=10 -o ServerAliveInterval=30"
RSH="ssh -i $KEY"

REMOTE_DIR="~/ceia-proyecto"
REMOTE_PIPELINE="${REMOTE_DIR}/forest_lidar_pipeline"
PIPELINE_DIR="forest_lidar_pipeline"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

RAW_MODE="${1:-full}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# Strip leading -- for case matching
case "$RAW_MODE" in
    --*) MODE="${RAW_MODE#--}" ;;
    *)   MODE="$RAW_MODE" ;;
esac

info()  { printf "\033[1;34m[deploy-pn]\033[0m %s\n" "$*"; }
ok()    { printf "\033[1;32m[  OK  ]\033[0m %s\n" "$*"; }
fail()  { printf "\033[1;31m[ FAIL ]\033[0m %s\n" "$*"; }

# ─── Help ───
if [ "${1:-}" = "--help" ] || [ "${1:-}" = "-h" ]; then
    head -10 "$0" | grep '^#'
    exit 0
fi

# ─── Fetch-only mode ───
if [ "$MODE" = "fetch" ]; then
    RESULTS_DIR="results_${TIMESTAMP}"
    JOB_ID="${JOB_ID:-}"
    info "Downloading results to ${RESULTS_DIR}/..."
    mkdir -p "${RESULTS_DIR}"

    rsync -avz --rsh="$RSH" --progress \
        "${HOST}:${REMOTE_PIPELINE}/data/06_reporting/pointnet_results/" \
        "${RESULTS_DIR}/pointnet_results/" 2>/dev/null || {
        fail "No pointnet_results found remotely"
        exit 1
    }

    if [ -n "$JOB_ID" ]; then
        rsync -avz --rsh="$RSH" \
            "${HOST}:${REMOTE_DIR}/unc/slurm-${JOB_ID}.out" \
            "${RESULTS_DIR}/slurm-${JOB_ID}.out" 2>/dev/null || true
    fi

    ok "Results downloaded to ${RESULTS_DIR}/"
    echo ""
    echo "  Next: ./integrate_pointnet.sh ${RESULTS_DIR}"
    exit 0
fi

# ─── Step 1: Sync ───
if [ "$MODE" = "sync-only" ] || [ "$MODE" = "full" ] || [ "$MODE" = "watch" ]; then
    info "Syncing code, config, and data to Mendieta..."
    bash "${SCRIPT_DIR}/transfer_data.sh" full 2>&1 | sed 's/^/  /'
    ok "Sync complete"
fi

if [ "$MODE" = "sync-only" ]; then
    info "Sync-only mode — job not submitted"
    exit 0
fi

# ─── Step 2: Submit ───
info "Submitting train_pointnet.slurm..."
JOB_OUTPUT=$($SSH "cd ${REMOTE_DIR}/unc && sbatch train_pointnet.slurm 2>&1")
JOB_ID=$(echo "$JOB_OUTPUT" | grep -o '[0-9]*' | tail -1)

if [ -z "$JOB_ID" ]; then
    fail "Submission failed: $JOB_OUTPUT"
    exit 1
fi

ok "Job $JOB_ID submitted!"
echo "  Monitor: ./tools.sh status $JOB_ID"
echo "  Logs:    ./tools.sh logs $JOB_ID"

# ─── Step 3: Watch (optional) ───
if [ "$MODE" != "watch" ]; then
    echo ""
    info "Run './deploy_pointnet.sh --fetch' when the job completes to download results."
    exit 0
fi

info "Watching job $JOB_ID (poll every 60s)..."
MAX_WAIT=${MAX_WATCH_MIN:-180}
waited=0

while [ $waited -lt $MAX_WAIT ]; do
    JOB_STATE=$($SSH "squeue -j $JOB_ID -o '%T' --noheader 2>/dev/null" || echo "")

    if [ -z "$JOB_STATE" ]; then
        ok "Job $JOB_ID finished!"
        break
    fi

    case "$JOB_STATE" in
        COMPLETED|COMPLETING)
            ok "Job $JOB_ID completed!"
            break
            ;;
        FAILED|CANCELLED|TIMEOUT|NODE_FAIL)
            fail "Job $JOB_ID failed with state: $JOB_STATE"
            echo "  Logs: ./tools.sh logs $JOB_ID"
            exit 1
            ;;
        RUNNING|CONFIGURING)
            waited=$((waited + 1))
            if [ $((waited % 5)) -eq 1 ]; then
                info "Job $JOB_ID running for ${waited}m..."
            fi
            sleep 60
            ;;
        PENDING)
            waited=$((waited + 1))
            if [ $((waited % 5)) -eq 1 ]; then
                REASON=$($SSH "squeue -j $JOB_ID -o '%R' --noheader 2>/dev/null" || echo "unknown")
                info "Job $JOB_ID pending ($REASON) — ${waited}m"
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
    fail "Watch timed out after ${MAX_WAIT}m"
    info "Fetch manually: ./deploy_pointnet.sh --fetch"
    exit 1
fi

# ─── Step 4: Fetch ───
RESULTS_DIR="results_${TIMESTAMP}"
info "Downloading results to ${RESULTS_DIR}/..."
mkdir -p "${RESULTS_DIR}"

rsync -avz --rsh="$RSH" --progress \
    "${HOST}:${REMOTE_PIPELINE}/data/06_reporting/pointnet_results/" \
    "${RESULTS_DIR}/pointnet_results/" 2>/dev/null || {
    fail "No pointnet_results found remotely"
    exit 1
}

rsync -avz --rsh="$RSH" \
    "${HOST}:${REMOTE_DIR}/unc/slurm-${JOB_ID}.out" \
    "${RESULTS_DIR}/slurm-${JOB_ID}.out" 2>/dev/null || true

ok "Results downloaded to ${RESULTS_DIR}/"
echo ""
echo "  Next: ./integrate_pointnet.sh ${RESULTS_DIR}"
