#!/bin/bash
#SBATCH --job-name=pointnet_h7
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --gres=gpu:1
#SBATCH --time=00:55:00
#SBATCH --mail-type=ALL
## Uncomment and set your email to get job notifications:
#SBATCH --mail-user=eharriet@fi.uba.ar

. /etc/profile

# Activate conda environment
eval "$(~/miniconda3/bin/conda shell.bash hook)"
conda activate pointnet

cd ~/ceia-proyecto/forest_lidar_pipeline

# Train PointNet++ with spatial CV — HU7 grupo (2 clases, best from tune_pointnet_grupo)
# Para HU8 especie: --taxonomy-level especie --output-dir data/06_reporting/pointnet_results_especie
python steps/09_pointnet/train.py \
    --cloud-dir data/04_features/tree_clouds_labeled \
    --fold-path data/06_reporting/fold_assignments.csv \
    --output-dir data/06_reporting/pointnet_results \
    --n-points 1024 \
    --n-folds 3 \
    --epochs 60 \
    --batch-size 4 \
    --lr 0.0001124 \
    --weight-decay 0.0000027 \
    --dropout 0.219 \
    --patience 12 \
    --seed 42 \
    --device cuda \
    --use-rgb true \
    --gpu-available true \
    --hidden-channels 32 64 128 256 \
    --taxonomy-level grupo
