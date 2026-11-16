"""Step 17 (HU5): Extract structural features per tree from segmented point clouds.

Reads segmented tiles from data/04_features/segmented_tiles_dedup/ (with treeID
and HeightAboveGround extra dims) and the tree vector outputs from
generate_tree_outputs to compute per-tree structural features.

Outputs:
  - data/04_features/tree_features.parquet
  - data/04_features/tree_features.csv
  - data/06_reporting/features_dictionary.yaml
  - data/06_reporting/features_qc_report.json

Usage:
    uv run python steps/07_features/extract_features.py
"""

from __future__ import annotations

import importlib
import json
import logging
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

_project_root = Path(__file__).resolve().parents[2]
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

import geopandas as gpd
import laspy
import numpy as np
import pandas as pd
import yaml

_feature_computations_mod = importlib.import_module(
    "steps.07_features.feature_computations"
)
_feature_dictionary_mod = importlib.import_module(
    "steps.07_features.feature_dictionary"
)

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
SEGMENTED_DIR = REPO_ROOT / "data" / "04_features" / "segmented_tiles_dedup"
GPKG_PATH = REPO_ROOT / "data" / "06_reporting" / "trees.gpkg"
PARQUET_OUT = REPO_ROOT / "data" / "04_features" / "tree_features.parquet"
CSV_OUT = REPO_ROOT / "data" / "04_features" / "tree_features.csv"
DICT_OUT = REPO_ROOT / "data" / "06_reporting" / "features_dictionary.yaml"
QC_OUT = REPO_ROOT / "data" / "06_reporting" / "features_qc_report.json"
PARAMS_FILE = REPO_ROOT / "params.yaml"

LAZ_CHUNK_SIZE = 100_000

_DEFAULT_PARAMS: dict = {
    "voxel_size_m": 0.5,
    "height_percentiles": [10, 25, 50, 75, 90, 95],
    "min_points_per_tree": 20,
    "n_jobs": 1,
}

FEATURE_COLS: list[str] = [
    "crown_volume_m3",
    "h_p10", "h_p25", "h_p50", "h_p75", "h_p90", "h_p95",
    "h_mean", "h_std", "h_skew", "h_kurt", "h_cv",
    "hw_ratio",
    "crown_elongation", "crown_solidity",
    "crown_asymmetry", "crown_eccentricity",
    "intensity_mean", "intensity_std", "intensity_cv",
    "return_penetration_ratio", "mean_return_number",
]


def _load_params() -> dict:
    if not PARAMS_FILE.exists():
        return dict(_DEFAULT_PARAMS)
    with PARAMS_FILE.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    feats = data.get("features", {})
    return {k: feats.get(k, v) for k, v in _DEFAULT_PARAMS.items()}


def _load_tree_ids(gpkg_path: Path) -> pd.DataFrame:
    if not gpkg_path.exists():
        raise FileNotFoundError(f"Trees GPKG not found: {gpkg_path}")
    crowns = gpd.read_file(gpkg_path, layer="crowns")
    return crowns[["treeID", "height_m", "area_m2", "n_points"]].copy()


def _collect_tree_points_single_tile(
    laz_path: Path,
) -> dict[int, dict]:
    tree_points: dict[int, dict] = {}
    with laspy.open(laz_path) as reader:
        for chunk in reader.chunk_iterator(LAZ_CHUNK_SIZE):
            ids = np.asarray(chunk["treeID"], dtype=np.int64)
            valid = ids != -1
            if not valid.any():
                continue

            valid_ids = ids[valid]
            xs = np.asarray(chunk.x, dtype=np.float64)[valid]
            ys = np.asarray(chunk.y, dtype=np.float64)[valid]

            if "HeightAboveGround" in chunk.point_format.dimension_names:
                hag = np.asarray(chunk["HeightAboveGround"], dtype=np.float64)[valid]
            else:
                hag = np.asarray(chunk.z, dtype=np.float64)[valid]

            dim_names = list(chunk.point_format.dimension_names)
            if "intensity" in dim_names:
                intensity = np.asarray(chunk["intensity"], dtype=np.float64)[valid]
            else:
                intensity = np.full(valid.sum(), float("nan"), dtype=np.float64)

            if "return_number" in dim_names:
                rn = np.asarray(chunk["return_number"], dtype=np.float64)[valid]
            else:
                rn = np.full(valid.sum(), float("nan"), dtype=np.float64)

            nr_name = "num_returns" if "num_returns" in dim_names else "number_of_returns"
            if nr_name in dim_names:
                nr = np.asarray(chunk[nr_name], dtype=np.float64)[valid]
            else:
                nr = np.full(valid.sum(), float("nan"), dtype=np.float64)

            for raw_tid in np.unique(valid_ids):
                tid = int(raw_tid)
                mask = valid_ids == raw_tid
                if tid not in tree_points:
                    tree_points[tid] = {
                        "x": [], "y": [], "hag": [],
                        "intensity": [], "return_num": [], "num_returns": [],
                    }
                rec = tree_points[tid]
                rec["x"].append(xs[mask])
                rec["y"].append(ys[mask])
                rec["hag"].append(hag[mask])
                rec["intensity"].append(intensity[mask])
                rec["return_num"].append(rn[mask])
                rec["num_returns"].append(nr[mask])

    # Orden por treeID: en paralelo las teselas terminan en orden distinto en
    # cada corrida, y el orden de las filas define los bytes del parquet.
    for tid in sorted(tree_points.keys()):
        rec = tree_points[tid]
        tree_points[tid] = {
            "x": np.concatenate(rec["x"]),
            "y": np.concatenate(rec["y"]),
            "hag": np.concatenate(rec["hag"]),
            "intensity": np.concatenate(rec["intensity"]),
            "return_num": np.concatenate(rec["return_num"]),
            "num_returns": np.concatenate(rec["num_returns"]),
        }

    return tree_points


def _compute_features_for_tree(
    tid: int,
    pts: dict[str, np.ndarray] | None,
    area_m2: float,
    n_points_gpkg: int,
    params: dict,
) -> dict:
    row: dict = {"treeID": tid, "qc_flag": ""}

    if pts is None or len(pts["hag"]) < params["min_points_per_tree"]:
        row["qc_flag"] = "insufficient_points"
        for col in FEATURE_COLS:
            row[col] = float("nan")
        return row

    hag = pts["hag"]
    x, y = pts["x"], pts["y"]

    vol = _feature_computations_mod.compute_crown_volume_voxel(
        x, y, hag, params["voxel_size_m"]
    )
    row["crown_volume_m3"] = vol

    pcts = _feature_computations_mod.compute_height_percentiles(
        hag, params["height_percentiles"]
    )
    row.update(pcts)

    vstats = _feature_computations_mod.compute_vertical_stats(hag)
    row.update(vstats)

    row["hw_ratio"] = _feature_computations_mod.compute_hw_ratio(
        float(np.max(hag)), area_m2
    )

    row["crown_elongation"] = _feature_computations_mod.compute_elongation(x, y)
    row["crown_solidity"] = _feature_computations_mod.compute_solidity(x, y, area_m2)

    row["crown_asymmetry"] = _feature_computations_mod.compute_crown_asymmetry(x, y)
    row["crown_eccentricity"] = _feature_computations_mod.compute_crown_eccentricity(
        x, y, hag, area_m2
    )

    istats = _feature_computations_mod.compute_intensity_stats(pts["intensity"])
    row.update(istats)

    rstats = _feature_computations_mod.compute_return_stats(
        pts["return_num"], pts["num_returns"]
    )
    row.update(rstats)

    if vol <= 0:
        row["qc_flag"] = "zero_volume"

    return row


def _run_qc(df: pd.DataFrame, params: dict,
            per_tile_timing: dict[str, float] | None = None) -> dict:
    n_total = len(df)
    missing_cols = [c for c in FEATURE_COLS if c in df.columns]
    missing_counts = df[missing_cols].isna().sum().to_dict()
    missing_rate_pct: dict[str, float] = {
        c: round(float(cnt / n_total * 100), 2) if n_total > 0 else 0.0
        for c, cnt in missing_counts.items()
    }

    n_flagged = int((df["qc_flag"] != "").sum())
    flag_series = df["qc_flag"].value_counts()
    flag_counts: dict[str, int] = {str(k): int(v) for k, v in flag_series.items()}

    stats: dict[str, dict] = {}
    for c in missing_cols:
        col_data = df[c].dropna()
        if len(col_data) > 0:
            stats[c] = {
                "min": float(col_data.min()),
                "max": float(col_data.max()),
                "mean": float(col_data.mean()),
                "median": float(col_data.median()),
                "std": float(col_data.std()),
            }

    overall_missing = (
        sum(v for v in missing_rate_pct.values()) / len(missing_rate_pct)
        if missing_rate_pct
        else 0.0
    )

    result: dict = {
        "status": "OK" if overall_missing < 2.0 else "WARNING",
        "n_trees_total": n_total,
        "n_trees_with_features": int(n_total - n_flagged),
        "missing_rate_pct_overall": round(overall_missing, 2),
        "qc_flags": flag_counts,
        "feature_stats": stats,
        "params_used": params,
    }

    if per_tile_timing:
        # Los tiempos NO van al reporte: son la duracion real de la corrida y
        # cambian en cada ejecucion, asi que el hash del artefacto cambiaria
        # siempre y la etapa nunca quedaria al dia. Van al log.
        logger.info(
            "Timing por tesela: n=%d total=%.2fs media=%.2fs mediana=%.2fs "
            "min=%.2fs max=%.2fs",
            len(per_tile_timing),
            sum(per_tile_timing.values()),
            float(sum(per_tile_timing.values()) / len(per_tile_timing)),
            float(sorted(per_tile_timing.values())[len(per_tile_timing) // 2]),
            min(per_tile_timing.values()),
            max(per_tile_timing.values()),
        )

    return result


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
    t_start = time.time()

    params = _load_params()
    n_jobs = int(params.get("n_jobs", 1))

    logger.info("Loading tree registry from %s", GPKG_PATH)
    base_df = _load_tree_ids(GPKG_PATH)
    logger.info("Loaded %d tree records", len(base_df))

    # Build a lookup for gpkg data
    gpkg_lookup: dict[int, tuple[float, float, int]] = {}
    for _, r in base_df.iterrows():
        gpkg_lookup[int(r["treeID"])] = (
            float(r["area_m2"]),
            float(r["n_points"]),
        )

    # Determine which segmented tiles dir exists
    tile_dir = SEGMENTED_DIR
    if not tile_dir.exists():
        logger.warning(
            "%s not found, trying segmented_tiles (pre-dedup)", tile_dir
        )
        tile_dir = REPO_ROOT / "data" / "04_features" / "segmented_tiles"
        if not tile_dir.exists():
            raise FileNotFoundError(
                f"No segmented tiles found in {SEGMENTED_DIR} or segmented_tiles"
            )

    laz_files = sorted(tile_dir.glob("*.laz"))
    if not laz_files:
        raise FileNotFoundError(f"No LAZ tiles found in {tile_dir}")
    logger.info("Processing %d tiles from %s (n_jobs=%d)", len(laz_files), tile_dir, n_jobs)

    tree_points: dict[int, dict] = {}
    per_tile_timing: dict[str, float] = {}
    if n_jobs > 1 and len(laz_files) > 1:
        t_par = time.time()
        with ProcessPoolExecutor(max_workers=n_jobs) as executor:
            futures = {executor.submit(_collect_tree_points_single_tile, p): p for p in laz_files}
            for future in as_completed(futures):
                path = futures[future]
                try:
                    tile_data = future.result()
                    tree_points.update(tile_data)
                    logger.info("  %s: %d trees", path.name, len(tile_data))
                except Exception as exc:
                    logger.error("[%s] ERROR collecting points: %s", path.name, exc)
        per_tile_timing["_parallel_total_sec"] = round(time.time() - t_par, 2)
    else:
        for laz_path in laz_files:
            t_tile = time.time()
            try:
                tile_data = _collect_tree_points_single_tile(laz_path)
                elapsed = round(time.time() - t_tile, 2)
                per_tile_timing[laz_path.name] = elapsed
                tree_points.update(tile_data)
                logger.info("  %s: %d trees (%.2fs)", laz_path.name, len(tile_data), elapsed)
            except Exception as exc:
                logger.error("[%s] ERROR collecting points: %s", laz_path.name, exc)

    logger.info("Collected point data for %d trees", len(tree_points))

    rows: list[dict] = []
    all_tids = base_df["treeID"].tolist()
    for tid in all_tids:
        area_m2, n_points_gpkg = gpkg_lookup.get(tid, (float("nan"), 0))
        pts = tree_points.get(int(tid))
        row = _compute_features_for_tree(
            int(tid), pts, area_m2, n_points_gpkg, params
        )
        rows.append(row)

    df = pd.DataFrame(rows)
    df = df.merge(base_df, on="treeID", how="left", suffixes=("", "_gpkg"))

    # Add derived densities
    df["point_density_2d"] = df["n_points"] / df["area_m2"]
    df["point_density_3d"] = df["n_points"] / df["crown_volume_m3"]

    logger.info("Running QC…")
    qc = _run_qc(df, params, per_tile_timing=per_tile_timing)

    PARQUET_OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(PARQUET_OUT, index=False)
    df.to_csv(CSV_OUT, index=False)
    logger.info(
        "Wrote %s (%d rows, %d cols)", PARQUET_OUT, len(df), len(df.columns)
    )
    logger.info("Wrote %s", CSV_OUT)

    _feature_dictionary_mod.write_dictionary(DICT_OUT)
    logger.info("Wrote %s", DICT_OUT)

    QC_OUT.parent.mkdir(parents=True, exist_ok=True)
    with QC_OUT.open("w", encoding="utf-8") as f:
        json.dump(qc, f, indent=2, default=str)
    logger.info("Wrote %s", QC_OUT)

    elapsed = time.time() - t_start
    logger.info(
        "Feature extraction complete: %.1f seconds, %d/%d trees with features",
        elapsed,
        qc["n_trees_with_features"],
        qc["n_trees_total"],
    )
    if qc["missing_rate_pct_overall"] >= 2.0:
        logger.warning(
            "Missing rate %.2f%% exceeds 2%% threshold",
            qc["missing_rate_pct_overall"],
        )


if __name__ == "__main__":
    main()
