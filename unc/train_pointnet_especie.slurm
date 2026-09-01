#!/bin/bash
#SBATCH --job-name=pn_train_especie
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --gres=gpu:1
#SBATCH --time=00:55:00
#SBATCH --mail-type=ALL
#SBATCH --mail-user=eharriet@fi.uba.ar

. /etc/profile
eval "$(~/miniconda3/bin/conda shell.bash hook)"
conda activate pointnet
cd ~/ceia-proyecto/forest_lidar_pipeline
# HU8 especie draft — best from tune 12×60: lr 0.00723, wd 0.001707, dropout 0.58, batch 4, n_points 1024, hidden 32 64 128 256, use_rgb false, macro-F1 0.177
python steps/09_pointnet/train.py \
    --cloud-dir data/04_features/tree_clouds_labeled \
    --fold-path data/06_reporting/fold_assignments.csv \
    --output-dir data/06_reporting/pointnet_results_especie \
    --n-points 1024 \
    --n-folds 3 \
    --epochs 60 \
    --batch-size 4 \
    --lr 0.007234279845665418 \
    --weight-decay 0.0017079750342958238 \
    --dropout 0.5800422539062542 \
    --patience 10 \
    --seed 42 \
    --device cuda \
    --use-rgb false \
    --gpu-available true \
    --hidden-channels 32 64 128 256 \
    --taxonomy-level especie
