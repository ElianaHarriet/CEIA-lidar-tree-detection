from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

_MODULE_PATH = Path(__file__).parent.parent.parent / "steps" / "09_pointnet" / "predict.py"


def _import_func(name: str):
    if not _MODULE_PATH.exists():
        pytest.fail(f"Module not found: {_MODULE_PATH}")
    spec = importlib.util.spec_from_file_location("predict_pointnet", _MODULE_PATH)
    if spec is None or spec.loader is None:
        pytest.fail(f"Cannot load module from {_MODULE_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, name):
        pytest.fail(f"{name} not implemented in predict.py")
    return getattr(mod, name)


def _write_tree_laz(path: Path, tid: int, n_pts: int, rng: np.random.RandomState):
    import laspy
    out = np.zeros(n_pts, dtype=[
        ("X", "f8"), ("Y", "f8"), ("Z", "f8"),
        ("treeID", "i8"), ("HeightAboveGround", "f8"),
        ("red", "u2"), ("green", "u2"), ("blue", "u2"),
    ])
    out["X"] = rng.uniform(4444200, 4444300, n_pts)
    out["Y"] = rng.uniform(7514300, 7514400, n_pts)
    out["Z"] = rng.uniform(300, 350, n_pts)
    out["treeID"] = tid
    out["HeightAboveGround"] = rng.uniform(5, 25, n_pts)
    out["red"] = rng.randint(0, 65535, n_pts)
    out["green"] = rng.randint(0, 65535, n_pts)
    out["blue"] = rng.randint(0, 65535, n_pts)
    header = laspy.LasHeader(point_format=7, version="1.4")
    header.scales = [0.001, 0.001, 0.001]
    header.offsets = [0.0, 0.0, 0.0]
    header.add_extra_dim(
        laspy.ExtraBytesParams(name="HeightAboveGround", type=np.dtype("f8"))
    )
    header.add_extra_dim(
        laspy.ExtraBytesParams(name="treeID", type=np.dtype("i8"))
    )
    record = laspy.ScaleAwarePointRecord.zeros(n_pts, header=header)
    for field in out.dtype.names:
        setattr(record, field, out[field])
    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(record)


@pytest.fixture
def pointnet_infra(temp_dir):
    np.random.seed(42)
    rng = np.random.RandomState(42)

    cloud_dir = temp_dir / "tree_clouds"
    cloud_dir.mkdir()
    species_names = ["SCLO", "CAPA", "ASQU"]

    for i in range(4):
        _write_tree_laz(cloud_dir / f"{i}.laz", i, 100, rng)

    fold_df = pd.DataFrame({
        "treeID": [0, 1, 2, 3],
        "fold_id": [0, 1, 2, 0],
        "Especie": ["SCLO", "CAPA", "ASQU", "SCLO"],
    })
    fold_path = temp_dir / "fold_assignments.csv"
    fold_df.to_csv(fold_path, index=False)

    model_dir = temp_dir / "pointnet_model"
    model_dir.mkdir()

    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).parent.parent.parent / "steps" / "09_pointnet"))
    from model import PointNetPlusPlus
    import torch

    model = PointNetPlusPlus(
        num_classes=3,
        in_channels=3,
        hidden_channels=[8, 16],
        dropout=0.0,
    )
    torch.save(model.state_dict(), model_dir / "fold_0_best.pt")

    metrics = {
        "mean_macro_f1": 0.3,
        "fold_results": [{"fold_id": 0, "best_val_f1": 0.3}],
        "config": {"n_folds": 3, "hidden_channels": [8, 16], "use_rgb": False,
                    "n_points": 50, "seed": 42},
    }
    with open(model_dir / "metrics.json", "w") as f:
        json.dump(metrics, f)

    return {
        "cloud_dir": str(cloud_dir),
        "fold_path": str(fold_path),
        "model_dir": str(model_dir),
        "output_dir": str(temp_dir / "predictions"),
    }


class TestPredictPointNet:
    def test_creates_csv_and_parquet(self, pointnet_infra):
        pn = _import_func("predict_pointnet")
        pn(**pointnet_infra)
        out = Path(pointnet_infra["output_dir"])
        assert (out / "predictions.csv").exists()
        assert (out / "predictions.parquet").exists()

    def test_predicts_all_trees(self, pointnet_infra):
        pn = _import_func("predict_pointnet")
        pn(**pointnet_infra)
        out = Path(pointnet_infra["output_dir"])
        df = pd.read_csv(out / "predictions.csv")
        assert len(df) == 4

    def test_output_columns(self, pointnet_infra):
        pn = _import_func("predict_pointnet")
        pn(**pointnet_infra)
        out = Path(pointnet_infra["output_dir"])
        df = pd.read_csv(out / "predictions.csv")
        assert list(df.columns[:2]) == ["treeID", "predicted_species"]
        prob_cols = [c for c in df.columns if c.startswith("prob_")]
        assert len(prob_cols) > 1

    def test_returns_report_dict(self, pointnet_infra):
        pn = _import_func("predict_pointnet")
        result = pn(**pointnet_infra)
        assert isinstance(result, dict)
        assert "n_trees" in result
        assert result["n_trees"] == 4
        assert "model_type" in result
