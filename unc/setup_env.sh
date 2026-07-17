#!/bin/bash
# Setup Python environment for PointNet++ on Mendieta
# Run this ON the cluster after SSH login

set -euo pipefail

ENV_NAME="pointnet"
PYTHON_VERSION="3.11"

# Install Miniconda if not present
if [ ! -d "$HOME/miniconda3" ]; then
    echo "Installing Miniconda..."
    wget https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh -O /tmp/miniconda.sh
    bash /tmp/miniconda.sh -b -p "$HOME/miniconda3"
    rm /tmp/miniconda.sh
fi

# Init conda
eval "$("$HOME/miniconda3/bin/conda" shell.bash hook)"

# Create env
conda create -y -n "$ENV_NAME" python="$PYTHON_VERSION"
conda activate "$ENV_NAME"

# Install core ML deps
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# Install PointNet++ deps
pip install torch-cluster torch-scatter torch-sparse torch-geometric

# Install LiDAR + data deps
pip install laspy[lazrs] numpy pandas pyarrow scikit-learn

# Verify
echo ""
echo "=== Verification ==="
python -c "import torch; print(f'PyTorch {torch.__version__}, CUDA available: {torch.cuda.is_available()}')"
python -c "import torch_geometric; print(f'PyG {torch_geometric.__version__}')"
python -c "import laspy; print('laspy OK')"

echo ""
echo "Environment '$ENV_NAME' ready!"
