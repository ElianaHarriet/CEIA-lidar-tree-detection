"""Tests for steps/05_segmentation/clean_border_tiles.py"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
_mod = importlib.import_module("steps.05_segmentation.clean_border_tiles")
_load_dropped_ids = _mod._load_dropped_ids
_clean_tile = _mod._clean_tile
main = _mod.main


def _write_laz(path: Path, tree_ids: list[int]) -> None:
    header = laspy.LasHeader(point_format=6, version="1.4")
    las = laspy.LasData(header)
    n = len(tree_ids)
    las.x = np.zeros(n, dtype=np.float64)
    las.y = np.zeros(n, dtype=np.float64)
    las.z = np.ones(n, dtype=np.float64) * 5.0
    las.add_extra_dim(laspy.ExtraBytesParams(name="HeightAboveGround", type=np.float64))
    las.add_extra_dim(laspy.ExtraBytesParams(name="treeID", type=np.int64))
    las["HeightAboveGround"] = np.ones(n, dtype=np.float64) * 5.0
    las["treeID"] = np.array(tree_ids, dtype=np.int64)
    path.parent.mkdir(parents=True, exist_ok=True)
    las.write(path)


def _write_report(path: Path, dropped_ids: list[int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    report = {"border_dedup": {"dropped_ids": dropped_ids}}
    path.write_text(json.dumps(report), encoding="utf-8")


class TestLoadDroppedIds:
    def test_reads_ids_from_report(self, tmp_path):
        report = tmp_path / "report.json"
        _write_report(report, [10, 20, 30])
        assert _load_dropped_ids(report) == {10, 20, 30}

    def test_returns_empty_set_if_missing_key(self, tmp_path):
        report = tmp_path / "report.json"
        report.write_text("{}", encoding="utf-8")
        assert _load_dropped_ids(report) == set()

    def test_raises_if_file_missing(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            _load_dropped_ids(tmp_path / "nonexistent.json")


class TestCleanTile:
    def test_patches_dropped_id_to_minus_one(self, tmp_path):
        src = tmp_path / "src.laz"
        dst = tmp_path / "dst.laz"
        _write_laz(src, [1, 1, 2, 2, 3])
        n = _clean_tile(src, dst, np.array([2], dtype=np.int64))

        assert n == 2
        with laspy.open(dst) as r:
            ids = np.asarray(r.read()["treeID"], dtype=np.int64)
        assert list(ids) == [1, 1, -1, -1, 3]

    def test_no_patches_when_no_overlap(self, tmp_path):
        src = tmp_path / "src.laz"
        dst = tmp_path / "dst.laz"
        _write_laz(src, [1, 2, 3])
        n = _clean_tile(src, dst, np.array([99], dtype=np.int64))

        assert n == 0
        with laspy.open(dst) as r:
            ids = np.asarray(r.read()["treeID"], dtype=np.int64)
        assert list(ids) == [1, 2, 3]

    def test_writes_file_even_when_no_patches(self, tmp_path):
        src = tmp_path / "src.laz"
        dst = tmp_path / "out" / "dst.laz"
        _write_laz(src, [5])
        _clean_tile(src, dst, np.array([], dtype=np.int64))
        assert dst.exists()

    def test_patches_multiple_dropped_ids(self, tmp_path):
        src = tmp_path / "src.laz"
        dst = tmp_path / "dst.laz"
        _write_laz(src, [1, 2, 3, 4, 5])
        n = _clean_tile(src, dst, np.array([2, 4], dtype=np.int64))

        assert n == 2
        with laspy.open(dst) as r:
            ids = np.asarray(r.read()["treeID"], dtype=np.int64)
        assert list(ids) == [1, -1, 3, -1, 5]


class TestMain:
    def test_creates_output_dir(self, tmp_path):
        tile_dir = tmp_path / "tiles"
        out_dir = tmp_path / "clean"
        report = tmp_path / "report.json"
        _write_laz(tile_dir / "t.laz", [1, 2])
        _write_report(report, [])
        main(tile_dir, out_dir, report)
        assert out_dir.exists()

    def test_produces_one_file_per_input_tile(self, tmp_path):
        tile_dir = tmp_path / "tiles"
        out_dir = tmp_path / "clean"
        report = tmp_path / "report.json"
        _write_laz(tile_dir / "a.laz", [1])
        _write_laz(tile_dir / "b.laz", [2])
        _write_report(report, [])
        main(tile_dir, out_dir, report)
        assert len(list(out_dir.glob("*.laz"))) == 2

    def test_dropped_ids_patched_in_output(self, tmp_path):
        tile_dir = tmp_path / "tiles"
        out_dir = tmp_path / "clean"
        report = tmp_path / "report.json"
        _write_laz(tile_dir / "t.laz", [1, 1, 2, 2])
        _write_report(report, [2])
        main(tile_dir, out_dir, report)

        with laspy.open(out_dir / "t.laz") as r:
            ids = np.asarray(r.read()["treeID"], dtype=np.int64)
        assert list(ids) == [1, 1, -1, -1]

    def test_raises_if_no_tiles(self, tmp_path):
        report = tmp_path / "report.json"
        _write_report(report, [])
        with pytest.raises(FileNotFoundError):
            main(tmp_path / "empty_dir", tmp_path / "out", report)

    def test_returns_summary_dict(self, tmp_path):
        tile_dir = tmp_path / "tiles"
        out_dir = tmp_path / "clean"
        report = tmp_path / "report.json"
        _write_laz(tile_dir / "t.laz", [1, 2])
        _write_report(report, [2])
        result = main(tile_dir, out_dir, report)
        assert result["status"] == "OK"
        assert result["tiles_processed"] == 1
        assert result["total_points_patched"] == 1
        assert result["dropped_ids_count"] == 1
