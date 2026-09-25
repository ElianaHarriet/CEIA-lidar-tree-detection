#!/usr/bin/env python3
"""Filtrar arboles por grupo, probabilidad y altura. Uso INTA: marcacion y muestreo."""
import argparse
import sys
from pathlib import Path

CANDIDATES = [
    "forest_lidar_pipeline/data/06_reporting/species_predictions.gpkg",
]


def resolve(path_arg):
    if path_arg:
        p = Path(path_arg)
        if p.exists():
            return p
        sys.exit(f"error: no existe --input {p}")
    for c in CANDIDATES:
        if Path(c).exists():
            return Path(c)
    sys.exit("error: no se encontro species_predictions.gpkg (pasa --input)")


def main():
    ap = argparse.ArgumentParser(description="Filtrar arboles por grupo/probabilidad/altura")
    ap.add_argument("--input", default=None)
    ap.add_argument("--grupo", default=None,
                    help="Valor de predicted_species (ej. Dominante, SCLO)")
    ap.add_argument("--min-prob", type=float, default=None,
                    help="Probabilidad minima del grupo predicho (0-1)")
    ap.add_argument("--min-height", type=float, default=None)
    ap.add_argument("--max-height", type=float, default=None)
    ap.add_argument("--min-points", type=int, default=None)
    ap.add_argument("--output", default=None, help="Archivo salida (.gpkg/.geojson/.csv)")
    ap.add_argument("--format", choices=["table", "csv"], default="table")
    args = ap.parse_args()

    import geopandas as gpd

    inp = resolve(args.input)
    try:
        gdf = gpd.read_file(inp, layer="predictions")
    except Exception:
        gdf = gpd.read_file(inp)

    n0 = len(gdf)
    if args.grupo is not None:
        valid = sorted(gdf["predicted_species"].unique())
        if args.grupo not in valid:
            sys.exit(f"error: --grupo {args.grupo} no existe; valores: {valid}")
        gdf = gdf[gdf["predicted_species"] == args.grupo]
    if args.min_prob is not None:
        prob_col = f"prob_{args.grupo}" if args.grupo else None
        if prob_col and prob_col in gdf.columns:
            gdf = gdf[gdf[prob_col] >= args.min_prob]
        else:
            keep = None
            for val in gdf["predicted_species"].unique():
                pc = f"prob_{val}"
                if pc in gdf.columns:
                    m = (gdf["predicted_species"] == val) & (gdf[pc] >= args.min_prob)
                    keep = m if keep is None else (keep | m)
            if keep is None:
                sys.exit("error: sin columnas prob_* para --min-prob")
            gdf = gdf[keep]
    if args.min_height is not None:
        gdf = gdf[gdf["height_m"] >= args.min_height]
    if args.max_height is not None:
        gdf = gdf[gdf["height_m"] <= args.max_height]
    if args.min_points is not None:
        gdf = gdf[gdf["n_points"] >= args.min_points]

    print(f"{len(gdf)} de {n0} arboles")
    if not gdf.empty:
        print(gdf["predicted_species"].value_counts().to_string())
    if args.format == "csv" or (args.output and args.output.endswith(".csv")):
        out_cols = [c for c in ["treeID", "height_m", "n_points", "predicted_species"]
                    if c in gdf.columns] + sorted([c for c in gdf.columns if c.startswith("prob_")])
        if args.output:
            gdf.drop(columns="geometry").to_csv(args.output, index=False)
            print(f"escrito: {args.output}")
        else:
            print(gdf[out_cols].head(20).to_csv(index=False))
    elif args.output:
        gdf.to_file(args.output, driver="GPKG" if args.output.endswith(".gpkg") else None)
        print(f"escrito: {args.output}")
    elif not gdf.empty and args.format == "table":
        cols = [c for c in ["treeID", "height_m", "n_points", "predicted_species"] if c in gdf.columns]
        print(gdf[cols].head(20).to_string(index=False))


if __name__ == "__main__":
    main()
