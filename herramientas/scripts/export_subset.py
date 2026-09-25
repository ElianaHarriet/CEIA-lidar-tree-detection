#!/usr/bin/env python3
"""Exportar subconjunto espacial de arboles por bbox (EPSG:5346)."""
import argparse
import subprocess
import sys
from pathlib import Path

DEFAULT_IN = "forest_lidar_pipeline/data/06_reporting/species_predictions.gpkg"


def main():
    ap = argparse.ArgumentParser(description="Recortar GPKG por bbox xmin,ymin,xmax,ymax (EPSG:5346)")
    ap.add_argument("--bbox", required=True, help="xmin,ymin,xmax,ymax")
    ap.add_argument("--input", default=DEFAULT_IN)
    ap.add_argument("--output", default="subset.gpkg")
    args = ap.parse_args()

    parts = args.bbox.split(",")
    if len(parts) != 4:
        sys.exit("error: --bbox debe ser xmin,ymin,xmax,ymax")
    try:
        xmin, ymin, xmax, ymax = map(float, parts)
    except ValueError:
        sys.exit("error: bbox no numerico")
    if not (xmin < xmax and ymin < ymax):
        sys.exit("error: bbox invalido (xmin<xmax, ymin<ymax)")

    inp = Path(args.input)
    if not inp.exists():
        sys.exit(f"error: no existe --input {args.input} (corre el pipeline)")
    out = Path(args.output)

    try:
        cmd = ["ogr2ogr", "-f", "GPKG", str(out), str(inp),
               "-spat", str(xmin), str(ymin), str(xmax), str(ymax)]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(f"escrito: {out} (ogr2ogr)")
        return
    except FileNotFoundError:
        print("ogr2ogr no instalado, usando geopandas...", file=sys.stderr)
    except subprocess.CalledProcessError as e:
        print(f"ogr2ogr fallo, usando geopandas: {e.stderr[:300]}", file=sys.stderr)

    import geopandas as gpd
    from shapely.geometry import box

    try:
        gdf = gpd.read_file(inp, layer="predictions")
    except Exception:
        gdf = gpd.read_file(inp)
    if gdf.crs is None:
        sys.exit("error: el GPKG no declara CRS; se requiere EPSG:5346")
    op = gdf if gdf.crs.to_epsg() == 5346 else gdf.to_crs(epsg=5346)
    if gdf.crs.to_epsg() != 5346:
        print("aviso: reproyectado a EPSG:5346 para el recorte", file=sys.stderr)
    subset = op[op.geometry.intersects(box(xmin, ymin, xmax, ymax))]
    subset.to_file(out, driver="GPKG")
    print(f"escrito: {out} ({len(subset)} de {len(gdf)} arboles, geopandas)")


if __name__ == "__main__":
    main()
