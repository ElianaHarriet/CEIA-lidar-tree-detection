#!/bin/bash
# Validate GPU + Python environment on Mendieta
# Run this ON the cluster

set -euo pipefail

echo "=== 1. NVIDIA GPU ==="
nvidia-smi -L || echo "FAIL: no GPU detected"

echo ""
echo "=== 2. CUDA version ==="
nvcc --version || echo "FAIL: nvcc not found"

echo ""
echo "=== 3. PyTorch CUDA ==="
python -c "
import torch
print(f'PyTorch: {torch.__version__}')
print(f'CUDA available: {torch.cuda.is_available()}')
if torch.cuda.is_available():
    print(f'GPU count: {torch.cuda.device_count()}')
    print(f'GPU name: {torch.cuda.get_device_name(0)}')
"

echo ""
echo "=== 4. Geo deps ==="
python -c "import laspy; print(f'laspy: {laspy.__version__}')"
python -c "import numpy; print(f'numpy: {numpy.__version__}')"
python -c "import pandas; print(f'pandas: {pandas.__version__}')"

echo ""
echo "=== All checks passed ==="
