import pytest
from pathlib import Path
import sys
import laspy
import numpy as np
import geopandas as gpd
from shapely.geometry import Point
import importlib.util

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import from numbered directory
spec = importlib.util.spec_from_file_location(
    "site_area_calculator",
    Path(__file__).parent.parent.parent / "steps" / "06_site_summary" / "site_area_calculator.py"
)
site_area_calculator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_area_calculator)


def test_calculate_area_from_single_tile_bbox(tmp_path):
    """Test calculating site area from a single tile's bounding box."""
    # Create mock LAZ with known bbox: 100x100m tile
    las = laspy.create(point_format=3, file_version="1.2")
    las.x = np.array([0, 100, 100, 0])
    las.y = np.array([0, 0, 100, 100])
    las.z = np.array([10, 10, 10, 10])
    
    tile_path = tmp_path / "tile_001.laz"
    las.write(tile_path)
    
    result = site_area_calculator.calculate_site_area_from_tiles(tmp_path)
    
    assert result["area_m2"] == pytest.approx(10000.0, rel=0.01)
    assert result["area_ha"] == pytest.approx(1.0, rel=0.01)
    assert result["method"] == "from_tiles"
    assert result["n_tiles"] == 1


def test_calculate_area_from_gpkg_when_no_tiles(tmp_path):
    """Test calculating site area from GeoPackage bbox when tiles are unavailable."""
    # Create mock GeoPackage with known extent: 100x100m
    points = [Point(0, 0), Point(100, 0), Point(100, 100), Point(0, 100)]
    gdf = gpd.GeoDataFrame(geometry=points, crs="EPSG:5346")
    
    gpkg_path = tmp_path / "trees.gpkg"
    gdf.to_file(gpkg_path, layer="apices", driver="GPKG")
    
    result = site_area_calculator.calculate_site_area_from_gpkg(gpkg_path)
    
    assert result["area_m2"] == pytest.approx(10000.0, rel=0.01)
    assert result["area_ha"] == pytest.approx(1.0, rel=0.01)
    assert result["method"] == "from_gpkg_bbox"
    assert result["n_trees"] == 4
