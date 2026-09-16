#!/usr/bin/env python3
"""Inspeccionar un árbol por ID: muestra CHM, métricas y predicción."""
import argparse
from pathlib import Path
import pandas as pd
import geopandas as gpd

parser = argparse.ArgumentParser(description="Inspeccionar árbol por treeID")
parser.add_argument("--tree-id", type=int, required=True, help="ID del árbol (ej. 10)")
parser.add_argument("--data-dir", default="forest_lidar_pipeline/data/06_reporting", help="Ruta a 06_reporting")
args = parser.parse_args()

tree_id = args.tree_id
data_dir = Path(args.data_dir)
if not data_dir.exists():
    data_dir = Path("../forest_lidar_pipeline/data/06_reporting")

# Carga predicciones y features
trees = gpd.read_file(data_dir / "trees.gpkg", layer="apices")
pred = pd.read_csv(data_dir / "species_predictions/predictions.csv")
feat = pd.read_parquet(data_dir.parent / "04_features/tree_features.parquet")

row_tree = trees[trees["treeID"] == tree_id]
row_pred = pred[pred["treeID"] == tree_id]
row_feat = feat[feat["treeID"] == tree_id]

if row_tree.empty:
    print(f"Árbol {tree_id} no encontrado en trees.gpkg")
    exit(1)

print(f"Árbol {tree_id}")
print(f"  Altura: {row_tree.iloc[0].get('height_m', '—')} m")
print(f"  Puntos: {row_tree.iloc[0].get('n_points', '—')}")
if not row_pred.empty:
    print(f"  Predicción: {row_pred.iloc[0]['predicted_species']} (prob {row_pred.iloc[0].get('prob_Dominante', row_pred.iloc[0].get('prob_SCLO', '—')):.2f})")
if not row_feat.empty:
    cols = [c for c in ["height_m", "area_m2", "crown_volume_m3", "point_density_2d"] if c in row_feat.columns]
    print("  Features:")
    for c in cols:
        print(f"    {c}: {row_feat.iloc[0][c]:.2f}")

# Intento de mostrar PNG de inspección si existe
png = Path(f"forest_lidar_pipeline/outputs/figures/tree_inspection/tree_{tree_id}.png")
if not png.exists():
    png = Path(f"../forest_lidar_pipeline/outputs/figures/tree_inspection/tree_{tree_id}.png")
if png.exists():
    print(f"  Imagen: {png} (abrir con visor de imágenes)")
else:
    print(f"  Sin imagen de inspección para {tree_id}, ver viewer/muestra/tree_1004.png como ejemplo")
