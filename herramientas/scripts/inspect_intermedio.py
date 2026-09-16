#!/usr/bin/env python3
"""Inspeccionar intermedio: DTM, DSM, CHM y nubes normalizadas."""
import argparse
from pathlib import Path
import rasterio
import laspy

parser = argparse.ArgumentParser(description="Inspeccionar intermedio")
parser.add_argument("--tile", default="IA_LIDAR_Data_001_tile_001_002", help="Tile ID sin sufijo")
parser.add_argument("--data-dir", default="forest_lidar_pipeline/data/04_features", help="Ruta a 04_features")
args = parser.parse_args()

tile = args.tile
data_dir = Path(args.data_dir)
if not data_dir.exists():
    data_dir = Path("../forest_lidar_pipeline/data/04_features")

for name in ["dtm", "dsm"]:
    path = data_dir / name / f"{tile}_{name}.tif"
    if path.exists():
        with rasterio.open(path) as src:
            arr = src.read(1)
            print(f"{name}: {arr.shape} min {arr.min():.1f} max {arr.max():.1f} dtype {arr.dtype}")
    else:
        print(f"{name} no encontrado: {path}")

# CHM local
chm_path = Path("herramientas/intermedio/chm_sample.tif")
if chm_path.exists():
    with rasterio.open(chm_path) as src:
        arr = src.read(1)
        print(f"chm_sample: {arr.shape} min {arr.min():.1f} max {arr.max():.1f}")

# Nube normalizada
norm_path = data_dir / "normalized_tiles" / f"{tile}.laz"
if norm_path.exists():
    with laspy.open(norm_path) as f:
        hdr = f.header
        print(f"normalized {tile}: {hdr.point_count} puntos")
