"""
Tests for denoise_data.py — outlier removal and Z-range filtering.

These tests import PDAL which bundles its own Apache Arrow C++ runtime.
On macOS this conflicts with PyArrow's Arrow runtime (same filesystem
handler gets registered from two different shared libraries). On Linux
the dynamic linker handles this correctly, so the skip only applies
when running on macOS.
"""

import json
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest

if sys.platform == "darwin":
    pytest.skip(
        "PDAL + PyArrow library conflict on macOS (same Arrow ABI loaded "
        "from two different .dylib paths). Tests work on Linux. "
        "See tests/test_ingestion/test_denoise_data.py for details.",
        allow_module_level=True,
    )

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
import importlib

try:
    denoise_module = importlib.import_module("steps.01_ingestion.denoise_data")
except ModuleNotFoundError as exc:
    # pdal no tiene wheels para Linux y el runner de CI no lo puede compilar
    # (Ubuntu noble no distribuye PDAL): ver .github/workflows/tests-pipeline.yml.
    if exc.name != "pdal":
        raise
    pytest.skip(
        "PDAL no esta instalado; ver .github/workflows/tests-pipeline.yml.",
        allow_module_level=True,
    )

remove_outliers = denoise_module.remove_outliers
main = denoise_module.main


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def simple_tile(tmp_path) -> Path:
    """100×100m tile with points at Z in [5, 30] — all within valid range."""
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]

    rng = np.random.default_rng(42)
    n = 500
    x = rng.uniform(500000, 500100, n)
    y = rng.uniform(4500000, 4500100, n)
    z = rng.uniform(5, 30, n)

    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    rec.x, rec.y, rec.z = x, y, z
    rec.classification = np.full(n, 5, dtype=np.uint8)

    out = tmp_path / "tile_000_000.laz"
    with laspy.open(out, mode="w", header=header) as w:
        w.write_points(rec)
    return out


@pytest.fixture
def tile_with_outliers(tmp_path) -> Path:
    """Tile with a handful of extreme Z outliers well outside the valid range."""
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]

    rng = np.random.default_rng(7)
    n_valid = 500
    x = rng.uniform(500000, 500100, n_valid)
    y = rng.uniform(4500000, 4500100, n_valid)
    z = rng.uniform(5, 30, n_valid)

    # Append 5 extreme outliers
    x = np.concatenate([x, [500050] * 5])
    y = np.concatenate([y, [4500050] * 5])
    z = np.concatenate([z, [200, 300, -50, -100, 500]])

    n = len(x)
    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    rec.x, rec.y, rec.z = x, y, z
    rec.classification = np.full(n, 5, dtype=np.uint8)

    out = tmp_path / "tile_with_outliers.laz"
    with laspy.open(out, mode="w", header=header) as w:
        w.write_points(rec)
    return out


# ---------------------------------------------------------------------------
# Tests: remove_outliers
# ---------------------------------------------------------------------------

class TestRemoveOutliers:
    def test_output_file_created(self, simple_tile, tmp_path):
        out = tmp_path / "out" / "clean.laz"
        remove_outliers(simple_tile, out)
        assert out.exists()

    def test_output_has_fewer_or_equal_points(self, simple_tile, tmp_path):
        out = tmp_path / "clean.laz"
        n_in = laspy.read(simple_tile).header.point_count
        n_out = remove_outliers(simple_tile, out)
        assert n_out <= n_in

    def test_outliers_removed_by_z_range(self, tile_with_outliers, tmp_path):
        out = tmp_path / "clean_outliers.laz"
        remove_outliers(tile_with_outliers, out, z_min=-10.0, z_max=100.0)
        cleaned = laspy.read(out)
        assert np.all(cleaned.z >= -10.0)
        assert np.all(cleaned.z <= 100.0)

    def test_no_z_clip_when_limits_none(self, tile_with_outliers, tmp_path):
        """Sin z_min/z_max no hay filtro range: se conservan los 505 puntos."""
        out = tmp_path / "no_clip.laz"
        n = remove_outliers(tile_with_outliers, out, z_min=None, z_max=None)
        assert n == 505
        cleaned = laspy.read(out)
        assert len(cleaned.z) == 505
        # Los outliers extremos (Z=500 y Z=-100) quedan: no hay clip de Z
        assert float(cleaned.z.max()) == 500.0
        assert float(cleaned.z.min()) == -100.0

    def test_output_dir_created_if_missing(self, simple_tile, tmp_path):
        nested = tmp_path / "a" / "b" / "c" / "tile.laz"
        remove_outliers(simple_tile, nested)
        assert nested.exists()

    def test_returns_point_count(self, simple_tile, tmp_path):
        out = tmp_path / "ret_count.laz"
        n = remove_outliers(simple_tile, out)
        assert isinstance(n, int)
        assert n > 0

    def test_laz_compression(self, simple_tile, tmp_path):
        out = tmp_path / "compressed.laz"
        remove_outliers(simple_tile, out)
        # File extension .laz implies LAZ compression; laspy can read it back
        result = laspy.read(out)
        assert result.header.point_count > 0

    def test_nonexistent_input_raises(self, tmp_path):
        with pytest.raises(Exception):
            remove_outliers(tmp_path / "ghost.laz", tmp_path / "out.laz")


# ---------------------------------------------------------------------------
# Tests: main()
# ---------------------------------------------------------------------------

class TestDenoiseMain:
    def test_main_exits_when_no_tiles(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "data" / "01_raw_tiles").mkdir(parents=True)
        (tmp_path / "data" / "03_interim" / "cleaned_tiles").mkdir(parents=True)
        with pytest.raises(SystemExit) as exc_info:
            main()
        assert exc_info.value.code == 1

    def test_main_processes_tiles(self, simple_tile, tmp_path, monkeypatch):
        # Set up fake project root
        monkeypatch.chdir(tmp_path)
        raw_tiles = tmp_path / "data" / "01_raw_tiles"
        raw_tiles.mkdir(parents=True)
        # Copy simple_tile into the raw_tiles dir
        import shutil
        shutil.copy(simple_tile, raw_tiles / "tile_000_000.laz")

        main()

        out_dir = tmp_path / "data" / "03_interim" / "cleaned_tiles"
        assert out_dir.exists()
        assert len(list(out_dir.glob("*.laz"))) == 1
