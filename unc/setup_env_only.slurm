#!/bin/bash
#SBATCH --job-name=setup_env
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --gres=gpu:1
#SBATCH --time=0-00:30:00
#SBATCH --mail-type=END

. /etc/profile

ENV_NAME="pointnet"

if [ -d "$HOME/miniconda3" ]; then
    echo "Miniconda already installed, checking env..."
else
    echo "=== Installing Miniconda ==="
    curl -sL https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh -o /tmp/miniconda.sh
    bash /tmp/miniconda.sh -b -p "$HOME/miniconda3"
    rm /tmp/miniconda.sh
fi

eval "$("$HOME/miniconda3/bin/conda" shell.bash hook)"

if conda env list | grep -q "^$ENV_NAME "; then
    echo "Env $ENV_NAME exists, updating..."
else
    echo "=== Creating env: $ENV_NAME ==="
    conda create -y -n "$ENV_NAME" python=3.11
fi

conda activate "$ENV_NAME"

echo "=== Installing PyTorch ==="
pip install torch torchvision torchaudio --quiet --index-url https://download.pytorch.org/whl/cu118

echo "=== Installing LiDAR deps ==="
pip install laspy[lazrs] numpy pandas pyarrow scikit-learn --quiet

echo "=== Verification ==="
python -c "
import torch, laspy, numpy, pandas
print(f'PyTorch {torch.__version__}, CUDA: {torch.cuda.is_available()}')
print(f'laspy {laspy.__version__}')
print('All deps OK')
"

echo "=== SETUP COMPLETE ==="
