#!/usr/bin/env python3
"""Inspeccionar un arbol por ID: altura, puntos, prediccion y features."""
import argparse
import json
import sys
from pathlib import Path

RPT = Path("forest_lidar_pipeline/data/06_reporting")
FEAT = Path("forest_lidar_pipeline/data/04_features/tree_features.parquet")


def main():
    ap = argparse.ArgumentParser(description="Inspeccionar arbol por treeID")
    ap.add_argument("--tree-id", type=int, required=True)
    ap.add_argument("--data-dir", default=str(RPT))
    ap.add_argument("--format", choices=["text", "json"], default="text")
    args = ap.parse_args()

    import geopandas as gpd
    import pandas as pd

    data_dir = Path(args.data_dir)
    if not data_dir.exists():
        sys.exit(f"error: no existe --data-dir {data_dir}")

    trees_p = data_dir / "trees.gpkg"
    pred_p = data_dir / "species_predictions" / "predictions.csv"
    if not trees_p.exists():
        sys.exit(f"error: falta {trees_p}")
    if not pred_p.exists():
        sys.exit(f"error: falta {pred_p}")

    trees = gpd.read_file(trees_p, layer="apices")
    pred = pd.read_csv(pred_p)
    feat = pd.read_parquet(FEAT) if FEAT.exists() else None

    rt = trees[trees["treeID"] == args.tree_id]
    if rt.empty:
        sys.exit(f"error: arbol {args.tree_id} no encontrado (n={len(trees)})")
    rp = pred[pred["treeID"] == args.tree_id]
    rf = feat[feat["treeID"] == args.tree_id] if feat is not None else None

    t = rt.iloc[0]
    info = {
        "treeID": int(args.tree_id),
        "height_m": round(float(t["height_m"]), 2),
        "n_points": int(t["n_points"]),
        "predicted_species": rp.iloc[0]["predicted_species"] if not rp.empty else None,
        "prob_Dominante": round(float(rp.iloc[0]["prob_Dominante"]), 4) if not rp.empty else None,
        "prob_Subdominante": round(float(rp.iloc[0]["prob_Subdominante"]), 4) if not rp.empty else None,
    }
    if rf is not None and not rf.empty:
        for c in ["area_m2", "crown_volume_m3", "point_density_2d", "h_p95", "h_mean"]:
            if c in rf.columns:
                info[c] = round(float(rf.iloc[0][c]), 2)

    if args.format == "json":
        print(json.dumps(info, indent=2))
    else:
        print(f"Arbol {info['treeID']}")
        print(f"  Altura: {info['height_m']} m")
        print(f"  Puntos: {info['n_points']}")
        print(f"  Prediccion: {info['predicted_species']} "
              f"(P_dom={info['prob_Dominante']}, P_sub={info['prob_Subdominante']})")
        extra = {k: v for k, v in info.items()
                 if k not in ("treeID", "height_m", "n_points", "predicted_species",
                              "prob_Dominante", "prob_Subdominante")}
        if extra:
            print("  Features:")
            for k, v in extra.items():
                print(f"    {k}: {v}")


if __name__ == "__main__":
    main()
