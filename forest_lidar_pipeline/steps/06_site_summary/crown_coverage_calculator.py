"""Calculate crown coverage metrics."""
import geopandas as gpd


def calculate_crown_coverage(crowns_gdf: gpd.GeoDataFrame, site_area_m2: float) -> dict:
    """Calculate crown coverage metrics (gross and net).
    
    Args:
        crowns_gdf: GeoDataFrame with crown polygons
        site_area_m2: Total site area in square meters
        
    Returns:
        Dictionary with coverage metrics
    """
    crown_area_total = crowns_gdf.geometry.area.sum()
    coverage_pct_gross = (crown_area_total / site_area_m2) * 100.0
    
    # Calculate net coverage (union removes overlaps)
    crown_union = crowns_gdf.geometry.unary_union
    crown_area_union = crown_union.area
    coverage_pct_net = (crown_area_union / site_area_m2) * 100.0
    
    return {
        "crown_area_total_m2": float(crown_area_total),
        "crown_area_total_ha": float(crown_area_total / 10000.0),
        "crown_area_union_m2": float(crown_area_union),
        "crown_area_union_ha": float(crown_area_union / 10000.0),
        "coverage_pct_gross": float(coverage_pct_gross),
        "coverage_pct_net": float(coverage_pct_net)
    }
