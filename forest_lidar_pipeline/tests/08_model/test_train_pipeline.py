from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "train",
    Path(__file__).parent.parent.parent / "steps" / "08_model" / "train.py",
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)
load_labeled_features = mod.load_labeled_features
run_pipeline = mod.run_pipeline

STRUCTURAL_COLS = [

    "height_m", "area_m2", "n_points", "crown_volume_m3",
    "point_density_2d", "point_density_3d",
    "h_p10", "h_p25", "h_p50", "h_p75", "h_p90", "h_p95",
    "h_mean", "h_std", "h_skew", "h_kurt", "h_cv",
    "hw_ratio", "crown_elongation", "crown_solidity",
    "crown_asymmetry", "crown_eccentricity",
    "intensity_mean", "intensity_std", "intensity_cv",
    "return_penetration_ratio", "mean_return_number",
]
RGB_COLS = [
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
STRUTURAL_COLS = STRUCTURAL_COLS  # backward-compatible alias


@pytest.fixture
def feature_path(tmp_path):
    np.random.seed(42)
    all_cols = ["treeID", "qc_flag"] + STRUTURAL_COLS + RGB_COLS
    n = 60
    df = pd.DataFrame(np.random.randn(n, len(all_cols)), columns=all_cols)
    df["treeID"] = range(1, n + 1)
    df["qc_flag"] = ""
    path = tmp_path / "features.parquet"
    buf = io.BytesIO()
    df.to_parquet(buf)
    with open(str(path), "wb") as f:
        f.write(buf.getvalue())
    return path


@pytest.fixture
def join_path(tmp_path):
    n = 60
    df = pd.DataFrame({
        "Arbol": range(1, n + 1),
        "Especie": ["SCLO"] * 20 + ["CAPA"] * 15 + ["ASQU"] * 10 + ["ANCO"] * 8 + ["HAIM"] * 7,
        "treeID": range(1, n + 1),
        "distance_m": [0.0] * n,
    })
    path = tmp_path / "spatial_join.csv"
    df.to_csv(path, index=False)
    return path


class TestLoadLabeledFeatures:
    def test_returns_dataframe_with_species(self, feature_path, join_path):
        X_struct, X_spectral, y = load_labeled_features(
            feature_path, join_path, STRUTURAL_COLS, RGB_COLS
        )
        assert isinstance(X_struct, pd.DataFrame)
        assert isinstance(X_spectral, pd.DataFrame)
        assert isinstance(y, pd.Series)
        assert "SCLO" in y.values

    def test_struct_columns_match(self, feature_path, join_path):
        X_struct, _, _ = load_labeled_features(
            feature_path, join_path, STRUTURAL_COLS, RGB_COLS
        )
        assert set(X_struct.columns) == set(STRUTURAL_COLS)

    def test_spectral_columns_match(self, feature_path, join_path):
        _, X_spectral, _ = load_labeled_features(
            feature_path, join_path, STRUTURAL_COLS, RGB_COLS
        )
        assert set(X_spectral.columns) == set(RGB_COLS)


class TestRunPipeline:
    def test_returns_report(self, tmp_path, feature_path, join_path):
        report = run_pipeline(
            str(feature_path),
            str(join_path),
            str(tmp_path / "ablation_report.json"),
            STRUTURAL_COLS,
            RGB_COLS,
        )
        assert isinstance(report, dict)
        assert "rgb_accepted" in report

    def test_saves_json(self, tmp_path, feature_path, join_path):
        output_path = tmp_path / "ablation_report.json"
        run_pipeline(
            str(feature_path),
            str(join_path),
            str(output_path),
            STRUTURAL_COLS,
            RGB_COLS,
        )
        assert output_path.exists()
        with open(output_path) as f:
            data = json.load(f)
        assert "rgb_accepted" in data
