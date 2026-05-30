"""Calculate site area from LAZ tiles or GeoPackage."""
from pathlib import Path
import laspy
import geopandas as gpd


def calculate_site_area_from_tiles(tiles_dir: Path) -> dict:
    """Calculate site area from bounding boxes of all LAZ tiles.
    
    Args:
        tiles_dir: Directory containing .laz files
        
    Returns:
        Dictionary with area_m2, area_ha, method, and n_tiles
    """
    laz_files = list(tiles_dir.glob("*.laz"))
    
    if not laz_files:
        raise ValueError(f"No LAZ files found in {tiles_dir}")
    
    min_x, max_x = float("inf"), float("-inf")
    min_y, max_y = float("inf"), float("-inf")
    
    for laz_path in laz_files:
        las = laspy.read(laz_path)
        header = las.header
        min_x = min(min_x, header.x_min)
        max_x = max(max_x, header.x_max)
        min_y = min(min_y, header.y_min)
        max_y = max(max_y, header.y_max)
    
    width = max_x - min_x
    height = max_y - min_y
    area_m2 = width * height
    area_ha = area_m2 / 10000.0
    
    return {
        "area_m2": float(area_m2),
        "area_ha": float(area_ha),
        "method": "from_tiles",
        "n_tiles": len(laz_files)
    }


def calculate_site_area_from_gpkg(gpkg_path: Path, layer: str = "apices") -> dict:
    """Calculate site area from GeoPackage bounding box (fallback method).
    
    Args:
        gpkg_path: Path to GeoPackage file
        layer: Layer name to read (default: "apices")
        
    Returns:
        Dictionary with area_m2, area_ha, method, and n_trees
    """
    gdf = gpd.read_file(gpkg_path, layer=layer)
    bounds = gdf.total_bounds  # [minx, miny, maxx, maxy]
    
    width = bounds[2] - bounds[0]
    height = bounds[3] - bounds[1]
    area_m2 = width * height
    area_ha = area_m2 / 10000.0
    
    return {
        "area_m2": float(area_m2),
        "area_ha": float(area_ha),
        "method": "from_gpkg_bbox",
        "n_trees": len(gdf)
    }


def calculate_site_area_from_tiles(tile_footprints):
    """
    Calculate site area from a list of tile footprints (shapely Polygon objects).
    Args:
        tile_footprints: list of shapely.geometry.Polygon
    Returns:
        dict with area_m2, area_ha, method, n_tiles
    """
    from shapely.ops import unary_union
    if not tile_footprints:
        raise ValueError("No tile footprints provided")
    union = unary_union(tile_footprints)
    area_m2 = union.area
    area_ha = area_m2 / 10000.0
    return {
        "area_m2": float(area_m2),
        "area_ha": float(area_ha),
        "method": "from_tile_footprints",
        "n_tiles": len(tile_footprints)
    }
