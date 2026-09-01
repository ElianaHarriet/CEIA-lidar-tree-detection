#!/bin/bash
#SBATCH --job-name=pn_train_grupo38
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
# HU7 grupo n=38 — best from new tune 0.593: lr 0.00015, 1024 pts, 32 64 128, no RGB
python steps/09_pointnet/train.py \
    --cloud-dir data/04_features/tree_clouds_labeled \
    --fold-path data/06_reporting/fold_assignments.csv \
    --output-dir data/06_reporting/pointnet_results \
    --n-points 1024 \
    --n-folds 3 \
    --epochs 60 \
    --batch-size 8 \
    --lr 0.00015030900645056822 \
    --weight-decay 0.0000060803901902966035 \
    --dropout 0.22713637334632286 \
    --patience 10 \
    --seed 42 \
    --device cuda \
    --use-rgb false \
    --gpu-available true \
    --hidden-channels 32 64 128 \
    --taxonomy-level grupo
