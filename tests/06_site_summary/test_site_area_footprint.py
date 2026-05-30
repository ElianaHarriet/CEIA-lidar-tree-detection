import pytest
from pathlib import Path
import importlib.util

# Import from numbered directory using importlib
spec = importlib.util.spec_from_file_location(
    "site_area_calculator_footprint",
    Path(__file__).parent.parent.parent / "forest_lidar_pipeline" / "steps" / "06_site_summary" / "site_area_calculator.py"
)
site_area_calculator_footprint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_area_calculator_footprint)


def test_calculate_site_area_from_tiles_footprint_real():
    # Test real: dos cuadrados de 10x10m, uno desplazado, sin solapamiento
    from shapely.geometry import box
    tile1 = box(0, 0, 10, 10)  # 100 m2
    tile2 = box(10, 0, 20, 10)  # 100 m2, adyacente
    result = site_area_calculator_footprint.calculate_site_area_from_tiles([tile1, tile2])
    assert result["area_m2"] == 200.0
    assert result["area_ha"] == 0.02
    assert result["n_tiles"] == 2
    assert result["method"] == "from_tile_footprints"

def test_calculate_site_area_from_tiles_footprint_overlap():
    # Test real: dos cuadrados de 10x10m, solapados 50%
    from shapely.geometry import box
    tile1 = box(0, 0, 10, 10)  # 100 m2
    tile2 = box(5, 0, 15, 10)  # 100 m2, solapa 50 m2
    result = site_area_calculator_footprint.calculate_site_area_from_tiles([tile1, tile2])
    # Área unión = 150 m2
    assert result["area_m2"] == 150.0
    assert result["area_ha"] == 0.015
    assert result["n_tiles"] == 2
    assert result["method"] == "from_tile_footprints"
