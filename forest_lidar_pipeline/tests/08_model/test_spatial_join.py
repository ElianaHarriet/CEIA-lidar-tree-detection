from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "spatial_join",
    Path(__file__).parent.parent.parent / "steps" / "08_model" / "spatial_join.py",
)
spatial_join_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spatial_join_mod)
spatial_join = spatial_join_mod.spatial_join


def _make_apices(points: list[tuple[float, float, int]]) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {"treeID": [p[2] for p in points], "height_m": 10.0, "n_points": 100},
        geometry=[Point(p[0], p[1]) for p in points],
        crs="EPSG:5346",
    )


def _make_labels(points: list[tuple[float, float, int, str]]) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        {
            "Arbol": [p[2] for p in points],
            "Especie": [p[3] for p in points],
            "Perimetro": 1.5,
            "Altura": 5,
            "Calidad": 1,
        },
        geometry=[Point(p[0], p[1]) for p in points],
        crs="EPSG:5346",
    )


class TestSpatialJoin:
    def test_exact_match(self):
        labels = _make_labels([(100, 200, 1, "SCLO")])
        apices = _make_apices([(100, 200, 42)])
        result = spatial_join(labels, apices, max_distance_m=5.0)
        assert len(result) == 1
        assert result.iloc[0]["treeID"] == 42
        assert result.iloc[0]["Especie"] == "SCLO"
        assert result.iloc[0]["distance_m"] <= 0.001

    def test_nearby_match_within_threshold(self):
        labels = _make_labels([(100, 200, 1, "CAPA")])
        apices = _make_apices([(100.001, 200.001, 99)])
        result = spatial_join(labels, apices, max_distance_m=5.0)
        assert len(result) == 1
        assert result.iloc[0]["treeID"] == 99

    def test_too_far_no_match(self):
        labels = _make_labels([(100, 200, 1, "SCLO")])
        apices = _make_apices([(200, 200, 42)])
        result = spatial_join(labels, apices, max_distance_m=5.0)
        assert len(result) == 1
        assert result.iloc[0]["treeID"] == -1
        assert pd.isna(result.iloc[0]["Especie"])

    def test_empty_labels(self):
        labels = _make_labels([])
        apices = _make_apices([(100, 200, 42)])
        result = spatial_join(labels, apices)
        assert len(result) == 0

    def test_nearest_wins_with_multiple_apices(self):
        labels = _make_labels([(100, 200, 1, "ASQU")])
        apices = _make_apices([(100, 200, 42), (100.1, 200.1, 99)])
        result = spatial_join(labels, apices, max_distance_m=5.0)
        assert result.iloc[0]["treeID"] == 42

    def test_output_columns(self):
        labels = _make_labels([(100, 200, 1, "ANCO")])
        apices = _make_apices([(100, 200, 42)])
        result = spatial_join(labels, apices)
        expected_cols = {"Arbol", "Especie", "treeID", "distance_m"}
        assert expected_cols.issubset(set(result.columns))

    def test_null_geometry_skipped(self):
        labels_gdf = gpd.GeoDataFrame(
            {"Arbol": [1], "Especie": ["SCLO"], "Perimetro": 1.5, "Altura": 5, "Calidad": 1},
            geometry=[None],
            crs="EPSG:5346",
        )
        apices = _make_apices([(100, 200, 42)])
        result = spatial_join(labels_gdf, apices)
        assert len(result) == 1
        assert result.iloc[0]["treeID"] == -1
        assert pd.isna(result.iloc[0]["distance_m"])

    def test_same_tree_two_species_dropped_as_ambiguous(self):
        labels = _make_labels([(100, 200, 1, "SCLO"), (100.01, 200, 2, "CAPA")])
        apices = _make_apices([(100.005, 200, 42)])
        result = spatial_join(labels, apices, max_distance_m=5.0)
        assert 42 not in set(result["treeID"])
        assert list(result["treeID"]) == []
        assert list(result["Especie"]) == []

    def test_same_tree_same_species_keeps_closest(self):
        labels = _make_labels([
            (100, 200, 1, "SCLO"),
            (100.2, 200, 2, "SCLO"),
        ])
        apices = _make_apices([(100.1, 200, 42)])
        result = spatial_join(labels, apices, max_distance_m=5.0)
        matched = result[result["treeID"] == 42]
        assert len(matched) == 1
        assert matched.iloc[0]["Arbol"] == 1

    def test_same_tree_same_species_different_threshold(self):
        labels = _make_labels([
            (100, 200, 1, "SCLO"),
            (100.2, 200, 2, "SCLO"),
             (100.4, 200, 3, "SCLO"),
        ])
        apices = _make_apices([(100.1, 200, 42)])
        result = spatial_join(labels, apices, max_distance_m=5.0)
        matched = result[result["treeID"] == 42]
        assert len(matched) == 1
