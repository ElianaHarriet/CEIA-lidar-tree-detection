#!/bin/bash
#SBATCH --job-name=pt_setup_train
#SBATCH --partition=multi
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --gres=gpu:1
#SBATCH --time=1-00:00:00
#SBATCH --mail-type=ALL
#SBATCH --mail-user=eharriet@fi.uba.ar

# Combined environment setup + PointNet++ training
# Dependencies installed from requirements-mendieta.txt (single source of truth)

. /etc/profile

ENV_NAME="pointnet"
MINICONDA_DIR="${HOME}/miniconda3"
ENV_TARBALL="${HOME}/${ENV_NAME}_env.tar.gz"
REQ_FILE="${HOME}/ceia-proyecto/unc/requirements-mendieta.txt"
PYTORCH_URL="https://download.pytorch.org/whl/cu118"

# ── Install Miniconda if needed ──
if [ ! -d "$MINICONDA_DIR" ]; then
    echo "=== Installing Miniconda ==="
    curl -sL https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh -o /tmp/miniconda.sh
    bash /tmp/miniconda.sh -b -p "$MINICONDA_DIR"
    rm /tmp/miniconda.sh
fi

eval "$("$MINICONDA_DIR/bin/conda" shell.bash hook)"

# ── Setup env: tarball or create ──
if [ -f "$ENV_TARBALL" ]; then
    echo "=== Extracting env from tarball ($ENV_TARBALL) ==="
    mkdir -p "${MINICONDA_DIR}/envs/${ENV_NAME}"
    tar xzf "$ENV_TARBALL" -C "${MINICONDA_DIR}/envs/${ENV_NAME}"
    echo "Tarball extracted ($(du -sh ${MINICONDA_DIR}/envs/${ENV_NAME} | cut -f1))"
elif conda env list | grep -q "^${ENV_NAME} "; then
    echo "=== Env $ENV_NAME already exists ==="
else
    echo "=== Creating conda env: ${ENV_NAME} ==="
    conda create -y -n "$ENV_NAME" python=3.11
fi

conda activate "$ENV_NAME" || {
    echo "FATAL: Cannot activate env ${ENV_NAME}"
    exit 1
}

# ── Install/update all deps from requirements file ──
if [ -f "$REQ_FILE" ]; then
    echo "=== Installing deps from $REQ_FILE ==="
    pip install -r "$REQ_FILE" --quiet --extra-index-url "$PYTORCH_URL"
else
    echo "WARNING: $REQ_FILE not found — installing known deps"
    pip install laspy[lazrs] numpy pandas pyarrow scikit-learn pyyaml --quiet
    pip install torch torchvision torchaudio --quiet --index-url "$PYTORCH_URL"
fi

# ── Verify GPU ──
echo "=== GPU check ==="
python -c "import torch; print(f'PyTorch {torch.__version__}, CUDA: {torch.cuda.is_available()}')"
nvidia-smi -L

# ── Train ──
echo "=== Running PointNet++ training ==="
cd ~/ceia-proyecto/forest_lidar_pipeline

python steps/09_pointnet/train.py \
    --cloud-dir data/04_features/tree_clouds_labeled \
    --fold-path data/06_reporting/fold_assignments.csv \
    --output-dir data/06_reporting/pointnet_results \
    --n-points 2048 \
    --n-folds 3 \
    --epochs 100 \
    --batch-size 8 \
    --lr 0.001 \
    --weight-decay 0.001 \
    --dropout 0.7 \
    --patience 10 \
    --seed 42 \
    --device cuda \
    --use-rgb true \
    --gpu-available true \
    --hidden-channels 32 64 128 256

echo "=== Training complete ==="
ls -la data/06_reporting/pointnet_results/
