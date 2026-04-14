"""Tests for the tree inspection CLI helper."""

import importlib.util
import json
import sys
from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
from shapely.geometry import Point, Polygon

ROOT = Path(__file__).parent.parent.parent
MODULE_PATH = ROOT / "scripts" / "python" / "inspect_tree.py"

spec = importlib.util.spec_from_file_location("inspect_tree", MODULE_PATH)
inspect_tree_module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(inspect_tree_module)

EPSG = 5346


def _make_copa(tmp_path: Path, arbol_ids: list, polygons=None) -> Path:
    if polygons is None:
        polygons = [
            Polygon([
                (4444500 + i * 50, 7514500),
                (4444510 + i * 50, 7514500),
                (4444510 + i * 50, 7514510),
                (4444500 + i * 50, 7514510),
            ])
            for i in range(len(arbol_ids))
        ]
    gdf = gpd.GeoDataFrame({"Arbol": arbol_ids, "geometry": polygons}, crs=f"EPSG:{EPSG}")
    path = tmp_path / "Copa" / "Copa.shp"
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(path)
    return path


def _make_arboles(tmp_path: Path, arbol_ids: list, coords=None) -> Path:
    if coords is None:
        coords = [(4444505 + i * 50, 7514505) for i in range(len(arbol_ids))]
    points = [Point(x, y) for x, y in coords]
    gdf = gpd.GeoDataFrame(
        {
            "Arbol": arbol_ids,
            "Especie": ["SCLO"] * len(arbol_ids),
            "Altura": [5.0] * len(arbol_ids),
            "geometry": points,
        },
        crs=f"EPSG:{EPSG}",
    )
    path = tmp_path / "Arboles" / "Arboles.shp"
    path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(path)
    return path


def _make_laz(tmp_path: Path, name: str, xs, ys, zs) -> Path:
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = np.array([0.001, 0.001, 0.001])
    header.offsets = np.array([float(np.min(xs)), float(np.min(ys)), 0.0])

    rec = laspy.ScaleAwarePointRecord.zeros(len(xs), header=header)
    rec.x = np.asarray(xs, dtype=np.float64)
    rec.y = np.asarray(ys, dtype=np.float64)
    rec.z = np.asarray(zs, dtype=np.float64)

    path = tmp_path / "tiles" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with laspy.open(str(path), mode="w", header=header) as writer:
        writer.write_points(rec)
    return path.parent


def _make_report(tmp_path: Path, report_data: dict) -> Path:
    path = tmp_path / "consistency_report.json"
    path.write_text(json.dumps(report_data), encoding="utf-8")
    return path


class TestInspectTree:
    def test_inspect_tree_with_crown_and_report_entry(self, tmp_path):
        copa_path = _make_copa(tmp_path, [1])
        arboles_path = _make_arboles(tmp_path, [1])

        rng = np.random.default_rng(42)
        xs = rng.uniform(4444501, 4444509, 80)
        ys = rng.uniform(7514501, 7514509, 80)
        zs = rng.uniform(3.0, 8.0, 80)
        tiles_dir = _make_laz(tmp_path, "tile_001.laz", xs, ys, zs)

        report_path = _make_report(
            tmp_path,
            {
                "status": {"dataset": {"overall": "OK"}},
                "summary": {"id_reconciliation": {"copa_only_ids": [], "arboles_only_ids": []}},
                "per_crown": [{"arbol_id": "1", "status": "OK", "flags": []}],
            },
        )

        result = inspect_tree_module.inspect_tree(
            "1",
            copa_path=copa_path,
            arboles_path=arboles_path,
            tiles_dir=tiles_dir,
            report_path=report_path,
        )

        assert result["found_in"] == {
            "arboles": True,
            "copa": True,
            "consistency_report": True,
        }
        assert result["consistency"]["tree_status"] == "OK"
        assert result["lidar"]["source"] == "crown_polygon"
        assert result["lidar"]["n_points"] == 80
        assert result["lidar"]["tile_count"] == 1
        assert result["nearest_crown"] is None

    def test_inspect_tree_orphan_without_crown_uses_point_buffer(self, tmp_path):
        copa_path = _make_copa(
            tmp_path,
            [1],
            [Polygon([(4444500, 7514500), (4444510, 7514500), (4444510, 7514510), (4444500, 7514510)])],
        )
        arboles_path = _make_arboles(
            tmp_path,
            [1, 48],
            coords=[(4444505, 7514505), (4444520, 7514505)],
        )

        rng = np.random.default_rng(7)
        angles = rng.uniform(0.0, 2.0 * np.pi, 40)
        radii = rng.uniform(0.0, 4.0, 40)
        xs = 4444520 + radii * np.cos(angles)
        ys = 7514505 + radii * np.sin(angles)
        zs = rng.uniform(2.0, 6.0, 40)
        tiles_dir = _make_laz(tmp_path, "tile_001.laz", xs, ys, zs)

        report_path = _make_report(
            tmp_path,
            {
                "status": {"dataset": {"overall": "WARNING"}},
                "summary": {
                    "id_reconciliation": {
                        "copa_only_ids": [],
                        "arboles_only_ids": ["48"],
                    }
                },
                "per_crown": [{"arbol_id": "1", "status": "OK", "flags": []}],
            },
        )

        result = inspect_tree_module.inspect_tree(
            "48",
            copa_path=copa_path,
            arboles_path=arboles_path,
            tiles_dir=tiles_dir,
            report_path=report_path,
            point_buffer_m=5.0,
        )

        assert result["found_in"] == {
            "arboles": True,
            "copa": False,
            "consistency_report": False,
        }
        assert result["consistency"]["listed_in_arboles_only_ids"] is True
        assert result["lidar"]["source"] == "point_buffer"
        assert result["lidar"]["buffer_used_m"] == 5.0
        assert result["lidar"]["n_points"] == 40
        assert result["nearest_crown"]["arbol_id"] == "1"
        assert result["nearest_crown"]["distance_m"] == 10.0

    def test_main_prints_json(self, tmp_path, monkeypatch, capsys):
        copa_path = _make_copa(tmp_path, [1])
        arboles_path = _make_arboles(tmp_path, [1])
        tiles_dir = _make_laz(tmp_path, "tile_001.laz", [4444505], [7514505], [4.0])
        report_path = _make_report(
            tmp_path,
            {
                "status": {"dataset": {"overall": "OK"}},
                "summary": {"id_reconciliation": {"copa_only_ids": [], "arboles_only_ids": []}},
                "per_crown": [{"arbol_id": "1", "status": "OK", "flags": []}],
            },
        )

        monkeypatch.setattr(
            sys,
            "argv",
            [
                "inspect_tree.py",
                "--arbol-id",
                "1",
                "--copa-path",
                str(copa_path),
                "--arboles-path",
                str(arboles_path),
                "--tiles-dir",
                str(tiles_dir),
                "--report-path",
                str(report_path),
            ],
        )

        inspect_tree_module.main()
        output = json.loads(capsys.readouterr().out)
        assert output["arbol_id"] == "1"
        assert output["found_in"]["copa"] is True

    def test_export_tree_figure_creates_png(self, tmp_path):
        copa_path = _make_copa(tmp_path, [1])
        arboles_path = _make_arboles(tmp_path, [1])
        figure_path = tmp_path / "figures" / "tree_1.png"

        result = inspect_tree_module.export_tree_figure(
            "1",
            copa_path=copa_path,
            arboles_path=arboles_path,
            figure_path=figure_path,
        )

        assert result["generated"] is True
        assert result["path"] == str(figure_path)
        assert figure_path.exists()
        assert figure_path.stat().st_size > 0

    def test_main_with_export_figure_adds_figure_block(self, tmp_path, monkeypatch, capsys):
        copa_path = _make_copa(tmp_path, [1])
        arboles_path = _make_arboles(tmp_path, [1])
        tiles_dir = _make_laz(tmp_path, "tile_001.laz", [4444505], [7514505], [4.0])
        report_path = _make_report(
            tmp_path,
            {
                "status": {"dataset": {"overall": "OK"}},
                "summary": {"id_reconciliation": {"copa_only_ids": [], "arboles_only_ids": []}},
                "per_crown": [{"arbol_id": "1", "status": "OK", "flags": []}],
            },
        )
        figure_path = tmp_path / "figures" / "tree_1_from_main.png"

        monkeypatch.setattr(
            sys,
            "argv",
            [
                "inspect_tree.py",
                "--arbol-id",
                "1",
                "--copa-path",
                str(copa_path),
                "--arboles-path",
                str(arboles_path),
                "--tiles-dir",
                str(tiles_dir),
                "--report-path",
                str(report_path),
                "--export-figure",
                "--figure-path",
                str(figure_path),
            ],
        )

        inspect_tree_module.main()
        output = json.loads(capsys.readouterr().out)
        assert output["figure"]["generated"] is True
        assert output["figure"]["path"] == str(figure_path)
        assert figure_path.exists()

    def test_inspect_tree_handles_missing_geometry(self, tmp_path):
        copa_path = _make_copa(tmp_path, [1])
        arboles = gpd.GeoDataFrame(
            {
                "Arbol": [48],
                "Especie": ["SCLO"],
                "Altura": [4.0],
                "geometry": [None],
            },
            crs=f"EPSG:{EPSG}",
        )
        arboles_path = tmp_path / "Arboles" / "Arboles.shp"
        arboles_path.parent.mkdir(parents=True, exist_ok=True)
        arboles.to_file(arboles_path)
        tiles_dir = tmp_path / "tiles"
        tiles_dir.mkdir()
        report_path = _make_report(
            tmp_path,
            {
                "status": {"dataset": {"overall": "WARNING"}},
                "summary": {
                    "id_reconciliation": {
                        "copa_only_ids": [],
                        "arboles_only_ids": ["48"],
                    }
                },
                "per_crown": [],
            },
        )

        result = inspect_tree_module.inspect_tree(
            "48",
            copa_path=copa_path,
            arboles_path=arboles_path,
            tiles_dir=tiles_dir,
            report_path=report_path,
        )

        assert result["found_in"]["arboles"] is True
        assert result["found_in"]["copa"] is False
        assert result["lidar"]["available"] is False
        assert result["lidar"]["reason"] == "missing_geometry"
        assert result["nearest_crown"] is None