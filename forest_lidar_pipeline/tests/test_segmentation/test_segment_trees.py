"""Tests for steps/05_segmentation/segment_trees.py"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_mod = importlib.import_module("steps.05_segmentation.segment_trees")
_build_chm = _mod._build_chm
_detect_tree_tops = _mod._detect_tree_tops
_suppress_nearby_apices = _mod._suppress_nearby_apices
_filter_small_crowns = _mod._filter_small_crowns
_watershed_crowns = _mod._watershed_crowns
_assign_points_watershed = _mod._assign_points_watershed
load_params = _mod.load_params
segment_tile = _mod.segment_tile


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _write_minimal_laz(path: Path, n: int = 200, seed: int = 42) -> None:
    """Write a minimal normalized LAZ with HeightAboveGround extra dim."""
    rng = np.random.default_rng(seed)
    header = laspy.LasHeader(point_format=6, version="1.4")
    las = laspy.LasData(header)
    las.x = rng.uniform(0, 50, n)
    las.y = rng.uniform(0, 50, n)
    las.z = rng.uniform(0, 20, n)
    las.add_extra_dim(laspy.ExtraBytesParams(name="HeightAboveGround", type=np.float64))
    las["HeightAboveGround"] = rng.uniform(0, 20, n)
    path.parent.mkdir(parents=True, exist_ok=True)
    las.write(path)


# ---------------------------------------------------------------------------
# _build_chm
# ---------------------------------------------------------------------------

class TestBuildChm:
    def test_single_point_populates_cell(self):
        x = np.array([1.0])
        y = np.array([1.0])
        hag = np.array([5.0])
        chm, x_min, y_min = _build_chm(x, y, hag, resolution=0.5)
        assert chm[0, 0] == pytest.approx(5.0)

    def test_max_z_per_cell(self):
        x = np.array([0.1, 0.2])  # same cell at 0.5m resolution
        y = np.array([0.1, 0.2])
        hag = np.array([3.0, 7.0])
        chm, _, _ = _build_chm(x, y, hag, resolution=0.5)
        assert chm[0, 0] == pytest.approx(7.0)

    def test_nan_for_empty_cells(self):
        # Two points far apart: each fills its own cell, no other cells
        x = np.array([0.0, 5.0])
        y = np.array([0.0, 5.0])
        hag = np.array([4.0, 6.0])
        chm, _, _ = _build_chm(x, y, hag, resolution=1.0)
        # Cells not at (0,0) or (5,5) must be NaN
        assert np.isnan(chm[0, 1])

    def test_returns_origin(self):
        x = np.array([10.0, 11.0])
        y = np.array([20.0, 21.0])
        hag = np.array([5.0, 6.0])
        _, x_min, y_min = _build_chm(x, y, hag, resolution=0.5)
        assert x_min == pytest.approx(10.0)
        assert y_min == pytest.approx(20.0)


# ---------------------------------------------------------------------------
# _detect_tree_tops
# ---------------------------------------------------------------------------

class TestDetectTreeTops:
    def test_detects_single_peak(self):
        chm = np.zeros((10, 10))
        chm[5, 5] = 10.0
        tops = _detect_tree_tops(chm, x_min=0.0, y_min=0.0,
                                 resolution=0.5, hmin=3.0,
                                 window_size_a=2.0, window_size_b=0.35)
        assert len(tops) == 1
        assert tops[0]["z"] == pytest.approx(10.0)

    def test_filters_below_hmin(self):
        chm = np.zeros((10, 10))
        chm[5, 5] = 2.0  # below hmin=3
        tops = _detect_tree_tops(chm, x_min=0.0, y_min=0.0,
                                 resolution=0.5, hmin=3.0,
                                 window_size_a=2.0, window_size_b=0.35)
        assert len(tops) == 0

    def test_detects_two_separated_peaks(self):
        chm = np.zeros((30, 30))
        chm[3, 3] = 8.0
        chm[25, 25] = 12.0
        tops = _detect_tree_tops(chm, x_min=0.0, y_min=0.0,
                                 resolution=0.5, hmin=3.0,
                                 window_size_a=2.0, window_size_b=0.35)
        assert len(tops) == 2

    def test_treeids_are_unique(self):
        chm = np.zeros((30, 30))
        chm[3, 3] = 8.0
        chm[25, 25] = 12.0
        tops = _detect_tree_tops(chm, x_min=0.0, y_min=0.0,
                                 resolution=0.5, hmin=3.0,
                                 window_size_a=2.0, window_size_b=0.35)
        ids = [t["treeID"] for t in tops]
        assert len(ids) == len(set(ids))

    def test_returns_xy_coordinates(self):
        chm = np.zeros((10, 10))
        chm[4, 6] = 9.0
        tops = _detect_tree_tops(chm, x_min=100.0, y_min=200.0,
                                 resolution=0.5, hmin=3.0,
                                 window_size_a=2.0, window_size_b=0.35)
        assert len(tops) == 1
        assert tops[0]["x"] == pytest.approx(100.0 + 6 * 0.5)
        assert tops[0]["y"] == pytest.approx(200.0 + 4 * 0.5)

    def test_id_offset_shifts_treeids(self):
        chm = np.array([[0.0, 0.0, 10.0, 0.0, 0.0],
                        [0.0, 0.0,  0.0, 0.0, 0.0],
                        [0.0, 0.0,  0.0, 0.0, 0.0]])
        tops = _detect_tree_tops(chm, x_min=0.0, y_min=0.0,
                                 resolution=1.0, hmin=3.0,
                                 window_size_a=1.0, window_size_b=0.0,
                                 id_offset=10)
        assert len(tops) == 1
        assert tops[0]["treeID"] == 11

    def test_id_offset_zero_keeps_backward_compat(self):
        chm = np.array([[0.0, 5.0, 0.0]])
        tops = _detect_tree_tops(chm, x_min=0.0, y_min=0.0,
                                 resolution=1.0, hmin=3.0,
                                 window_size_a=1.0, window_size_b=0.0,
                                 id_offset=0)
        assert tops[0]["treeID"] == 1

    def test_vwf_suppresses_secondary_peak_of_tall_crown_in_low_veg_tile(self):
        # Tile dominado por vegetación baja (3.5m) → mean ≈ 3.56m
        # → LMF-media: window=9px (radio=4px). Pico secundario a 6px > 4px → overseg.
        # → VWF: píxel 15m → window=19px (radio=9px). 6px < 9px → suprimido. ✓
        chm = np.zeros((60, 60))
        chm[30, 10] = 15.0   # ápice real
        chm[30, 16] = 13.0   # pico secundario a 6 píxeles (3m)
        chm[40:58, 40:58] = 3.5  # vegetación baja que baja la media global del tile

        tops = _detect_tree_tops(
            chm, x_min=0.0, y_min=0.0, resolution=0.5,
            hmin=3.0, window_size_a=2.5, window_size_b=0.45,
        )
        tall_tops = [t for t in tops if t["z"] >= 10.0]
        assert len(tall_tops) == 1, (
            f"Esperado 1 ápice de árbol alto, detectados {len(tall_tops)}: {tall_tops}"
        )
        assert tall_tops[0]["z"] == pytest.approx(15.0)


# ---------------------------------------------------------------------------
# _suppress_nearby_apices
# ---------------------------------------------------------------------------

class TestSuppressNearbyApices:
    def _tops(self, coords_z):
        """Build minimal tree_tops list from [(x, y, z), ...]"""
        return [{"treeID": i+1, "x": x, "y": y, "z": z}
                for i, (x, y, z) in enumerate(coords_z)]

    def test_zero_dist_returns_all(self):
        tops = self._tops([(0, 0, 10), (1, 0, 8), (2, 0, 6)])
        result = _suppress_nearby_apices(tops, min_dist=0.0)
        assert len(result) == 3

    def test_suppresses_close_shorter_apex(self):
        # Two apices 1 m apart; min_dist=2 → only taller kept
        tops = self._tops([(0, 0, 15), (1, 0, 8)])
        result = _suppress_nearby_apices(tops, min_dist=2.0)
        assert len(result) == 1
        assert result[0]["z"] == 15

    def test_keeps_far_apices(self):
        # Two apices 10 m apart; min_dist=5 → both kept
        tops = self._tops([(0, 0, 15), (10, 0, 12)])
        result = _suppress_nearby_apices(tops, min_dist=5.0)
        assert len(result) == 2

    def test_three_in_cluster_keeps_tallest(self):
        tops = self._tops([(0, 0, 10), (0.5, 0, 9), (1, 0, 8)])
        result = _suppress_nearby_apices(tops, min_dist=2.0)
        assert len(result) == 1
        assert result[0]["z"] == 10

    def test_empty_returns_empty(self):
        result = _suppress_nearby_apices([], min_dist=3.0)
        assert result == []

    def test_single_apex_unchanged(self):
        tops = self._tops([(5, 5, 12)])
        result = _suppress_nearby_apices(tops, min_dist=3.0)
        assert len(result) == 1

    def test_treeids_renumbered_consecutively(self):
        tops = self._tops([(0, 0, 15), (0.5, 0, 8), (10, 0, 12)])
        result = _suppress_nearby_apices(tops, min_dist=2.0)
        ids = [t["treeID"] for t in result]
        assert ids == list(range(ids[0], ids[0] + len(ids)))


# ---------------------------------------------------------------------------
# _filter_small_crowns
# ---------------------------------------------------------------------------

class TestFilterSmallCrowns:
    def _labels(self, shape=(10, 10)):
        """3x3 label grid: label 1 = 4 pixels, label 2 = 1 pixel, label 3 = 9 pixels."""
        arr = np.zeros(shape, dtype=np.int64)
        arr[0:2, 0:2] = 1   # 4 pixels
        arr[5, 5] = 2        # 1 pixel
        arr[7:10, 7:10] = 3  # 9 pixels
        return arr

    def test_zero_threshold_returns_unchanged(self):
        arr = self._labels()
        result = _filter_small_crowns(arr, 0)
        np.testing.assert_array_equal(result, arr)

    def test_removes_label_below_threshold(self):
        arr = self._labels()
        result = _filter_small_crowns(arr, 3)  # label 2 (1px) removed
        assert 2 not in result
        assert 1 in result  # 4px survives
        assert 3 in result  # 9px survives

    def test_removes_multiple_small_labels(self):
        arr = self._labels()
        result = _filter_small_crowns(arr, 5)  # labels 1 (4px) and 2 (1px) removed
        assert 1 not in result
        assert 2 not in result
        assert 3 in result

    def test_zeros_replace_removed_pixels(self):
        arr = self._labels()
        result = _filter_small_crowns(arr, 2)
        # label 2 was 1px at (5,5) → should be 0 now
        assert result[5, 5] == 0

    def test_all_zeros_input(self):
        arr = np.zeros((5, 5), dtype=np.int64)
        result = _filter_small_crowns(arr, 10)
        np.testing.assert_array_equal(result, arr)

    def test_does_not_modify_input(self):
        arr = self._labels()
        original = arr.copy()
        _filter_small_crowns(arr, 3)
        np.testing.assert_array_equal(arr, original)


# ---------------------------------------------------------------------------
# _watershed_crowns + _assign_points_watershed
# ---------------------------------------------------------------------------

class TestWatershedCrowns:
    def test_two_apices_produce_two_labels(self):
        chm = np.zeros((20, 40))
        chm[10, 5] = 15.0
        chm[10, 35] = 15.0
        for col in range(40):
            chm[10, col] = max(chm[10, col],
                               max(0, 15.0 - abs(col - 5) * 0.8),
                               max(0, 15.0 - abs(col - 35) * 0.8))
        tops = [
            {"treeID": 1, "x": 5 * 0.5, "y": 10 * 0.5, "z": 15.0},
            {"treeID": 2, "x": 35 * 0.5, "y": 10 * 0.5, "z": 15.0},
        ]
        labels = _watershed_crowns(chm, 0.0, 0.0, 0.5, tops, hmin=3.0)
        assert set(labels.flatten()) - {0} == {1, 2}

    def test_no_tree_tops_returns_all_zeros(self):
        chm = np.full((10, 10), 5.0)
        labels = _watershed_crowns(chm, 0.0, 0.0, 0.5, [], hmin=3.0)
        assert np.all(labels == 0)

    def test_below_hmin_pixels_are_unassigned(self):
        chm = np.zeros((10, 10))
        chm[5, 5] = 12.0
        tops = [{"treeID": 1, "x": 5 * 0.5, "y": 5 * 0.5, "z": 12.0}]
        labels = _watershed_crowns(chm, 0.0, 0.0, 0.5, tops, hmin=3.0)
        assert labels[0, 0] == 0
        assert labels[5, 5] == 1

    def test_single_apex_labels_all_veg_pixels(self):
        chm = np.full((10, 10), 8.0)
        tops = [{"treeID": 1, "x": 5 * 0.5, "y": 5 * 0.5, "z": 8.0}]
        labels = _watershed_crowns(chm, 0.0, 0.0, 0.5, tops, hmin=3.0)
        assert np.all(labels == 1)


class TestAssignPointsWatershed:
    def test_point_in_labelled_pixel_gets_correct_id(self):
        labels = np.zeros((10, 10), dtype=np.int64)
        labels[5, 5] = 42
        ids = _assign_points_watershed(np.array([5 * 0.5]), np.array([5 * 0.5]),
                                       labels, 0.0, 0.0, 0.5)
        assert ids[0] == 42

    def test_point_in_unlabelled_pixel_returns_minus_one(self):
        labels = np.zeros((10, 10), dtype=np.int64)
        ids = _assign_points_watershed(np.array([3.0]), np.array([3.0]),
                                       labels, 0.0, 0.0, 0.5)
        assert ids[0] == -1

    def test_empty_points_returns_empty(self):
        labels = np.zeros((10, 10), dtype=np.int64)
        ids = _assign_points_watershed(np.array([]), np.array([]),
                                       labels, 0.0, 0.0, 0.5)
        assert len(ids) == 0

    def test_no_trees_all_unassigned(self):
        labels = np.zeros((10, 10), dtype=np.int64)
        ids = _assign_points_watershed(np.array([1.0, 2.0]), np.array([1.0, 2.0]),
                                       labels, 0.0, 0.0, 0.5)
        assert list(ids) == [-1, -1]


# ---------------------------------------------------------------------------
# load_params
# ---------------------------------------------------------------------------

class TestLoadParams:
    def test_returns_defaults_when_no_file(self, tmp_path):
        params = load_params(tmp_path / "nonexistent.yaml")
        assert params["chm_resolution"] == pytest.approx(0.5)
        assert params["hmin"] == pytest.approx(3.0)
        assert params["max_crown_radius"] == pytest.approx(5.0)
        assert params["min_veg_height"] == pytest.approx(2.0)

    def test_reads_from_segmentation_section(self, tmp_path):
        p = tmp_path / "params.yaml"
        p.write_text("segmentation:\n  hmin: 4.0\n  max_crown_radius: 7.0\n")
        params = load_params(p)
        assert params["hmin"] == pytest.approx(4.0)
        assert params["max_crown_radius"] == pytest.approx(7.0)
        assert params["chm_resolution"] == pytest.approx(0.5)  # default

    def test_falls_back_to_defaults_for_missing_keys(self, tmp_path):
        p = tmp_path / "params.yaml"
        p.write_text("segmentation:\n  hmin: 5.0\n")
        params = load_params(p)
        assert params["window_size_a"] == pytest.approx(2.0)
        assert params["window_size_b"] == pytest.approx(0.35)


# ---------------------------------------------------------------------------
# segment_tile
# ---------------------------------------------------------------------------

class TestSegmentTile:
    def test_creates_output_file_and_status_ok(self, tmp_path):
        input_file = tmp_path / "tile.laz"
        _write_minimal_laz(input_file)
        output_file = tmp_path / "tile_seg.laz"
        params = load_params(tmp_path / "none.yaml")
        result = segment_tile(input_file, output_file, params)
        assert output_file.exists()
        assert result["status"] == "OK"

    def test_output_has_treeid_and_hag_dimensions(self, tmp_path):
        input_file = tmp_path / "tile.laz"
        _write_minimal_laz(input_file)
        output_file = tmp_path / "tile_seg.laz"
        params = load_params(tmp_path / "none.yaml")
        segment_tile(input_file, output_file, params)
        with laspy.open(output_file) as f:
            las = f.read()
        extra_names = [d.name for d in las.point_format.extra_dimensions]
        assert "treeID" in extra_names
        assert "HeightAboveGround" in extra_names

    def test_point_count_preserved(self, tmp_path):
        input_file = tmp_path / "tile.laz"
        _write_minimal_laz(input_file, n=300)
        output_file = tmp_path / "tile_seg.laz"
        params = load_params(tmp_path / "none.yaml")
        segment_tile(input_file, output_file, params)
        with laspy.open(input_file) as f:
            n_in = f.read().header.point_count
        with laspy.open(output_file) as f:
            n_out = f.read().header.point_count
        assert n_in == n_out

    def test_result_contains_n_trees(self, tmp_path):
        input_file = tmp_path / "tile.laz"
        _write_minimal_laz(input_file)
        output_file = tmp_path / "tile_seg.laz"
        params = load_params(tmp_path / "none.yaml")
        result = segment_tile(input_file, output_file, params)
        assert "n_trees" in result
        assert isinstance(result["n_trees"], int)

    def test_uses_z_as_fallback_when_no_hag_dim(self, tmp_path):
        """Tiles without HeightAboveGround must use Z (already-normalized tiles)."""
        header = laspy.LasHeader(point_format=6, version="1.4")
        las = laspy.LasData(header)
        las.x = np.array([0.0, 1.0, 2.0])
        las.y = np.array([0.0, 1.0, 2.0])
        las.z = np.array([5.0, 6.0, 7.0])  # Z = HAG for already-normalized tiles
        input_file = tmp_path / "no_hag.laz"
        las.write(input_file)
        params = load_params(tmp_path / "none.yaml")
        result = segment_tile(input_file, tmp_path / "out.laz", params)
        assert result["status"] == "OK"

    def test_id_offset_shifts_treeids_in_output(self, tmp_path):
        input_path = tmp_path / "tile.laz"
        output_path = tmp_path / "out.laz"
        _write_minimal_laz(input_path)
        params = {"chm_resolution": 0.5, "hmin": 1.0, "window_size_a": 1.0,
                  "window_size_b": 0.0, "max_crown_radius": 50.0,
                  "min_veg_height": 0.5, "watershed_compactness": 0.0}
        segment_tile(input_path, output_path, params, id_offset=100)
        las = laspy.read(output_path)
        assigned = las["treeID"][las["treeID"] != -1]
        assert len(assigned) == 0 or int(assigned.min()) > 100

    def test_result_contains_id_range(self, tmp_path):
        input_path = tmp_path / "tile.laz"
        output_path = tmp_path / "out.laz"
        _write_minimal_laz(input_path)
        params = {"chm_resolution": 0.5, "hmin": 1.0, "window_size_a": 1.0,
                  "window_size_b": 0.0, "max_crown_radius": 50.0,
                  "min_veg_height": 0.5, "watershed_compactness": 0.0}
        result = segment_tile(input_path, output_path, params, id_offset=0)
        assert "id_range" in result
        first, last = result["id_range"]
        assert (last - first + 1 == result["n_trees"]) or result["n_trees"] == 0


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

class TestMain:
    def test_writes_report(self, tmp_path, monkeypatch):
        import importlib
        seg_mod = importlib.import_module("steps.05_segmentation.segment_trees")

        input_dir = tmp_path / "normalized_tiles"
        input_dir.mkdir()
        _write_minimal_laz(input_dir / "tile_000.laz")

        output_dir = tmp_path / "segmented_tiles"
        report_path = tmp_path / "segmentation_report.json"

        monkeypatch.setattr(seg_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(seg_mod, "OUTPUT_DIR", output_dir)
        monkeypatch.setattr(seg_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(seg_mod, "PARAMS_PATH", tmp_path / "none.yaml")

        seg_mod.main()

        assert report_path.exists()
        report = json.loads(report_path.read_text())
        assert report["status"]["tiles"]["total"] == 1
        assert "summary" in report
        assert "total_trees" in report["summary"]

    def test_global_ids_unique_across_two_tiles(self, tmp_path, monkeypatch):
        import importlib
        seg_mod = importlib.import_module("steps.05_segmentation.segment_trees")

        input_dir = tmp_path / "normalized_tiles"
        input_dir.mkdir()
        _write_minimal_laz(input_dir / "tile_a.laz", seed=1)
        _write_minimal_laz(input_dir / "tile_b.laz", seed=2)

        output_dir = tmp_path / "segmented_tiles"
        report_path = tmp_path / "segmentation_report.json"

        monkeypatch.setattr(seg_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(seg_mod, "OUTPUT_DIR", output_dir)
        monkeypatch.setattr(seg_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(seg_mod, "PARAMS_PATH", tmp_path / "none.yaml")

        seg_mod.main()

        # Collect unique treeIDs per tile (each tile has N points per tree — IDs repeat within a tile)
        tile_id_sets = []
        for f in sorted(output_dir.glob("*.laz")):
            las = laspy.read(f)
            ids = set(int(i) for i in las["treeID"] if i != -1)
            tile_id_sets.append(ids)

        # The two tiles must share NO treeIDs (globally unique namespacing)
        assert len(tile_id_sets) == 2
        assert tile_id_sets[0].isdisjoint(tile_id_sets[1]), \
            f"treeIDs overlap between tiles: {tile_id_sets[0] & tile_id_sets[1]}"

        report = json.loads(report_path.read_text())
        assert "total_id_range" in report["summary"]
