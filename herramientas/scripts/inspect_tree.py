#!/usr/bin/env python3
"""Inspeccionar un arbol por ID: altura, puntos, prediccion y features.

  inspect_tree.py --tree-id 3
  inspect_tree.py --tree-id 3 --level especie --format json

--data-dir y --feat-dir son independientes: apuntar el primero a otro dataset
no hace que las features se lean del repo.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import FEAT as FEAT_DIR  # noqa: E402
from _common import RPT  # noqa: E402

FEAT_FILE = "tree_features.parquet"
PRED_DIRS = {"grupo": "species_predictions", "especie": "species_predictions_especie"}
FEATURE_COLS = ["area_m2", "crown_volume_m3", "point_density_2d", "h_p95", "h_mean"]


def read_layer(gpd, path, layer):
    try:
        return gpd.read_file(path, layer=layer)
    except Exception:
        return gpd.read_file(path)


def main():
    ap = argparse.ArgumentParser(description="Inspeccionar arbol por treeID")
    ap.add_argument("--tree-id", type=int, required=True)
    ap.add_argument("--data-dir", default=str(RPT),
                    help="Carpeta 06_reporting (trees.gpkg + predictions.csv)")
    ap.add_argument("--feat-dir", default=str(FEAT_DIR),
                    help=f"Carpeta 04_features (de donde se lee {FEAT_FILE})")
    ap.add_argument("--no-features", action="store_true",
                    help="No leer el parquet de features")
    ap.add_argument("--level", choices=["grupo", "especie"], default="grupo")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    args = ap.parse_args()

    import geopandas as gpd
    import pandas as pd

    data_dir = Path(args.data_dir)
    feat_dir = Path(args.feat_dir)
    if not data_dir.exists():
        sys.exit(f"error: no existe --data-dir {data_dir}")

    trees_p = data_dir / "trees.gpkg"
    pred_p = data_dir / PRED_DIRS[args.level] / "predictions.csv"
    for p in (trees_p, pred_p):
        if not p.exists():
            sys.exit(f"error: falta {p}")

    feat = None
    feat_p = feat_dir / FEAT_FILE
    if not args.no_features:
        if not feat_dir.exists():
            print(f"aviso: no existe --feat-dir {feat_dir}; se omiten las features",
                  file=sys.stderr)
        elif not feat_p.exists():
            print(f"aviso: falta {feat_p}; se omiten las features "
                  f"(usa --no-features para silenciar)", file=sys.stderr)
        else:
            feat = pd.read_parquet(feat_p)

    trees = read_layer(gpd, trees_p, "apices")
    pred = pd.read_csv(pred_p)
    for name, df, need in (("trees", trees, ("treeID", "height_m", "n_points")),
                           ("predictions", pred, ("treeID", "predicted_species"))):
        missing = [c for c in need if c not in df.columns]
        if missing:
            sys.exit(f"error: {name} sin columnas {missing}")

    rt = trees[trees["treeID"] == args.tree_id]
    if rt.empty:
        sys.exit(f"error: arbol {args.tree_id} no encontrado (n={len(trees)})")
    rp = pred[pred["treeID"] == args.tree_id]
    rf = feat[feat["treeID"] == args.tree_id] if feat is not None else None

    t = rt.iloc[0]
    info = {
        "treeID": int(args.tree_id),
        "level": args.level,
        "height_m": round(float(t["height_m"]), 2),
        "n_points": int(t["n_points"]),
        "predicted_species": rp.iloc[0]["predicted_species"] if not rp.empty else None,
    }
    if not rp.empty:
        for c in sorted(c for c in rp.columns if c.startswith("prob_")):
            info[c] = round(float(rp.iloc[0][c]), 4)
    if rf is not None and not rf.empty:
        for c in FEATURE_COLS:
            if c in rf.columns:
                info[c] = round(float(rf.iloc[0][c]), 2)

    if args.format == "json":
        print(json.dumps(info, indent=2))
    else:
        print(f"Arbol {info['treeID']} ({info['level']})")
        print(f"  Altura: {info['height_m']} m")
        print(f"  Puntos: {info['n_points']}")
        probs = {k: v for k, v in info.items() if k.startswith("prob_")}
        top = max(probs, key=probs.get) if probs else None
        print(f"  Prediccion: {info['predicted_species']}" +
              (f" ({top}={probs[top]})" if top else ""))
        extra = {k: v for k, v in info.items()
                 if k not in ("treeID", "level", "height_m", "n_points",
                              "predicted_species") and not k.startswith("prob_")}
        if extra:
            print("  Features:")
            for k, v in extra.items():
                print(f"    {k}: {v}")


if __name__ == "__main__":
    main()
