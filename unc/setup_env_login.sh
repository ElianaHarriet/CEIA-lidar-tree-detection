#!/bin/bash
# Setup PointNet++ environment on Mendieta login node
# Installs ALL deps from requirements-mendieta.txt (single source of truth)
# Uses mamba for 3-5x faster dependency resolution
# Run via: nohup bash setup_env_login.sh > setup_env.log 2>&1 &
#
# After completion, creates a tarball for reuse on compute nodes

set -euo pipefail

ENV_NAME="pointnet"
LOG_FILE="${HOME}/setup_env_${ENV_NAME}.log"
REQ_FILE="${HOME}/ceia-proyecto/unc/requirements-mendieta.txt"
PYTORCH_URL="https://download.pytorch.org/whl/cu118"

echo "=== Starting env setup: $(date) ===" | tee -a "$LOG_FILE"

# ── Package manager: prefer mamba ──
if command -v mamba &>/dev/null; then
    PKG_MGR="mamba"
elif [ -f "$HOME/miniconda3/bin/mamba" ]; then
    PKG_MGR="$HOME/miniconda3/bin/mamba"
else
    PKG_MGR="conda"
    echo "mamba not found — installing it" | tee -a "$LOG_FILE"
    eval "$("$HOME/miniconda3/bin/conda" shell.bash hook)"
    conda install -y -n base conda-forge::mamba 2>&1 | tail -3
    PKG_MGR="mamba"
fi
echo "Package manager: $PKG_MGR" | tee -a "$LOG_FILE"

eval "$("$HOME/miniconda3/bin/conda" shell.bash hook)"

# ── Create env ──
echo "=== Creating env: $ENV_NAME (conda-forge) ===" | tee -a "$LOG_FILE"
"$PKG_MGR" create -y -n "$ENV_NAME" --override-channels -c conda-forge python=3.11 2>&1 | tee -a "$LOG_FILE"

echo "=== Activating ===" | tee -a "$LOG_FILE"
conda activate "$ENV_NAME"

# ── Install ALL deps from requirements file ──
if [ -f "$REQ_FILE" ]; then
    echo "=== Installing deps from $REQ_FILE ===" | tee -a "$LOG_FILE"
    pip install -r "$REQ_FILE" --quiet --extra-index-url "$PYTORCH_URL" 2>&1 | tee -a "$LOG_FILE"
else
    echo "WARNING: $REQ_FILE not found — installing manually" | tee -a "$LOG_FILE"
    pip install torch torchvision torchaudio --quiet --index-url "$PYTORCH_URL" 2>&1 | tee -a "$LOG_FILE"
    pip install laspy[lazrs] numpy pandas pyarrow scikit-learn pyyaml --quiet 2>&1 | tee -a "$LOG_FILE"
fi

# ── Verification ──
echo "=== Verification ===" | tee -a "$LOG_FILE"
python -c "
import torch, laspy, yaml
print(f'PyTorch {torch.__version__}, CUDA: {torch.cuda.is_available()}')
print('yaml OK')
" 2>&1 | tee -a "$LOG_FILE"

# ── Tarball for compute nodes ──
echo "=== Creating tarball for reuse ===" | tee -a "$LOG_FILE"
tar czf "${HOME}/${ENV_NAME}_env.tar.gz" -C "$HOME/miniconda3/envs/$ENV_NAME" . 2>&1 | tee -a "$LOG_FILE"
echo "Tarball: ${HOME}/${ENV_NAME}_env.tar.gz ($(du -sh ${HOME}/${ENV_NAME}_env.tar.gz | cut -f1))" | tee -a "$LOG_FILE"

echo "=== COMPLETE: $(date) ===" | tee -a "$LOG_FILE"
