#!/bin/bash
#SBATCH --job-name=test_net
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --gres=gpu:1
#SBATCH --time=0-00:05:00

. /etc/profile

echo "=== Testing network ==="
curl -sI https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh | head -3
echo "EXIT: $?"

echo "=== Testing pip ==="
pip3 --version 2>&1 || pip --version 2>&1 || echo "no pip"

echo "=== Testing python ==="
python3 --version 2>&1 || python --version 2>&1 || echo "no python"

echo "=== Testing module ==="
module avail 2>&1 | head -5 || echo "no module"
