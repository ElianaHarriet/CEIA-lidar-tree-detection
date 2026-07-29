from __future__ import annotations

import importlib.util
from pathlib import Path

import laspy
import numpy as np
import pandas as pd
import pytest

_MODULE_PATH = Path(__file__).parent.parent.parent / "steps" / "08_model" / "export_predicted_las.py"


def _import_func(name: str):
    if not _MODULE_PATH.exists():
        pytest.fail(f"Module not found: {_MODULE_PATH}")
    spec = importlib.util.spec_from_file_location("export_predicted_las", _MODULE_PATH)
    if spec is None or spec.loader is None:
        pytest.fail(f"Cannot load module from {_MODULE_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, name):
        pytest.fail(f"{name} not implemented in export_predicted_las.py")
    return getattr(mod, name)


@pytest.fixture
def tile_dir_with_predictions(temp_dir):
    tile_dir = temp_dir / "segmented_tiles"
    tile_dir.mkdir()

    rng = np.random.RandomState(42)
    pts_data: list[tuple[str, dict[int, int]]] = [
        ("tile_0.laz", {0: 5, 1: 3}),
        ("tile_1.laz", {2: 4, 3: 2}),
    ]

    for tile_name, trees_in_tile in pts_data:
        total_pts = sum(trees_in_tile.values())
        pts = np.zeros(total_pts, dtype=[
            ("X", "f8"), ("Y", "f8"), ("Z", "f8"),
            ("treeID", "i8"), ("HeightAboveGround", "f8"),
            ("red", "u2"), ("green", "u2"), ("blue", "u2"),
        ])
        idx = 0
        for tid, count in trees_in_tile.items():
            pts["X"][idx:idx + count] = rng.randn(count) * 5 + tid * 10
            pts["Y"][idx:idx + count] = rng.randn(count) * 5 + tid * 10
            pts["Z"][idx:idx + count] = rng.randn(count) * 2 + 15
            pts["treeID"][idx:idx + count] = tid
            pts["HeightAboveGround"][idx:idx + count] = rng.rand(count) * 15
            pts["red"][idx:idx + count] = rng.randint(0, 65535, count)
            pts["green"][idx:idx + count] = rng.randint(0, 65535, count)
            pts["blue"][idx:idx + count] = rng.randint(0, 65535, count)
            idx += count

        header = laspy.LasHeader(point_format=7, version="1.4")
        header.scales = [0.001, 0.001, 0.001]
        header.offsets = [0.0, 0.0, 0.0]
        header.add_extra_dim(laspy.ExtraBytesParams(name="HeightAboveGround", type=np.dtype("f8")))
        header.add_extra_dim(laspy.ExtraBytesParams(name="treeID", type=np.dtype("i8")))
        record = laspy.ScaleAwarePointRecord.zeros(total_pts, header=header)
        for field in pts.dtype.names:
            setattr(record, field, pts[field])
        with laspy.open(tile_dir / tile_name, mode="w", header=header) as writer:
            writer.write_points(record)

    pred_df = pd.DataFrame({
        "treeID": [0, 1, 2, 3],
        "predicted_species": ["SCLO", "CAPA", "SCLO", "ASQU"],
        "prob_SCLO": [0.9, 0.1, 0.8, 0.05],
        "prob_CAPA": [0.05, 0.85, 0.1, 0.1],
        "prob_ASQU": [0.05, 0.05, 0.1, 0.85],
    })
    pred_path = temp_dir / "predictions.csv"
    pred_df.to_csv(pred_path, index=False)

    return {
        "tile_dir": str(tile_dir),
        "predictions_path": str(pred_path),
        "output_dir": str(temp_dir / "predicted_las"),
    }


class TestExportPredictedLAS:
    def test_creates_per_tree_laz_files(self, tile_dir_with_predictions):
        fn = _import_func("export_predicted_las")
        fn(**tile_dir_with_predictions)
        out = Path(tile_dir_with_predictions["output_dir"])
        for tid in range(4):
            assert (out / f"{tid}.laz").exists(), f"Missing {tid}.laz"

    def test_laz_has_species_extra_dim(self, tile_dir_with_predictions):
        fn = _import_func("export_predicted_las")
        fn(**tile_dir_with_predictions)
        out = Path(tile_dir_with_predictions["output_dir"])
        with laspy.open(out / "0.laz") as f:
            dim_names = {d.name for d in f.header.point_format.dimensions}
        assert "species_pred" in dim_names

    def test_species_dim_has_correct_values(self, tile_dir_with_predictions):
        fn = _import_func("export_predicted_las")
        fn(**tile_dir_with_predictions)
        out = Path(tile_dir_with_predictions["output_dir"])
        with laspy.open(out / "0.laz") as f:
            points = f.read()
        preds = np.asarray(points["species_pred"])
        assert preds.dtype == np.uint32
        assert (preds == 2).all()

    def test_returns_report(self, tile_dir_with_predictions):
        fn = _import_func("export_predicted_las")
        result = fn(**tile_dir_with_predictions)
        assert isinstance(result, dict)
        assert "n_trees" in result
        assert result["n_trees"] == 4
