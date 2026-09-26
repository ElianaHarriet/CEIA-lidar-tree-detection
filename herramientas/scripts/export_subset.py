#!/usr/bin/env python3
"""Exportar subconjunto espacial de arboles por bbox (EPSG:5346).

  export_subset.py --bbox "4444228,7514370,4445029,7515033" --output subset.gpkg

Intenta ogr2ogr y cae a geopandas si el binario no esta o falla. El nombre de
la capa es siempre 'predictions', sin depender del nombre del archivo de salida.
"""
import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import PRED_GPKG, PRED_LAYER, TARGET_EPSG  # noqa: E402

DEFAULT_IN = str(PRED_GPKG["grupo"])


def parse_bbox(text):
    parts = text.split(",")
    if len(parts) != 4:
        sys.exit("error: --bbox debe ser xmin,ymin,xmax,ymax")
    try:
        xmin, ymin, xmax, ymax = map(float, parts)
    except ValueError:
        sys.exit("error: bbox no numerico")
    if not (xmin < xmax and ymin < ymax):
        sys.exit("error: bbox invalido (xmin<xmax, ymin<ymax)")
    return xmin, ymin, xmax, ymax


def main():
    ap = argparse.ArgumentParser(
        description="Recortar GPKG por bbox xmin,ymin,xmax,ymax (EPSG:5346)")
    ap.add_argument("--bbox", required=True, help="xmin,ymin,xmax,ymax")
    ap.add_argument("--input", default=DEFAULT_IN)
    ap.add_argument("--output", default="subset.gpkg")
    ap.add_argument("--overwrite", action="store_true",
                    help="Permitir reemplazar un --output existente")
    args = ap.parse_args()

    xmin, ymin, xmax, ymax = parse_bbox(args.bbox)

    inp = Path(args.input)
    if not inp.exists():
        sys.exit(f"error: no existe --input {args.input} (corre el pipeline)")
    out = Path(args.output)
    if out.exists() and not args.overwrite:
        sys.exit(f"error: {out} ya existe; pasa --overwrite para reemplazarlo")
    if out.parent and not out.parent.exists():
        out.parent.mkdir(parents=True, exist_ok=True)

    try:
        cmd = ["ogr2ogr", "-f", "GPKG", str(out), str(inp),
               "-nln", PRED_LAYER, "-overwrite",
               "-spat", str(xmin), str(ymin), str(xmax), str(ymax)]
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(f"escrito: {out} (ogr2ogr, capa '{PRED_LAYER}')")
        return
    except FileNotFoundError:
        print("ogr2ogr no instalado, usando geopandas...", file=sys.stderr)
    except subprocess.CalledProcessError as e:
        print(f"ogr2ogr fallo, usando geopandas: {e.stderr[:300]}", file=sys.stderr)

    import geopandas as gpd
    from shapely.geometry import box

    try:
        gdf = gpd.read_file(inp, layer=PRED_LAYER)
    except Exception:
        gdf = gpd.read_file(inp)
    if gdf.crs is None:
        sys.exit("error: el GPKG no declara CRS; se requiere EPSG:5346")
    op = gdf if gdf.crs.to_epsg() == TARGET_EPSG else gdf.to_crs(epsg=TARGET_EPSG)
    if gdf.crs.to_epsg() != TARGET_EPSG:
        print(f"aviso: reproyectado a EPSG:{TARGET_EPSG} para el recorte", file=sys.stderr)
    subset = op[op.geometry.intersects(box(xmin, ymin, xmax, ymax))]
    if out.exists():
        out.unlink()
    subset.to_file(out, driver="GPKG", layer=PRED_LAYER)
    print(f"escrito: {out} (capa '{PRED_LAYER}', {len(subset)} de {len(gdf)} "
          f"arboles, geopandas)")


if __name__ == "__main__":
    main()
