#!/usr/bin/env python3
"""Exportar subconjunto por bbox: ogr2ogr recorte de GPKG."""
import argparse
import subprocess
from pathlib import Path

parser = argparse.ArgumentParser(description="Recortar GPKG por bbox")
parser.add_argument("--bbox", required=True, help="xmin,ymin,xmax,ymax en EPSG:5346 (ej. 444500,7513000,445000,7513500)")
parser.add_argument("--input", default="forest_lidar_pipeline/data/06_reporting/species_predictions.gpkg", help="GPKG entrada")
parser.add_argument("--output", default="subset.gpkg", help="GPKG salida")
args = parser.parse_args()

bbox = args.bbox.split(",")
if len(bbox) != 4:
    raise SystemExit("bbox debe ser xmin,ymin,xmax,ymax")

xmin, ymin, xmax, ymax = bbox
inp = Path(args.input)
if not inp.exists():
    inp = Path("../forest_lidar_pipeline/data/06_reporting/species_predictions.gpkg")
out = Path(args.output)

# Usa ogr2ogr si está instalado y funciona, si no usa geopandas
def run_ogr2ogr():
    cmd = ["ogr2ogr", "-f", "GPKG", str(out), str(inp), "-spat", xmin, ymin, xmax, ymax]
    print("Ejecutando:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print(f"Subconjunto creado: {out}")
    return True

def run_geopandas():
    import geopandas as gpd
    from shapely.geometry import box
    gdf = gpd.read_file(inp)
    bbox_geom = box(float(xmin), float(ymin), float(xmax), float(ymax))
    subset = gdf[gdf.geometry.within(bbox_geom)]
    subset.to_file(out, driver="GPKG")
    print(f"Subconjunto con geopandas: {len(subset)} de {len(gdf)} árboles en {out}")
    return True

try:
    if run_ogr2ogr():
        pass
except (FileNotFoundError, subprocess.CalledProcessError) as e:
    print(f"ogr2ogr falló ({e}), usando geopandas...")
    run_geopandas()
