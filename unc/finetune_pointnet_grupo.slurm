#!/bin/bash
#SBATCH --job-name=pn_ft_grupo
#SBATCH --partition=short
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --gres=gpu:1
#SBATCH --time=00:45:00
#SBATCH --mail-type=ALL
#SBATCH --mail-user=eharriet@fi.uba.ar

. /etc/profile
eval "$(~/miniconda3/bin/conda shell.bash hook)"
conda activate pointnet
cd ~/ceia-proyecto/forest_lidar_pipeline
# Fine-tune PointNet grupo — best HP from tuning trial_9 (0.556) with frozen backbone and low LR
# Uses 15-feat tabular best as reference; PointNet fine-tune with 2 frozen blocks, low LR 1e-4
python steps/09_pointnet/train.py \
    --cloud-dir data/04_features/tree_clouds_labeled \
    --fold-path data/06_reporting/fold_assignments.csv \
    --output-dir data/06_reporting/pointnet_results_finetuned_grupo \
    --n-points 4096 \
    --n-folds 3 \
    --epochs 30 \
    --batch-size 4 \
    --lr 0.0001 \
    --weight-decay 0.0001 \
    --dropout 0.1 \
    --patience 8 \
    --seed 42 \
    --device cuda \
    --use-rgb false \
    --gpu-available true \
    --hidden-channels 32 64 128 \
    --taxonomy-level grupo \
    --freeze-blocks 2
