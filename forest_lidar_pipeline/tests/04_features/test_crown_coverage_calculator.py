import pytest
from pathlib import Path
import sys
import geopandas as gpd
from shapely.geometry import Polygon
import importlib.util

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Import from numbered directory
spec = importlib.util.spec_from_file_location(
    "crown_coverage_calculator",
    Path(__file__).parent.parent.parent / "steps" / "06_site_summary" / "crown_coverage_calculator.py"
)
crown_coverage_calculator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crown_coverage_calculator)


def test_calculate_gross_coverage():
    """Test calculating gross coverage (sum of all crown areas)."""
    # Create 3 trees with known areas (no overlap)
    crowns = [
        Polygon([(0, 0), (10, 0), (10, 10), (0, 10)]),  # 100 m2
        Polygon([(20, 0), (30, 0), (30, 10), (20, 10)]),  # 100 m2
        Polygon([(40, 0), (50, 0), (50, 10), (40, 10)])   # 100 m2
    ]
    gdf = gpd.GeoDataFrame(geometry=crowns, crs="EPSG:5346")
    
    site_area_m2 = 10000.0  # 1 ha
    result = crown_coverage_calculator.calculate_crown_coverage(gdf, site_area_m2)
    
    assert result["crown_area_total_m2"] == 300.0
    assert result["crown_area_total_ha"] == pytest.approx(0.03, rel=0.01)
    assert result["coverage_pct_gross"] == pytest.approx(3.0, rel=0.01)


def test_calculate_net_coverage_with_overlap():
    """Test calculating net coverage (union) when crowns overlap."""
    # Create 2 overlapping squares: each 100 m2, overlap is 50 m2
    crowns = [
        Polygon([(0, 0), (10, 0), (10, 10), (0, 10)]),  # 100 m2
        Polygon([(5, 0), (15, 0), (15, 10), (5, 10)])   # 100 m2, overlaps 50 m2
    ]
    gdf = gpd.GeoDataFrame(geometry=crowns, crs="EPSG:5346")
    
    site_area_m2 = 10000.0
    result = crown_coverage_calculator.calculate_crown_coverage(gdf, site_area_m2)
    
    # Gross = 200, Net = 150 (union removes overlap)
    assert result["crown_area_total_m2"] == 200.0
    assert result["crown_area_union_m2"] == pytest.approx(150.0, rel=0.01)
    assert result["crown_area_union_ha"] == pytest.approx(0.015, rel=0.01)
    assert result["coverage_pct_net"] == pytest.approx(1.5, rel=0.01)
