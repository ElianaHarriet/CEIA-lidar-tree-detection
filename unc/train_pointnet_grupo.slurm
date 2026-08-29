#!/bin/bash
#SBATCH --job-name=pn_train_grupo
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
# HU7 grupo — best from tune 12×60: lr 0.004325, wd 0.002772, dropout 0.204, batch 4, n_points 4096, hidden 32 64 128, use_rgb false, macro-F1 0.556
python steps/09_pointnet/train.py \
    --cloud-dir data/04_features/tree_clouds_labeled \
    --fold-path data/06_reporting/fold_assignments.csv \
    --output-dir data/06_reporting/pointnet_results \
    --n-points 4096 \
    --n-folds 3 \
    --epochs 60 \
    --batch-size 4 \
    --lr 0.00432543242796456 \
    --weight-decay 0.0027728241828010635 \
    --dropout 0.20417127831871443 \
    --patience 10 \
    --seed 42 \
    --device cuda \
    --use-rgb false \
    --gpu-available true \
    --hidden-channels 32 64 128 \
    --taxonomy-level grupo
