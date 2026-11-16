from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import Point

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_has_cli_data = (
    Path("data/06_reporting/spatial_join.csv").exists()
    and Path("data/06_reporting/trees.gpkg").exists()
    and Path("data/01_raw/IA_LIDAR_Data_001.las").exists()
)
_has_outputs = Path("data/06_reporting/fold_assignments.csv").exists()
_has_features = Path("data/04_features/tree_features_with_rgb.parquet").exists()

_spec = importlib.util.spec_from_file_location(
    "spatial_split",
    Path(__file__).parent.parent.parent / "steps" / "08_model" / "spatial_split.py",
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)
build_fold_assignments = mod.build_fold_assignments
get_primary_tile = mod.get_primary_tile
assign_fold = mod.assign_fold
build_labeled_features = mod.build_labeled_features
main = mod.main


class TestGetTileIndex:
    def test_point_inside_first_tile(self):
        i, j = get_primary_tile(
            4444232.98, 7514369.82, 4444222.98, 7514359.82, tile_size=100
        )
        assert i == 0
        assert j == 0

    def test_point_at_tile_boundary(self):
        i, j = get_primary_tile(
            4444322.98, 7514359.82, 4444222.98, 7514359.82, tile_size=100
        )
        assert i == 1
        assert j == 0

    def test_point_from_labeled_data(self):
        i, j = get_primary_tile(
            4444613.89, 7514942.32, 4444222.98, 7514359.82, tile_size=100
        )
        assert i == 3
        assert j == 5


class TestBuildFoldAssignments:
    def test_returns_dataframe_with_expected_columns(self, temp_dir):
        import laspy

        join_path = Path(temp_dir) / "join.csv"
        gpkg_path = Path(temp_dir) / "trees.gpkg"
        las_path = Path(temp_dir) / "origin.las"

        pd.DataFrame([
            {"treeID": 101, "treeID_apice": 101, "Especie": "SCLO"},
            {"treeID": 102, "treeID_apice": 102, "Especie": "CAPA"},
            {"treeID": 103, "treeID_apice": 103, "Especie": "ASQU"},
        ]).to_csv(join_path, index=False)

        apices = gpd.GeoDataFrame(
            {"treeID": [101, 102, 103]},
            geometry=[Point(4444300, 7514400), Point(4444400, 7514500), Point(4444500, 7514600)],
            crs="EPSG:5346",
        )
        apices.to_file(str(gpkg_path), layer="apices", driver="GPKG")

        header = laspy.LasHeader(point_format=0, version="1.2")
        header.offsets = [4444222.98, 7514359.82, 300.0]
        header.scales = [0.001, 0.001, 0.001]
        with laspy.open(str(las_path), mode="w", header=header) as writer:
            writer.write_points(laspy.ScaleAwarePointRecord.zeros(1, header=header))

        result = build_fold_assignments(
            str(join_path), str(gpkg_path), str(las_path),
            n_folds=3, method="y_contiguous",
        )
        assert isinstance(result, pd.DataFrame)
        assert list(result.columns) == ["treeID", "fold_id", "tile_i", "tile_j", "Especie", "Familia", "Grupo"]
        assert len(result) == 3
        assert result["fold_id"].nunique() == 3
        assert result["fold_id"].min() >= 0
        assert set(result["Grupo"].unique()).issubset({"Dominante", "Codominante"})


class TestAssignFold:
    def test_three_contiguous_bands(self):
        trees = [
            {"treeID": 1, "y": 10},
            {"treeID": 2, "y": 20},
            {"treeID": 3, "y": 30},
            {"treeID": 4, "y": 40},
            {"treeID": 5, "y": 50},
            {"treeID": 6, "y": 60},
        ]
        result = assign_fold(trees, n_folds=3, method="y_contiguous")
        assert result[0]["fold_id"] == 0
        assert result[1]["fold_id"] == 0
        assert result[2]["fold_id"] == 1
        assert result[3]["fold_id"] == 1
        assert result[4]["fold_id"] == 2
        assert result[5]["fold_id"] == 2

    def test_contiguity_preserved_when_y_is_ordered(self):
        trees = [{"treeID": i, "y": y} for i, y in enumerate([10, 20, 30, 40, 50])]
        result = assign_fold(trees, n_folds=3, method="y_contiguous")
        folds = [t["fold_id"] for t in sorted(result, key=lambda t: t["y"])]
        assert folds == sorted(folds)

    def test_unknown_method_raises(self):
        with pytest.raises(ValueError, match="Unknown method"):
            assign_fold([], method="invalid")


class TestSpatialSplitCLI:
    @pytest.mark.skipif(not _has_cli_data, reason="requires pipeline artifacts")
    def test_integration_via_main(self, tmp_path):
        args = [
            "--join-path", "data/06_reporting/spatial_join.csv",
            "--apices-path", "data/06_reporting/trees.gpkg",
            "--raw-path", "data/01_raw/IA_LIDAR_Data_001.las",
            "--output-path", str(tmp_path / "fold_assignments.csv"),
            "--n-folds", "3",
            "--method", "y_contiguous",
            "--seed", "42",
        ]
        main(args)

        df = pd.read_csv(tmp_path / "fold_assignments.csv")
        assert list(df.columns)[:5] == ["treeID", "fold_id", "tile_i", "tile_j", "Especie"]
        assert "Familia" in df.columns
        assert "Grupo" in df.columns
        assert len(df) >= 30
        assert df["fold_id"].nunique() == 3
        # Con la tolerancia de vinculo actual (7,0 m) quedan 38 arboles
        # etiquetados; el numero se toma del cruce, no de un valor fijo, para
        # que el test avise si cambia el umbral en vez de fallar por otra cosa.
        vinculo = pd.read_csv("data/06_reporting/spatial_join.csv")
        esperados = int((vinculo["treeID"] >= 0).sum())
        assert len(df[df["Especie"].notna()]) == esperados
        assert df[df["Especie"].notna()]["treeID"].nunique() == esperados

    @pytest.mark.skipif(not _has_cli_data or not _has_features, reason="requires pipeline artifacts")
    def test_integration_via_main_with_feature_path(self, tmp_path):
        args = [
            "--join-path", "data/06_reporting/spatial_join.csv",
            "--apices-path", "data/06_reporting/trees.gpkg",
            "--raw-path", "data/01_raw/IA_LIDAR_Data_001.las",
            "--output-path", str(tmp_path / "fold_assignments.csv"),
            "--feature-path", "data/04_features/tree_features_with_rgb.parquet",
            "--features-output", str(tmp_path / "labeled_features.parquet"),
            "--n-folds", "3",
            "--method", "y_contiguous",
            "--seed", "42",
        ]
        main(args)

        feat = pd.read_parquet(tmp_path / "labeled_features.parquet")
        assert "fold_id" in feat.columns
        assert "treeID" in feat.columns
        assert len(feat) >= 30
        assert feat["fold_id"].nunique() == 3

    def test_folds_ascending_by_y(self):
        trees = [
            {"treeID": i, "y": y}
            for i, y in enumerate([100, 200, 50, 150, 250, 300])
        ]
        result = assign_fold(trees, n_folds=3, method="y_contiguous")
        for t in result:
            assert 0 <= t["fold_id"] < 3
        folds_sorted = [t["fold_id"] for t in sorted(result, key=lambda t: t["y"])]
        assert folds_sorted == sorted(folds_sorted)


@pytest.mark.skipif(not _has_outputs, reason="requires pipeline outputs")
class TestFoldAssignmentsOutput:
    OUTPUT = "data/06_reporting/fold_assignments.csv"

    def test_ambiguous_treeid_1932_excluded(self):
        df = pd.read_csv(self.OUTPUT)
        assert 1932 not in set(df["treeID"])

    def test_no_duplicate_treeids(self):
        df = pd.read_csv(self.OUTPUT)
        labeled = df[df["Especie"].notna()]
        assert labeled["treeID"].duplicated().sum() == 0
        assert labeled["treeID"].nunique() == len(labeled)

    def test_all_folds_have_labeled_trees(self):
        df = pd.read_csv(self.OUTPUT)
        labeled = df[df["Especie"].notna()]
        for fold in range(3):
            assert len(labeled[labeled["fold_id"] == fold]) > 0, f"Fold {fold} empty"

    def test_fold_balance(self):
        df = pd.read_csv(self.OUTPUT)
        counts = df["fold_id"].value_counts().sort_index()
        assert (counts.max() - counts.min()) <= 1

    def test_no_negative_fold_ids(self):
        df = pd.read_csv(self.OUTPUT)
        assert (df["fold_id"] >= 0).all()

    def test_all_treeids_positive(self):
        df = pd.read_csv(self.OUTPUT)
        assert (df["treeID"] > 0).all()


@pytest.mark.skipif(not _has_outputs or not _has_features, reason="requires pipeline outputs")
class TestBuildLabeledFeatures:
    def test_merge_produces_parquet_with_fold_id(self, tmp_path):
        out = tmp_path / "labeled_features.parquet"
        build_labeled_features(
            "data/06_reporting/fold_assignments.csv",
            "data/04_features/tree_features_with_rgb.parquet",
            str(out),
        )
        df = pd.read_parquet(out)
        assert "fold_id" in df.columns
        assert "treeID" in df.columns
        assert len(df) >= 30  # at least 30 labeled trees matched
        assert df["fold_id"].nunique() == 3
