#!/bin/bash
# Setup PointNet++ environment on Mendieta (login node)
# Installs ALL deps from requirements-mendieta.txt (single source of truth)
# Usage: bash setup_env.sh [--mamba]
#
# After setup, creates tarball for fast reuse on compute nodes

set -euo pipefail

ENV_NAME="pointnet"
PYTHON_VERSION="3.11"
LOG_FILE="${HOME}/setup_env_${ENV_NAME}.log"
REQ_FILE="${HOME}/ceia-proyecto/unc/requirements-mendieta.txt"
PYTORCH_URL="https://download.pytorch.org/whl/cu118"

USE_MAMBA=false
if [ "${1:-}" = "--mamba" ]; then
    USE_MAMBA=true
fi

echo "=== Setting up $ENV_NAME environment: $(date) ===" | tee -a "$LOG_FILE"

# ── Install Miniconda if not present ──
if [ ! -d "$HOME/miniconda3" ]; then
    echo "Installing Miniconda..." | tee -a "$LOG_FILE"
    wget https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh -O /tmp/miniconda.sh
    bash /tmp/miniconda.sh -b -p "$HOME/miniconda3"
    rm /tmp/miniconda.sh
fi

# ── Init conda ──
eval "$("$HOME/miniconda3/bin/conda" shell.bash hook)"

# ── Use mamba if requested ──
PKG_MGR="conda"
if [ "$USE_MAMBA" = true ]; then
    if command -v mamba &>/dev/null; then
        PKG_MGR="mamba"
    else
        echo "Installing mamba in base env..." | tee -a "$LOG_FILE"
        conda install -y -n base conda-forge::mamba 2>&1 | tail -3
        PKG_MGR="mamba"
    fi
fi
echo "Package manager: $PKG_MGR" | tee -a "$LOG_FILE"

# ── Create env ──
if conda env list | grep -q "^$ENV_NAME "; then
    echo "Env $ENV_NAME exists — skipping creation" | tee -a "$LOG_FILE"
else
    echo "Creating env: $ENV_NAME (Python $PYTHON_VERSION)" | tee -a "$LOG_FILE"
    "$PKG_MGR" create -y -n "$ENV_NAME" python="$PYTHON_VERSION" 2>&1 | tee -a "$LOG_FILE"
fi

conda activate "$ENV_NAME"

# ── Install ALL deps from requirements file ──
if [ -f "$REQ_FILE" ]; then
    echo "Installing deps from $REQ_FILE..." | tee -a "$LOG_FILE"
    pip install -r "$REQ_FILE" --quiet --extra-index-url "$PYTORCH_URL" 2>&1 | tee -a "$LOG_FILE"
else
    echo "WARNING: $REQ_FILE not found — installing manually" | tee -a "$LOG_FILE"
    pip install torch torchvision torchaudio --quiet --index-url "$PYTORCH_URL" 2>&1 | tee -a "$LOG_FILE"
    pip install laspy[lazrs] numpy pandas pyarrow scikit-learn pyyaml --quiet 2>&1 | tee -a "$LOG_FILE"
fi

# ── Tarball for compute nodes ──
echo "Creating tarball for compute node reuse..." | tee -a "$LOG_FILE"
tar czf "${HOME}/${ENV_NAME}_env.tar.gz" -C "$HOME/miniconda3/envs/$ENV_NAME" . 2>&1 | tee -a "$LOG_FILE"
echo "Tarball: ${HOME}/${ENV_NAME}_env.tar.gz ($(du -sh ${HOME}/${ENV_NAME}_env.tar.gz | cut -f1))" | tee -a "$LOG_FILE"

# ── Verify ──
echo "" | tee -a "$LOG_FILE"
echo "=== Verification ===" | tee -a "$LOG_FILE"
python -c "
import torch, yaml
print(f'PyTorch {torch.__version__}, CUDA available: {torch.cuda.is_available()}')
print('yaml OK')
" 2>&1 | tee -a "$LOG_FILE"
python -c "import laspy; print('laspy OK')" 2>&1 | tee -a "$LOG_FILE"

echo "" | tee -a "$LOG_FILE"
echo "=== SETUP COMPLETE: $(date) ===" | tee -a "$LOG_FILE"
echo "To use: conda activate $ENV_NAME"
