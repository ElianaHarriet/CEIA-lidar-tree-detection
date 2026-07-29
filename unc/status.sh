#!/bin/bash
# HU7 Mendieta status check
# Usage: ./status.sh [watch]
#   watch   → re-run every 60s
# Override JOB_ID via env: JOB_ID=123456 ./status.sh

set -euo pipefail

: "${UNC_USER:=eharriet}"
KEY="${HOME}/.ssh/id_ed25519_ceia"
HOST="${UNC_USER}@mendieta.ccad.unc.edu.ar"
SSH="ssh -i $KEY -o LogLevel=ERROR -o ConnectTimeout=10"
: "${JOB_ID:=1161986}"

check() {
    local load gpu_info job_info tarball
    load=$($SSH "$HOST" "uptime" 2>/dev/null || echo "OFFLINE")
    gpu_info=$($SSH "$HOST" "sinfo -o '%15P %5a %10l %8D %20F' --summarize" 2>/dev/null)
    job_info=$($SSH "$HOST" "squeue -j $JOB_ID -o '%.2t %.10M %R' --noheader 2>/dev/null" || echo "NOT FOUND")
    tarball=$($SSH "$HOST" "ls -lh ~/pointnet_env.tar.gz" 2>/dev/null | awk '{print $5, $NF}' || echo "NOT FOUND")

    clear 2>/dev/null || true
    echo "╔═══════════════════════════════════════════════╗"
    echo "║  HU7 — Mendieta Status  (job $JOB_ID)       ║"
    echo "╚═══════════════════════════════════════════════╝"
    echo ""
    echo "  Load:  $(echo "$load" | sed 's/.*load average://')"
    echo "  Nodes: $(echo "$gpu_info" | grep -v PARTITION | tr '\n' ' ')"
    echo "  Job:   $job_info"
    echo "  Tarball: $tarball"
    echo ""
    echo "  $(date '+%Y-%m-%d %H:%M:%S')"
}

case "${1:-}" in
    watch)
        while true; do
            check
            sleep 60
        done
        ;;
    *)
        check
        ;;
esac
