#!/bin/bash
# Validate GPU + Python environment on Mendieta
# Run this ON the cluster

set -uo pipefail

FAILED=0
check() {
    if ! eval "$@"; then
        echo "FAIL: $1"
        FAILED=1
    fi
}

echo "=== 1. NVIDIA GPU ==="
check "nvidia-smi -L"

echo ""
echo "=== 2. CUDA version ==="
check "nvcc --version"

echo ""
echo "=== 3. PyTorch CUDA ==="
check "python -c \"
import torch
print(f'PyTorch: {torch.__version__}')
print(f'CUDA available: {torch.cuda.is_available()}')
if torch.cuda.is_available():
    print(f'GPU count: {torch.cuda.device_count()}')
    print(f'GPU name: {torch.cuda.get_device_name(0)}')
\""

echo ""
echo "=== 4. Geo deps ==="
check "python -c \"import laspy; print(f'laspy: {laspy.__version__}')\""
check "python -c \"import numpy; print(f'numpy: {numpy.__version__}')\""
check "python -c \"import pandas; print(f'pandas: {pandas.__version__}')\""

echo ""
if [ "$FAILED" -eq 0 ]; then
    echo "=== All checks passed ==="
else
    echo "=== Some checks FAILED ==="
    exit 1
fi
