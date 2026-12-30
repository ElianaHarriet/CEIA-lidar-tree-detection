from __future__ import annotations

import argparse
import importlib.util
import logging
import sys
from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)


def _load_taxonomy_module():
    tax_path = Path(__file__).parent / "taxonomy.py"
    spec = importlib.util.spec_from_file_location("taxonomy_mod", tax_path)
    if spec and spec.loader:
        mod = importlib.util.module_from_spec(spec)
        sys.modules["taxonomy_mod"] = mod
        spec.loader.exec_module(mod)
        return mod
    return None


def get_primary_tile(
    x: float, y: float, origin_x: float, origin_y: float, tile_size: float = 100.0
) -> tuple[int, int]:
    i = int(np.floor((x - origin_x) / tile_size))
    j = int(np.floor((y - origin_y) / tile_size))
    return i, j


def assign_fold(
    trees: list[dict], n_folds: int = 3, method: str = "y_contiguous"
) -> list[dict]:
    if method != "y_contiguous":
        raise ValueError(f"Unknown method: {method}")
    if n_folds < 1:
        raise ValueError(f"n_folds must be >= 1, got {n_folds}")

    sorted_trees = sorted(trees, key=lambda t: t["y"])
    n = len(sorted_trees)

    for idx, tree in enumerate(sorted_trees):
        tree["fold_id"] = idx * n_folds // n if n > 0 else 0

    return sorted_trees


def load_origin(raw_path: str) -> tuple[float, float]:
    with laspy.open(raw_path) as f:
        h = f.header
    return h.x_min, h.y_min


def resolve_raw_path(raw_path: str) -> str:
    """Devuelve la ruta de un archivo LAZ/LAS concreto.

    Si ``raw_path`` es un directorio, toma el primer ``*.las``/``*.laz`` que
    encuentre (igual que hace ``tiling``), para que el nombre exacto del vuelo
    no este cableado. Si es un archivo, lo devuelve tal cual.
    """
    p = Path(raw_path)
    if p.is_file():
        return str(p)
    if p.is_dir():
        candidates = sorted(p.glob("*.las")) + sorted(p.glob("*.laz"))
        if candidates:
            return str(candidates[0])
        raise FileNotFoundError(
            f"No hay archivos .las/.laz en el directorio {raw_path}"
        )
    raise FileNotFoundError(f"No existe el vuelo: {raw_path}")


def build_fold_assignments(
    join_path: str,
    apices_path: str,
    raw_path: str,
    n_folds: int,
    method: str,
    taxonomy_path: str | Path | None = None,
) -> pd.DataFrame:
    join = pd.read_csv(join_path)
    matched = join[join["treeID"] != -1].copy()
    matched["treeID"] = matched["treeID"].astype(int)

    apices = gpd.read_file(apices_path, layer="apices")
    apices = apices[apices["treeID"].notna()].copy()
    apices["treeID"] = apices["treeID"].astype(int)

    labeled = matched.merge(apices[["treeID", "geometry"]], on="treeID", how="left")
    labeled = gpd.GeoDataFrame(labeled, geometry="geometry")
    has_geom = labeled.geometry.notna() & labeled.geometry.is_valid
    labeled = labeled[has_geom].copy()
    labeled["x"] = labeled.geometry.x
    labeled["y"] = labeled.geometry.y

    origin_x, origin_y = load_origin(raw_path)

    trees = []
    for _, row in labeled.iterrows():
        i, j = get_primary_tile(row["x"], row["y"], origin_x, origin_y)
        trees.append({
            "treeID": int(row["treeID"]),
            "y": float(row["y"]),
            "i": i,
            "j": j,
            "Especie": row["Especie"],
        })

    trees = assign_fold(trees, n_folds, method)

    result = pd.DataFrame([
        {
            "treeID": t["treeID"],
            "fold_id": t["fold_id"],
            "tile_i": t["i"],
            "tile_j": t["j"],
            "Especie": t["Especie"],
        }
        for t in trees
    ])

    # Enrich with Familia + Grupo for HU7 (grupo ecológico) while keeping Especie for HU8 draft
    tax_mod = _load_taxonomy_module()
    if tax_mod:
        result = tax_mod.add_family_column(
            result, species_col="Especie", family_col="Familia", taxonomy_path=taxonomy_path
        )
        result = tax_mod.add_group_column(
            result, species_col="Especie", group_col="Grupo", taxonomy_path=taxonomy_path
        )
    return result


def build_labeled_features(
    fold_path: str, feature_path: str, output_path: str
) -> None:
    folds = pd.read_csv(fold_path)
    # Prefer Grupo (HU7) if available, else Familia, else Especie
    if "Grupo" in folds.columns and folds["Grupo"].notna().any():
        labeled = folds[folds["Grupo"].notna()].copy()
    elif "Familia" in folds.columns and folds["Familia"].notna().any():
        labeled = folds[folds["Familia"].notna()].copy()
    else:
        labeled = folds[folds["Especie"].notna()].copy()
    features = pd.read_parquet(feature_path)
    merged = labeled.merge(features, on="treeID", how="inner")
    merged.to_parquet(output_path, index=False)
    logger.info(
        "Wrote %d rows x %d cols to %s", len(merged), len(merged.columns), output_path
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Assign spatial folds to labeled trees"
    )
    parser.add_argument("--join-path", required=True)
    parser.add_argument("--apices-path", required=True)
    parser.add_argument("--raw-path", required=True)
    parser.add_argument("--output-path", required=True)
    parser.add_argument("--n-folds", type=int, default=3)
    parser.add_argument("--method", default="y_contiguous")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--taxonomy-path", default=None, help="Path to taxonomy.yaml")
    parser.add_argument("--feature-path", help="Path to tree_features_with_rgb.parquet")
    parser.add_argument(
        "--features-output",
        default="data/06_reporting/labeled_features.parquet",
        help="Output path for merged labeled features Parquet",
    )
    args = parser.parse_args(argv)

    np.random.seed(args.seed)

    raw_path = resolve_raw_path(args.raw_path)

    result = build_fold_assignments(
        args.join_path,
        args.apices_path,
        raw_path,
        args.n_folds,
        args.method,
        taxonomy_path=args.taxonomy_path,
    )
    result.to_csv(args.output_path, index=False)
    logger.info("Wrote %d rows to %s", len(result), args.output_path)

    if args.feature_path:
        build_labeled_features(
            args.output_path, args.feature_path, args.features_output
        )


if __name__ == "__main__":
    main()
