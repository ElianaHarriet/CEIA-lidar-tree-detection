#!/bin/bash
#SBATCH --job-name=pn_tune_h8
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

# Optuna hyperparameter search for PointNet++ with spatial CV (GPU) — HU8 especie draft (5 clases, 34 muestras)
# Short partition <1h → prioridad
python steps/09_pointnet/tune_pointnet.py \
    --cloud-dir data/04_features/tree_clouds_labeled \
    --fold-path data/06_reporting/fold_assignments.csv \
    --output-dir data/06_reporting/pointnet_tuning_especie \
    --n-trials 12 \
    --epochs 60 \
    --patience 10 \
    --seed 42 \
    --device cuda \
    --taxonomy-level especie
