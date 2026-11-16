"""Step 17b (HU6): Integrate RGB spectral features per tree into feature table.

Reads segmented tiles from data/04_features/segmented_tiles_dedup/ (with treeID
and red/green/blue extra dims) and existing features from tree_features.parquet,
computes per-tree RGB spectral features, and writes augmented feature table.

Outputs:
  - data/04_features/tree_features_with_rgb.parquet
  - data/06_reporting/rgb_qc_report.json

Usage:
    uv run python steps/07_features/rgb_integration.py
"""

from __future__ import annotations

import importlib
import json
import logging
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

_project_root = Path(__file__).resolve().parents[2]
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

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

warnings.filterwarnings("ignore", category=RuntimeWarning)

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
SEGMENTED_DIR = REPO_ROOT / "data" / "04_features" / "segmented_tiles_dedup"
FEATURES_PARQUET = REPO_ROOT / "data" / "04_features" / "tree_features.parquet"
PARQUET_OUT = REPO_ROOT / "data" / "04_features" / "tree_features_with_rgb.parquet"
DICT_OUT = REPO_ROOT / "data" / "06_reporting" / "features_dictionary.yaml"
QC_OUT = REPO_ROOT / "data" / "06_reporting" / "rgb_qc_report.json"
PARAMS_FILE = REPO_ROOT / "params.yaml"

LAZ_CHUNK_SIZE = 100_000

_DEFAULT_PARAMS: dict = {
    "enable": True,
    "scale_8bit": True,
    "percentiles": [10, 25, 50, 75, 90, 95],
    "brightness_threshold": 0.5,
    "n_jobs": 1,
}

RGB_PERCENTILE_COLS = [
    f"p{p}_{ch}"
    for p in _DEFAULT_PARAMS["percentiles"]
    for ch in ("r", "g", "b")
]

RGB_BASE_COLS: list[str] = [
    "mean_r", "mean_g", "mean_b",
    "std_r", "std_g", "std_b",
    "median_r", "median_g", "median_b",
    *RGB_PERCENTILE_COLS,
    "ratio_rg", "ratio_rb", "ratio_gb",
]

EXTENDED_COLS: list[str] = [
    # Vegetation indices
    "gli", "vari", "exg", "exgr", "ndi", "tgi", "rgbvi", "veg",
    # Normalized RGB
    "r_norm", "g_norm", "b_norm", "brightness",
    "saturation_mean", "saturation_std",
    # Spectral texture
    "skew_r", "skew_g", "skew_b",
    "kurt_r", "kurt_g", "kurt_b",
    "range_r", "range_g", "range_b",
    "corr_rg", "corr_rb", "corr_gb",
    # Apex RGB
    "apex_r", "apex_g", "apex_b",
    # Vertical RGB
    "upper_r", "upper_g", "upper_b",
    "lower_r", "lower_g", "lower_b",
    "gradient_r", "gradient_g", "gradient_b",
    # Sunlit/shaded
    "sunlit_fraction",
    "sunlit_r_mean", "sunlit_g_mean", "sunlit_b_mean",
    "shaded_r_mean", "shaded_g_mean", "shaded_b_mean",
    # Spectral-structural correlations
    "corr_hag_r", "corr_hag_g", "corr_hag_b",
    "corr_intensity_r", "corr_intensity_g", "corr_intensity_b",
    # Crown base
    "crown_base_height", "ground_fraction_under_crown",
    # Scan
    "intensity_corrected_mean",
]

RGB_COLS = RGB_BASE_COLS + EXTENDED_COLS


def _load_params() -> dict:
    if not PARAMS_FILE.exists():
        return dict(_DEFAULT_PARAMS)
    with PARAMS_FILE.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    rgb_feats = data.get("features", {}).get("rgb", {})
    return {k: rgb_feats.get(k, v) for k, v in _DEFAULT_PARAMS.items()}


def _collect_tree_rgb_single_tile(laz_path: Path) -> dict[int, dict]:
    tree_rgb: dict[int, dict] = {}
    with laspy.open(laz_path) as reader:
        for chunk in reader.chunk_iterator(LAZ_CHUNK_SIZE):
            ids = np.asarray(chunk["treeID"], dtype=np.int64)
            valid = ids != -1
            if not valid.any():
                continue

            valid_ids = ids[valid]
            dim_names = list(chunk.point_format.dimension_names)

            if all(d in dim_names for d in ("red", "green", "blue")):
                red = np.asarray(chunk["red"], dtype=np.float64)[valid]
                green = np.asarray(chunk["green"], dtype=np.float64)[valid]
                blue = np.asarray(chunk["blue"], dtype=np.float64)[valid]
            else:
                red = np.full(valid.sum(), float("nan"), dtype=np.float64)
                green = np.full(valid.sum(), float("nan"), dtype=np.float64)
                blue = np.full(valid.sum(), float("nan"), dtype=np.float64)

            # Additional dims for extended features
            if "classification" in dim_names:
                classification = np.asarray(chunk["classification"], dtype=np.uint8)[valid]
            else:
                classification = np.full(valid.sum(), 0, dtype=np.uint8)

            if "scan_angle_rank" in dim_names:
                scan_angle = np.asarray(chunk["scan_angle_rank"], dtype=np.int8)[valid]
            else:
                scan_angle = np.full(valid.sum(), 0, dtype=np.int8)

            if "intensity" in dim_names:
                intensity = np.asarray(chunk["intensity"], dtype=np.float64)[valid]
            else:
                intensity = np.full(valid.sum(), float("nan"), dtype=np.float64)

            if "HeightAboveGround" in dim_names:
                hag = np.asarray(chunk["HeightAboveGround"], dtype=np.float64)[valid]
            else:
                hag = np.asarray(chunk.z, dtype=np.float64)[valid]

            for raw_tid in np.unique(valid_ids):
                tid = int(raw_tid)
                mask = valid_ids == raw_tid
                if tid not in tree_rgb:
                    tree_rgb[tid] = {"r": [], "g": [], "b": [],
                                     "classification": [], "scan_angle": [],
                                     "intensity": [], "hag": []}
                rec = tree_rgb[tid]
                rec["r"].append(red[mask])
                rec["g"].append(green[mask])
                rec["b"].append(blue[mask])
                rec["classification"].append(classification[mask])
                rec["scan_angle"].append(scan_angle[mask])
                rec["intensity"].append(intensity[mask])
                rec["hag"].append(hag[mask])

    # Orden por treeID: en paralelo las teselas terminan en orden distinto en
    # cada corrida, y el orden de las filas define los bytes del parquet.
    for tid in sorted(tree_rgb.keys()):
        rec = tree_rgb[tid]
        tree_rgb[tid] = {
            "r": np.concatenate(rec["r"]),
            "g": np.concatenate(rec["g"]),
            "b": np.concatenate(rec["b"]),
            "classification": np.concatenate(rec["classification"]),
            "scan_angle": np.concatenate(rec["scan_angle"]),
            "intensity": np.concatenate(rec["intensity"]),
            "hag": np.concatenate(rec["hag"]),
        }

    return tree_rgb


def _compute_rgb_for_tree(
    tid: int,
    pts: dict[str, np.ndarray] | None,
    params: dict,
) -> dict:
    row: dict = {"treeID": tid}
    if pts is None:
        for col in RGB_COLS:
            row[col] = float("nan")
        return row

    row.update(
        _feature_computations_mod.compute_rgb_stats(
            pts["r"], pts["g"], pts["b"],
            scale_8bit=params["scale_8bit"],
            percentiles=params["percentiles"],
        )
    )

    # Extended features
    r, g, b = pts["r"], pts["g"], pts["b"]
    scale = params["scale_8bit"]

    row.update(_feature_computations_mod.compute_vegetation_indices(r, g, b))
    row.update(_feature_computations_mod.compute_normalized_rgb(r, g, b))
    row.update(_feature_computations_mod.compute_spectral_texture(r, g, b))
    row.update(_feature_computations_mod.compute_apex_rgb(r, g, b, pts["hag"], scale_8bit=scale))
    row.update(_feature_computations_mod.compute_vertical_rgb(r, g, b, pts["hag"], scale_8bit=scale))
    row.update(_feature_computations_mod.compute_sunlit_shaded(
        r, g, b, brightness_threshold=params.get("brightness_threshold", 0.5)
    ))
    row.update(_feature_computations_mod.compute_spectral_correlations(
        r, g, b, pts["hag"], pts["intensity"]
    ))
    row.update(_feature_computations_mod.compute_crown_base(
        pts["classification"], pts["hag"]
    ))
    row.update(_feature_computations_mod.compute_scan_features(
        pts["scan_angle"], pts["intensity"]
    ))

    return row


def _run_qc(df: pd.DataFrame, params: dict) -> dict:
    n_total = len(df)
    rgb_cols_in_df = [c for c in RGB_COLS if c in df.columns]
    missing_counts = df[rgb_cols_in_df].isna().sum().to_dict()
    missing_rate_pct: dict[str, float] = {
        c: round(float(cnt / n_total * 100), 2) if n_total > 0 else 0.0
        for c, cnt in missing_counts.items()
    }
    overall = (
        sum(v for v in missing_rate_pct.values()) / len(missing_rate_pct)
        if missing_rate_pct
        else 0.0
    )

    channel_stats = {}
    for ch, col in [("R", "mean_r"), ("G", "mean_g"), ("B", "mean_b")]:
        s = df[col].dropna()
        if len(s) == 0:
            channel_stats[ch] = {"n_valid": 0, "all_zero": True}
        else:
            channel_stats[ch] = {
                "n_valid": int(len(s)),
                "mean": round(float(s.mean()), 2),
                "std": round(float(s.std()), 2),
                "min": round(float(s.min()), 2),
                "max": round(float(s.max()), 2),
                "p25": round(float(s.quantile(0.25)), 2),
                "p50": round(float(s.median()), 2),
                "p75": round(float(s.quantile(0.75)), 2),
                "pct_zero": round(float((s == 0).mean() * 100), 2),
            }

    ratio_stats = {}
    for name in ("ratio_rg", "ratio_rb", "ratio_gb"):
        if name not in df.columns:
            continue
        s = df[name].dropna()
        if len(s) == 0:
            ratio_stats[name] = {"n_valid": 0}
        else:
            ratio_stats[name] = {
                "n_valid": int(len(s)),
                "mean": round(float(s.mean()), 4),
                "std": round(float(s.std()), 4),
                "min": round(float(s.min()), 4),
                "max": round(float(s.max()), 4),
                "p25": round(float(s.quantile(0.25)), 4),
                "p50": round(float(s.median()), 4),
                "p75": round(float(s.quantile(0.75)), 4),
            }

    # Extended feature stats summary
    extended_present = [c for c in EXTENDED_COLS if c in df.columns]
    extended_stats = {}
    if extended_present:
        valid_counts = df[extended_present].notna().sum()
        extended_stats["n_valid_min"] = int(valid_counts.min())
        extended_stats["n_valid_max"] = int(valid_counts.max())
        extended_stats["n_features"] = len(extended_present)

    return {
        "status": "OK" if overall < 2.0 else "WARNING",
        "n_trees_total": n_total,
        "n_with_rgb": int(df[rgb_cols_in_df].notna().all(axis=1).sum()),
        "missing_rate_pct_overall": round(overall, 2),
        "channel_stats": channel_stats,
        "ratio_stats": ratio_stats,
        "extended_stats": extended_stats,
        "params_used": params,
    }


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
    t_start = time.time()

    params = _load_params()
    if not params.get("enable", True):
        logger.info("RGB integration disabled via params (features.rgb.enable=false)")
        return

    n_jobs = int(params.get("n_jobs", 1))

    logger.info("Loading existing features from %s", FEATURES_PARQUET)
    base_df = pd.read_parquet(FEATURES_PARQUET)
    logger.info("Loaded %d tree records", len(base_df))

    tile_dir = SEGMENTED_DIR
    if not tile_dir.exists():
        logger.warning("%s not found, trying segmented_tiles", tile_dir)
        tile_dir = REPO_ROOT / "data" / "04_features" / "segmented_tiles"
        if not tile_dir.exists():
            raise FileNotFoundError(
                f"No segmented tiles found in {SEGMENTED_DIR} or segmented_tiles"
            )

    laz_files = sorted(tile_dir.glob("*.laz"))
    if not laz_files:
        raise FileNotFoundError(f"No LAZ tiles found in {tile_dir}")
    logger.info("Processing %d tiles from %s (n_jobs=%d)", len(laz_files), tile_dir, n_jobs)

    tree_rgb: dict[int, dict] = {}
    if n_jobs > 1 and len(laz_files) > 1:
        t_par = time.time()
        with ProcessPoolExecutor(max_workers=n_jobs) as executor:
            futures = {executor.submit(_collect_tree_rgb_single_tile, p): p for p in laz_files}
            for future in as_completed(futures):
                path = futures[future]
                try:
                    tile_data = future.result()
                    tree_rgb.update(tile_data)
                except Exception as exc:
                    logger.error("[%s] ERROR: %s", path.name, exc)
        logger.info("Parallel tile processing took %.2fs", time.time() - t_par)
    else:
        for laz_path in laz_files:
            try:
                tile_data = _collect_tree_rgb_single_tile(laz_path)
                tree_rgb.update(tile_data)
                logger.info("  %s: %d trees", laz_path.name, len(tile_data))
            except Exception as exc:
                logger.error("[%s] ERROR: %s", laz_path.name, exc)

    logger.info("Collected RGB data for %d trees", len(tree_rgb))

    rgb_rows: list[dict] = []
    all_tids = base_df["treeID"].tolist()
    for tid in all_tids:
        pts = tree_rgb.get(int(tid))
        row = _compute_rgb_for_tree(int(tid), pts, params)
        rgb_rows.append(row)

    rgb_df = pd.DataFrame(rgb_rows)
    merged = base_df.merge(rgb_df, on="treeID", how="left")

    logger.info("Running QC\u2026")
    qc = _run_qc(merged, params)

    PARQUET_OUT.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(PARQUET_OUT, index=False)
    logger.info("Wrote %s (%d rows, %d cols)", PARQUET_OUT, len(merged), len(merged.columns))

    QC_OUT.parent.mkdir(parents=True, exist_ok=True)
    with QC_OUT.open("w", encoding="utf-8") as f:
        json.dump(qc, f, indent=2, default=str)
    logger.info("Wrote %s", QC_OUT)

    elapsed = time.time() - t_start
    logger.info(
        "RGB integration complete: %.1f seconds, %d/%d trees with all RGB features",
        elapsed,
        qc["n_with_rgb"],
        qc["n_trees_total"],
    )
    if qc["missing_rate_pct_overall"] >= 2.0:
        logger.warning(
            "Missing rate %.2f%% exceeds 2%% threshold",
            qc["missing_rate_pct_overall"],
        )


if __name__ == "__main__":
    main()
