"""End-to-end training pipeline: load features, join labels, run ablation study."""

from __future__ import annotations

import importlib.util
import io
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

_spec_ablation = importlib.util.spec_from_file_location(
    "ablation",
    Path(__file__).parent / "ablation.py",
)
_abl = importlib.util.module_from_spec(_spec_ablation)
_spec_ablation.loader.exec_module(_abl)
run_ablation = _abl.run_ablation
build_ablation_report = _abl.build_ablation_report


STRUCTURAL_FEATURES: list[str] = [
    "height_m", "area_m2", "n_points", "crown_volume_m3",
    "point_density_2d", "point_density_3d",
    "h_p10", "h_p25", "h_p50", "h_p75", "h_p90", "h_p95",
    "h_mean", "h_std", "h_skew", "h_kurt", "h_cv",
    "hw_ratio", "crown_elongation", "crown_solidity",
    "crown_asymmetry", "crown_eccentricity",
    "intensity_mean", "intensity_std", "intensity_cv",
    "return_penetration_ratio", "mean_return_number",
]

SPECTRAL_FEATURES: list[str] = [
    "mean_r", "mean_g", "mean_b",
    "std_r", "std_g", "std_b",
    "median_r", "median_g", "median_b",
    "p10_r", "p10_g", "p10_b",
    "p25_r", "p25_g", "p25_b",
    "p50_r", "p50_g", "p50_b",
    "p75_r", "p75_g", "p75_b",
    "p90_r", "p90_g", "p90_b",
    "p95_r", "p95_g", "p95_b",
    "ratio_rg", "ratio_rb", "ratio_gb",
    "gli", "vari", "exg", "exgr", "ndi", "tgi", "rgbvi", "veg",
    "r_norm", "g_norm", "b_norm",
    "brightness", "saturation_mean", "saturation_std",
    "skew_r", "skew_g", "skew_b",
    "kurt_r", "kurt_g", "kurt_b",
    "range_r", "range_g", "range_b",
    "corr_rg", "corr_rb", "corr_gb",
    "apex_r", "apex_g", "apex_b",
    "upper_r", "upper_g", "upper_b",
    "lower_r", "lower_g", "lower_b",
    "gradient_r", "gradient_g", "gradient_b",
    "sunlit_fraction",
    "sunlit_r_mean", "sunlit_g_mean", "sunlit_b_mean",
    "shaded_r_mean", "shaded_g_mean", "shaded_b_mean",
    "corr_hag_r", "corr_hag_g", "corr_hag_b",
    "corr_intensity_r", "corr_intensity_g", "corr_intensity_b",
    "crown_base_height", "ground_fraction_under_crown",
    "intensity_corrected_mean",
]


def load_labeled_features(
    feature_path: str | Path,
    join_path: str | Path,
    struct_cols: list[str] | None = None,
    spectral_cols: list[str] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    if struct_cols is None:
        struct_cols = STRUCTURAL_FEATURES
    if spectral_cols is None:
        spectral_cols = SPECTRAL_FEATURES

    with open(str(feature_path), "rb") as f:
        buf = f.read()
    features = pd.read_parquet(io.BytesIO(buf))
    join_df = pd.read_csv(join_path)

    joined = features.merge(join_df, on="treeID", how="inner")
    joined = joined.dropna(subset=["Especie"])

    X_struct = joined[struct_cols]
    X_spectral = joined[spectral_cols]
    y = joined["Especie"].astype(str)

    return X_struct, X_spectral, y


def run_pipeline(
    feature_path: str | Path,
    join_path: str | Path,
    output_path: str | Path,
    struct_cols: list[str] | None = None,
    spectral_cols: list[str] | None = None,
    n_splits: int = 5,
    threshold_pp: float = 2.0,
    n_estimators: int = 100,
    random_state: int = 42,
    class_weight: str | dict | None = "balanced_subsample",
    max_depth: int | None = 10,
    min_samples_leaf: int = 2,
) -> dict[str, Any]:
    X_struct, X_spectral, y = load_labeled_features(
        feature_path, join_path, struct_cols, spectral_cols
    )
    result_struct, result_combined = run_ablation(
        X_struct, X_spectral, y, n_splits=n_splits,
        n_estimators=n_estimators, random_state=random_state,
        class_weight=class_weight, max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
    )
    report = build_ablation_report(
        result_struct, result_combined, threshold_pp=threshold_pp
    )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        json.dump(report, f, indent=2)

    logger.info(
        "Ablation complete: structural macro-F1=%.4f, combined=%.4f, delta=%.4fpp, accepted=%s",
        report["struct_only_macro_f1"],
        report["combined_macro_f1"],
        report["rgb_improvement_pp"],
        report["rgb_accepted"],
    )

    return report


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--feature-path", required=True)
    parser.add_argument("--join-path", required=True)
    parser.add_argument("--output-path", required=True)
    parser.add_argument("--n-splits", type=int, default=5)
    parser.add_argument("--threshold-pp", type=float, default=2.0)
    parser.add_argument("--n-estimators", type=int, default=100)
    parser.add_argument("--random-state", type=int, default=42)
    parser.add_argument("--class-weight", default="balanced_subsample")
    parser.add_argument("--max-depth", type=int, default=10)
    parser.add_argument("--min-samples-leaf", type=int, default=2)
    args = parser.parse_args()
    run_pipeline(
        args.feature_path,
        args.join_path,
        args.output_path,
        n_splits=args.n_splits,
        threshold_pp=args.threshold_pp,
        n_estimators=args.n_estimators,
        random_state=args.random_state,
        class_weight=args.class_weight,
        max_depth=args.max_depth,
        min_samples_leaf=args.min_samples_leaf,
    )
