#!/bin/bash
#SBATCH --job-name=test-gpu
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --gres=gpu:1
#SBATCH --time=00:05:00
#SBATCH --output=test_gpu_%j.out

. /etc/profile

echo "=== Hostname ==="
hostname

echo "=== nvidia-smi ==="
nvidia-smi

echo "=== CUDA version ==="
nvcc --version

echo "=== Job complete ==="
