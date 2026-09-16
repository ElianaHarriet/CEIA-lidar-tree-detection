#!/usr/bin/env python3
"""Comparar modelos por métrica."""
import argparse
import json
from pathlib import Path
import pandas as pd

parser = argparse.ArgumentParser(description="Comparar modelos")
parser.add_argument("--metric", default="macro_f1", help="Métrica: macro_f1, balanced_accuracy, accuracy")
parser.add_argument("--data-dir", default="forest_lidar_pipeline/data/06_reporting", help="Ruta a 06_reporting")
args = parser.parse_args()

data_dir = Path(args.data_dir)
if not data_dir.exists():
    data_dir = Path("../forest_lidar_pipeline/data/06_reporting")

comp = Path(data_dir / "model_results/comparison.json")
if not comp.exists():
    comp = Path(data_dir / "consolidated_report/consolidated_report.json")

if comp.exists():
    with open(comp) as f:
        data = json.load(f)
    print(f"Métrica: {args.metric}")
    # Consolidated report tiene estructura anidada
    if "model_results" in str(comp):
        for k, v in data.items():
            if isinstance(v, dict) and args.metric in v:
                print(f"  {k}: {v[args.metric]:.3f}")
    else:
        # comparison.json simple
        for k in ["rf", "xgb", "lgbm", "pointnet"]:
            if k in data:
                print(f"  {k}: {data[k].get(args.metric, '—')}")
else:
    # Fallback a CSV
    csv = data_dir / "model_results/comparison.csv"
    if csv.exists():
        df = pd.read_csv(csv)
        print(df.to_string())
    else:
        print(f"No se encontró {comp}")
