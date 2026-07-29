#!/bin/bash
# deploy.sh — Orchestrated PointNet++ deployment to Mendieta
#
# Usage:
#   ./deploy.sh                    Full pipeline: check → sync → wait → submit → watch → fetch
#   ./deploy.sh --dry-run          Print what would happen without doing it
#   ./deploy.sh --fetch-only       Download results from last training run
#   ./deploy.sh --no-wait          Skip GPU wait (submit immediately)
#   ./deploy.sh --status           Show last deployment status
#
# Stages:
#   check_env → sync_data → wait_gpu → submit_job → watch_job → fetch_results → report
#
# Requirements:
#   - SSH key at ~/.ssh/id_ed25519_ceia
#   - UNC_USER env var (default: eharriet)

set -euo pipefail

# ─── Config ────────────────────────────────────────────────────────────────
: "${UNC_USER:=eharriet}"
KEY="${HOME}/.ssh/id_ed25519_ceia"
HOST="${UNC_USER}@mendieta.ccad.unc.edu.ar"
SSH="ssh -i $KEY -o LogLevel=ERROR -o ConnectTimeout=10 -o ServerAliveInterval=30"
RSH="ssh -i $KEY"

REMOTE_DIR="~/ceia-proyecto"
REMOTE_PIPELINE="${REMOTE_DIR}/forest_lidar_pipeline"
PIPELINE_DIR="forest_lidar_pipeline"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
STATUS_FILE="${HOME}/.hu7_deploy_status"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# ─── Helpers ───────────────────────────────────────────────────────────────

info()  { printf "\033[1;34m[deploy]\033[0m %s\n" "$*"; }
ok()    { printf "\033[1;32m[  OK  ]\033[0m %s\n" "$*"; }
fail()  { printf "\033[1;31m[ FAIL ]\033[0m %s\n" "$*"; }
warn()  { printf "\033[1;33m[ WARN ]\033[0m %s\n" "$*"; }

DRY_RUN=""
FETCH_ONLY=false
NO_WAIT=false

save_status() {
    echo "{\"last_run\": \"$TIMESTAMP\", \"stage\": \"$1\", \"job_id\": \"${2:-}\", \"output_dir\": \"${3:-}\"}" > "$STATUS_FILE"
}

load_status() {
    if [ -f "$STATUS_FILE" ]; then
        grep -o '"stage": "[^"]*"' "$STATUS_FILE" | cut -d'"' -f4
    fi
}

run() {
    if [ -n "$DRY_RUN" ]; then
        info "[DRY-RUN] $*"
    else
        "$@"
    fi
}

# ─── Stage 1: check_env ────────────────────────────────────────────────────

check_env() {
    info "Stage 1/6: Checking remote environment..."

    # Check SSH connectivity
    if ! $SSH "$HOST" "echo connected" >/dev/null 2>&1; then
        fail "Cannot connect to $HOST"
        fail "Check: SSH key at $KEY, VPN connection to UNC"
        return 1
    fi
    ok "SSH connection to $HOST"

    # Check conda env
    ENV_EXISTS=$($SSH "$HOST" "
        if [ -d \"\$HOME/miniconda3/envs/pointnet\" ]; then
            echo 'exists'
        else
            echo 'missing'
        fi
    " 2>/dev/null || echo "missing")

    if [ "$ENV_EXISTS" = "exists" ]; then
        ok "Conda env 'pointnet' exists"
    else
        warn "Conda env 'pointnet' not found — will create during job"
    fi

    # Check disk space
    DISK_USAGE=$($SSH "$HOST" "df -h /home 2>/dev/null | tail -1 | awk '{print \$5}'" | sed 's/%//')
    if [ -n "$DISK_USAGE" ] && [ "$DISK_USAGE" -gt 85 ]; then
        warn "Disk at ${DISK_USAGE}% — consider cleaning up"
    else
        ok "Disk usage OK${DISK_USAGE:+ ($DISK_USAGE%)}"
    fi

    # Check existing remote data
    REMOTE_FILES=$($SSH "$HOST" "
        if [ -d \"${REMOTE_PIPELINE}/data/04_features/tree_clouds_labeled\" ]; then
            ls \"${REMOTE_PIPELINE}/data/04_features/tree_clouds_labeled/\" 2>/dev/null | wc -l
        else
            echo 0
        fi
    " 2>/dev/null || echo 0)
    if [ "$REMOTE_FILES" -gt 0 ]; then
        ok "Remote data: $REMOTE_FILES LAZ files"
    else
        warn "Remote data not found — will sync"
    fi

    save_status "check_env"
    return 0
}

# ─── Stage 2: sync_data ────────────────────────────────────────────────────

sync_data() {
    info "Stage 2/6: Syncing data and code..."

    if [ -n "$DRY_RUN" ]; then
        info "[DRY-RUN] Would run: bash \"${SCRIPT_DIR}/transfer_data.sh\""
        return 0
    fi

    info "Creating remote directory structure..."
    $SSH "$HOST" "mkdir -p ${REMOTE_DIR}/unc ${REMOTE_PIPELINE}/data/04_features/tree_clouds_labeled ${REMOTE_PIPELINE}/data/06_reporting ${REMOTE_PIPELINE}/steps/09_pointnet ${REMOTE_PIPELINE}/steps/08_model"

    # Sync tree point clouds (labeled)
    info ">>> tree_clouds_labeled/"
    rsync -avz --rsh="$RSH" --ignore-existing --progress \
        "${PIPELINE_DIR}/data/04_features/tree_clouds_labeled/" \
        "${HOST}:${REMOTE_PIPELINE}/data/04_features/tree_clouds_labeled/"

    # Sync labeled features + fold assignments
    info ">>> labeled features + folds"
    rsync -avz --rsh="$RSH" \
        "${PIPELINE_DIR}/data/06_reporting/fold_assignments.csv" \
        "${PIPELINE_DIR}/data/06_reporting/labeled_features.parquet" \
        "${HOST}:${REMOTE_PIPELINE}/data/06_reporting/"

    # Sync PointNet++ code
    info ">>> steps/09_pointnet/"
    rsync -avz --rsh="$RSH" --delete \
        "${PIPELINE_DIR}/steps/09_pointnet/" \
        "${HOST}:${REMOTE_PIPELINE}/steps/09_pointnet/"

    # Sync baseline model code
    info ">>> steps/08_model/"
    rsync -avz --rsh="$RSH" --delete \
        "${PIPELINE_DIR}/steps/08_model/" \
        "${HOST}:${REMOTE_PIPELINE}/steps/08_model/"

    # Sync SLURM scripts
    info ">>> SLURM scripts"
    rsync -avz --rsh="$RSH" \
        "${SCRIPT_DIR}/train_pointnet.slurm" \
        "${SCRIPT_DIR}/setup_and_train.slurm" \
        "${HOST}:${REMOTE_DIR}/unc/"

    # Sync params.yaml
    info ">>> params.yaml"
    rsync -avz --rsh="$RSH" \
        "${PIPELINE_DIR}/params.yaml" \
        "${HOST}:${REMOTE_PIPELINE}/params.yaml"

    ok "Sync complete"
    save_status "sync_data"
}

# ─── Stage 3: wait_gpu ─────────────────────────────────────────────────────

wait_gpu() {
    info "Stage 3/6: Waiting for GPU node..."

    if [ "$NO_WAIT" = true ]; then
        warn "Skipping GPU wait (--no-wait)"
        return 0
    fi

    local max_attempts=${MAX_WAIT_MIN:-60}
    local attempt=0

    while [ $attempt -lt $max_attempts ]; do
        local node_info
        node_info=$($SSH "$HOST" "sinfo -o '%P %a %D %F' 2>/dev/null" | grep -i "multi\|gpu" | head -5)
        local free_gpus
        free_gpus=$(echo "$node_info" | awk -F'[/ ]' '{for(i=1;i<=NF;i++) if($i ~ /^[0-9]+\/[0-9]+$/) {split($i,a,"/"); print a[2]}}' | paste -sd+ | bc 2>/dev/null || echo 0)

        if [ -n "$free_gpus" ] && [ "$free_gpus" -gt 0 ]; then
            ok "GPU node available ($free_gpus GPUs free)"
            info "Node info: $node_info"
            return 0
        fi

        attempt=$((attempt + 1))
        if [ $((attempt % 5)) -eq 1 ]; then
            info "Waiting for GPU... attempt $attempt/$max_attempts (checked at $(date +%H:%M:%S))"
            info "Queue: $(echo "$node_info" | tr '\n' ' ')"
        fi
        sleep 60
    done

    warn "GPU wait timed out after $max_attempts minutes"
    warn "You can submit manually later: ./deploy.sh --no-wait"
    return 1
}

# ─── Stage 4: submit_job ───────────────────────────────────────────────────

submit_job() {
    info "Stage 4/6: Submitting training job..."

    if [ -n "$DRY_RUN" ]; then
        info "[DRY-RUN] Would submit: setup_and_train.slurm"
        return 0
    fi

    # Upload the SLURM script
    rsync -avz --rsh="$RSH" --quiet \
        "${SCRIPT_DIR}/setup_and_train.slurm" \
        "${HOST}:${REMOTE_DIR}/unc/setup_and_train.slurm"

    # Submit
    local job_output
    job_output=$($SSH "$HOST" "cd ${REMOTE_DIR}/unc && sbatch setup_and_train.slurm 2>&1") || {
        fail "Job submission failed: $job_output"
        return 1
    }

    local job_id
    job_id=$(echo "$job_output" | grep -o '[0-9]*' | tail -1)
    if [ -z "$job_id" ]; then
        fail "Could not parse job ID from: $job_output"
        return 1
    fi

    ok "Job $job_id submitted!"
    info "Monitor: ./tools.sh status $job_id"
    info "Logs:    ./tools.sh logs $job_id"

    save_status "submit_job" "$job_id"
    echo "$job_id"
}

# ─── Stage 5: watch_job ────────────────────────────────────────────────────

watch_job() {
    local job_id="${1}"
    if [ -z "$job_id" ]; then
        local saved_job
        saved_job=$(grep -o '"job_id": "[^"]*"' "$STATUS_FILE" 2>/dev/null | cut -d'"' -f4)
        job_id="$saved_job"
    fi

    if [ -z "$job_id" ]; then
        warn "No job ID provided or saved — skipping watch"
        return 0
    fi

    info "Stage 5/6: Watching job $job_id..."

    if [ -n "$DRY_RUN" ]; then
        info "[DRY-RUN] Would watch job $job_id"
        return 0
    fi

    local max_wait=${MAX_WATCH_MIN:-180}
    local waited=0

    while [ $waited -lt $max_wait ]; do
        local job_state
        job_state=$($SSH "$HOST" "squeue -j $job_id -o '%T' --noheader 2>/dev/null" || echo "")

        if [ -z "$job_state" ]; then
            info "Job $job_id finished (no longer in queue)"
            save_status "watch_job" "$job_id"
            return 0
        fi

        case "$job_state" in
            COMPLETED|COMPLETING)
                ok "Job $job_id completed!"
                save_status "watch_job" "$job_id"
                return 0
                ;;
            FAILED|CANCELLED|TIMEOUT|NODE_FAIL)
                fail "Job $job_id failed with state: $job_state"
                info "Check logs: ./tools.sh logs $job_id"
                save_status "watch_job" "$job_id"
                return 1
                ;;
            RUNNING|CONFIGURING)
                waited=$((waited + 1))
                if [ $((waited % 5)) -eq 1 ]; then
                    info "Job $job_id running for ${waited}m... (checked at $(date +%H:%M:%S))"
                fi
                sleep 60
                ;;
            PENDING)
                waited=$((waited + 1))
                if [ $((waited % 5)) -eq 1 ]; then
                    local reason
                    reason=$($SSH "$HOST" "squeue -j $job_id -o '%R' --noheader 2>/dev/null" || echo "unknown")
                    info "Job $job_id pending (reason: $reason) — waited ${waited}m"
                fi
                sleep 60
                ;;
            *)
                waited=$((waited + 1))
                sleep 60
                ;;
        esac
    done

    warn "Watch timed out after ${max_wait}m — job $job_id may still be running"
    info "Check manually: ./tools.sh status $job_id"
    return 1
}

# ─── Stage 6: fetch_results ────────────────────────────────────────────────

fetch_results() {
    info "Stage 6/6: Fetching results..."

    local output_dir="results_${TIMESTAMP}"

    if [ -n "$DRY_RUN" ]; then
        info "[DRY-RUN] Would fetch to: ${output_dir}/"
        return 0
    fi

    mkdir -p "$output_dir"

    info "Downloading pointnet_results/..."
    rsync -avz --rsh="$RSH" --progress \
        "${HOST}:${REMOTE_PIPELINE}/data/06_reporting/pointnet_results/" \
        "${output_dir}/pointnet_results/" 2>/dev/null || {
        warn "No pointnet_results found remotely (job may not have finished)"
    }

    info "Downloading slurm output..."
    scp -i "$KEY" "${HOST}:${REMOTE_DIR}/unc/slurm-*.out" "${output_dir}/" 2>/dev/null || {
        warn "No slurm output files found"
    }

    # Show summary
    if [ -f "${output_dir}/pointnet_results/metrics.json" ]; then
        info "Results summary:"
        python3 -c "
import json
with open('${output_dir}/pointnet_results/metrics.json') as f:
    d = json.load(f)
print(f'  macro-F1: {d.get(\"mean_macro_f1\", \"N/A\"):.4f}')
print(f'  folds:    {len(d.get(\"fold_results\", []))}')
print(f'  device:   {d.get(\"config\", {}).get(\"device\", \"N/A\")}')
" 2>/dev/null || warn "Could not parse metrics"
    fi

    ok "Results saved to ${output_dir}/"
    save_status "fetch_results" "" "${output_dir}"
}

# ─── Report ────────────────────────────────────────────────────────────────

report() {
    echo ""
    echo "═══════════════════════════════════════════════"
    echo "  HU7 PointNet++ Deployment Report"
    echo "═══════════════════════════════════════════════"
    echo "  Timestamp: $TIMESTAMP"
    echo "  Host:      $HOST"
    echo ""
    if [ -f "$STATUS_FILE" ]; then
        local stage job_id out_dir
        stage=$(grep -o '"stage": "[^"]*"' "$STATUS_FILE" | cut -d'"' -f4)
        job_id=$(grep -o '"job_id": "[^"]*"' "$STATUS_FILE" | cut -d'"' -f4)
        out_dir=$(grep -o '"output_dir": "[^"]*"' "$STATUS_FILE" | cut -d'"' -f4)
        echo "  Last stage: $stage"
        [ -n "$job_id" ] && echo "  Job ID:     $job_id"
        [ -n "$out_dir" ] && echo "  Results:    $out_dir"
    fi
    echo "═══════════════════════════════════════════════"
    echo ""
    echo "Quick commands:"
    echo "  ./tools.sh status <jobid>"
    echo "  ./tools.sh logs <jobid>"
    echo "  ./deploy.sh --status"
    echo ""
}

# ─── Main ──────────────────────────────────────────────────────────────────

main() {
    # Parse args
    while [ $# -gt 0 ]; do
        case "$1" in
            --dry-run)    DRY_RUN="1" ;;
            --fetch-only) FETCH_ONLY=true ;;
            --no-wait)    NO_WAIT=true ;;
            --status)     report; exit 0 ;;
            --help|-h)    head -30 "$0"; exit 0 ;;
            *)            fail "Unknown option: $1"; exit 1 ;;
        esac
        shift
    done

    if [ "$FETCH_ONLY" = true ]; then
        fetch_results
        report
        exit 0
    fi

    echo "═══════════════════════════════════════════════"
    echo "  HU7 PointNet++ Deployment to Mendieta"
    echo "═══════════════════════════════════════════════"
    echo ""

    check_env || exit 1
    sync_data
    wait_gpu || warn "Continuing without GPU wait..."
    local job_id
    job_id=$(submit_job) || exit 1
    watch_job "$job_id" || true
    fetch_results || true
    report
}

main "$@"
