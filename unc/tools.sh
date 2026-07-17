#!/bin/bash
# UNC Supercómputo — tools for Mendieta cluster
# Usage: ./tools.sh <command> [args]
#
# Commands:
#   jobs           List my queued/running jobs
#   status <id>    Detailed info about a specific job
#   logs  <id>     Show output log for a job
#   files          List my files on the cluster
#   storage        Show disk usage
#   cancel <id>    Cancel a job
#   submit <file>  Submit a SLURM job and show status

set -euo pipefail

: "${UNC_USER:=eharriet}"
KEY="${HOME}/.ssh/id_ed25519_ceia"
HOST="${UNC_USER}@mendieta.ccad.unc.edu.ar"
SSH="ssh -i $KEY -o LogLevel=ERROR $HOST"

case "${1:-help}" in
    jobs)
        echo "=== Jobs encolados ==="
        $SSH "squeue --me -o '%.8i %.12P %.20j %.8u %.2t %.10M %.6D %R'"
        ;;

    status)
        if [ -z "${2:-}" ]; then echo "Uso: $0 status <jobid>"; exit 1; fi
        echo "=== Job $2 ==="
        $SSH "scontrol show job $2"
        ;;

    logs)
        if [ -z "${2:-}" ]; then echo "Uso: $0 logs <jobid>"; exit 1; fi
        echo "=== Output de job $2 ==="
        $SSH "cat slurm-$2.out 2>/dev/null || cat test_gpu_$2.out 2>/dev/null || echo 'No se encontró archivo de output'"
        ;;

    files)
        echo "=== Mis archivos en Mendieta ==="
        $SSH "if [ -d ~/ceia-proyecto ]; then find ~/ceia-proyecto -maxdepth 3 -type f | head -50; else echo '(ceia-proyecto no existe — corré transfer_data.sh primero)'; fi; echo '---'; echo 'Home:' && ls -la ~/ | grep -v '^total' | head -20"
        ;;

    storage)
        echo "=== Uso de disco ==="
        $SSH "echo 'Home:' && du -sh ~ 2>/dev/null && echo '---' && df -h /home 2>/dev/null | tail -1"
        ;;

    cancel)
        if [ -z "${2:-}" ]; then echo "Uso: $0 cancel <jobid>"; exit 1; fi
        echo "=== Cancelando job $2 ==="
        $SSH "scancel $2 && echo 'Cancelado' || echo 'Error al cancelar'"
        ;;

    submit)
        if [ -z "${2:-}" ]; then echo "Uso: $0 submit <script.slurm>"; exit 1; fi
        SCRIPT="$2"
        if [ ! -f "$SCRIPT" ]; then echo "No existe: $SCRIPT"; exit 1; fi
        REMOTE_SCRIPT=$(basename "$SCRIPT")
        rsync -avz --rsh="ssh -i $KEY" --quiet "$SCRIPT" "$HOST:~/$REMOTE_SCRIPT"
        JOBID=$($SSH "sbatch $REMOTE_SCRIPT" | awk '{print $NF}')
        echo "Job $JOBID submitted!"
        echo "Monitor: ./tools.sh status $JOBID"
        echo "Logs:    ./tools.sh logs $JOBID"
        ;;

    help|*)
        echo "Uso: $0 <comando> [args]"
        echo ""
        echo "Comandos:"
        echo "  jobs              Listar mis jobs encolados"
        echo "  status <id>       Ver detalle de un job"
        echo "  logs   <id>       Ver output de un job"
        echo "  files             Listar mis archivos en el cluster"
        echo "  storage           Ver uso de disco"
        echo "  cancel <id>       Cancelar un job"
        echo "  submit <file>     Subir y encolar un script SLURM"
        ;;
esac
