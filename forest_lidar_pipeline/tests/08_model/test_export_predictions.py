from __future__ import annotations

import importlib.util
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

_MODULE_PATH = Path(__file__).parent.parent.parent / "steps" / "08_model" / "export_predictions.py"


def _import_func(name: str):
    if not _MODULE_PATH.exists():
        pytest.fail(f"Module not found: {_MODULE_PATH}")
    spec = importlib.util.spec_from_file_location("export_predictions", _MODULE_PATH)
    if spec is None or spec.loader is None:
        pytest.fail(f"Cannot load module from {_MODULE_PATH}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, name):
        pytest.fail(f"{name} not implemented in export_predictions.py")
    return getattr(mod, name)


@pytest.fixture
def tree_geometries(temp_dir):
    gdf = gpd.GeoDataFrame(
        {
            "treeID": [0, 1, 2, 3, 4],
            "height_m": [15.0, 12.5, 18.2, 9.8, 14.1],
            "n_points": [500, 320, 780, 210, 450],
        },
        geometry=[Point(0, 0), Point(1, 1), Point(2, 2), Point(3, 3), Point(4, 4)],
        crs="EPSG:5346",
    )
    path = Path(temp_dir) / "trees.gpkg"
    gdf.to_file(str(path), layer="apices", driver="GPKG")
    return str(path)


@pytest.fixture
def predictions(temp_dir):
    df = pd.DataFrame(
        {
            "treeID": [0, 1, 2, 3, 4],
            "predicted_species": ["SCLO", "CAPA", "SCLO", "ASQU", "CAPA"],
            "prob_SCLO": [0.9, 0.1, 0.8, 0.2, 0.3],
            "prob_CAPA": [0.05, 0.85, 0.1, 0.3, 0.6],
            "prob_ASQU": [0.05, 0.05, 0.1, 0.5, 0.1],
        }
    )
    path = Path(temp_dir) / "predictions.csv"
    df.to_csv(path, index=False)
    return str(path)


class TestExportPredictions:
    def test_creates_geopackage(self, tree_geometries, predictions, temp_dir):
        fn = _import_func("export_predictions")
        out_path = str(Path(temp_dir) / "species_predictions.gpkg")

        fn(
            predictions_path=predictions,
            geometries_path=tree_geometries,
            output_path=out_path,
        )

        assert Path(out_path).exists()

    def test_geopackage_has_predictions_layer(self, tree_geometries, predictions, temp_dir):
        fn = _import_func("export_predictions")
        out_path = str(Path(temp_dir) / "species_predictions.gpkg")

        fn(
            predictions_path=predictions,
            geometries_path=tree_geometries,
            output_path=out_path,
        )

        gdf = gpd.read_file(out_path)
        assert len(gdf) == 5
        assert "treeID" in gdf.columns
        assert "predicted_species" in gdf.columns
        assert all(gdf.geometry.notna())

    def test_geopackage_has_crs(self, tree_geometries, predictions, temp_dir):
        fn = _import_func("export_predictions")
        out_path = str(Path(temp_dir) / "species_predictions.gpkg")

        fn(
            predictions_path=predictions,
            geometries_path=tree_geometries,
            output_path=out_path,
        )

        gdf = gpd.read_file(out_path)
        assert gdf.crs is not None

    def test_raises_on_mismatched_crs(self, predictions, temp_dir):
        fn = _import_func("export_predictions")
        gdf = gpd.GeoDataFrame(
            {"treeID": [0]},
            geometry=[Point(0, 0)],
            crs="EPSG:4326",
        )
        geo_path = str(Path(temp_dir) / "mismatched.gpkg")
        gdf.to_file(geo_path, layer="apices", driver="GPKG")
        out_path = str(Path(temp_dir) / "out.gpkg")

        with pytest.raises(ValueError, match="projected"):
            fn(
                predictions_path=predictions,
                geometries_path=geo_path,
                output_path=out_path,
            )
