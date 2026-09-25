#!/usr/bin/env python3
"""Resumen por tesela y global: densidad, cobertura, conteo por grupo. Uso INTA: planificar parcelas."""
import argparse
import sys
from pathlib import Path

RPT = "forest_lidar_pipeline/data/06_reporting"


def pick(*names):
    for n in names:
        p = Path(RPT) / n
        if p.exists():
            return p
    sys.exit(f"error: no se encontro {names[0]} (corre el pipeline o pasa --tiles/--trees)")


def main():
    ap = argparse.ArgumentParser(description="Resumen por tesela y global")
    ap.add_argument("--tiles", default=None)
    ap.add_argument("--trees", default=None)
    ap.add_argument("--output", default=None, help="CSV de salida por tesela")
    args = ap.parse_args()

    import geopandas as gpd
    import pandas as pd

    tiles_p = Path(args.tiles) if args.tiles else pick("site_summary_tiles.geojson")
    trees_p = Path(args.trees) if args.trees else pick("species_predictions.gpkg")
    if args.tiles and not tiles_p.exists():
        sys.exit(f"error: no existe --tiles {tiles_p}")
    if args.trees and not trees_p.exists():
        sys.exit(f"error: no existe --trees {trees_p}")

    tiles = gpd.read_file(tiles_p)
    try:
        trees = gpd.read_file(trees_p, layer="predictions")
    except Exception:
        trees = gpd.read_file(trees_p)

    need_tiles = ["tile", "area_ha", "n_individuos", "densidad_ind_ha", "coverage_pct_net"]
    missing = [c for c in need_tiles if c not in tiles.columns]
    if missing:
        sys.exit(f"error: {tiles_p} sin columnas {missing}")
    has_pred = "predicted_species" in trees.columns

    # join espacial puntos -> teselas
    try:
        joined = gpd.sjoin(trees, tiles[["tile", "geometry"]], how="left", predicate="within")
    except Exception:
        joined = trees.copy()
        joined["tile"] = None

    base = tiles.set_index("tile")[["area_ha", "n_individuos", "densidad_ind_ha", "coverage_pct_net"]]
    if has_pred:
        grp = joined.groupby(["tile", "predicted_species"]).size().unstack(fill_value=0)
        out = base.join(grp)
        for c in ("Dominante", "Subdominante"):
            if c not in out.columns:
                out[c] = 0
    else:
        out = base
    out = out.reset_index()

    print(f"teselas: {len(out)}  arboles: {len(trees)}")
    if has_pred:
        print(trees["predicted_species"].value_counts().to_string())
    print(f"densidad media [ind/ha]: {out['densidad_ind_ha'].mean():.1f}  "
          f"cobertura mediana [%]: {out['coverage_pct_net'].median():.1f}")
    print()
    cols = ["tile", "n_individuos", "densidad_ind_ha", "coverage_pct_net"]
    if has_pred:
        cols += ["Dominante", "Subdominante"]
    print(out[cols].head(54).to_string(index=False))
    if args.output:
        out.to_csv(args.output, index=False)
        print(f"escrito: {args.output}")


if __name__ == "__main__":
    main()
