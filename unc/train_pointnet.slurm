#!/bin/bash
#SBATCH --job-name=pointnet_h7
#SBATCH --partition=multi
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --gres=gpu:1
#SBATCH --time=1-00:00:00
#SBATCH --mail-type=ALL
## Uncomment and set your email to get job notifications:
#SBATCH --mail-user=eharriet@fi.uba.ar

. /etc/profile

# Activate conda environment
eval "$(~/miniconda3/bin/conda shell.bash hook)"
conda activate pointnet

cd ~/ceia-proyecto/forest_lidar_pipeline

# Train PointNet++ with spatial CV
# batch_size=8 for GPU memory (A30 24GB); DVC uses 32 from params.yaml for CPU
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
