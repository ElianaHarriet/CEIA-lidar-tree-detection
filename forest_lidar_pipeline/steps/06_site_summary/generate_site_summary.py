"""Generate site-level summary table with tree count, density, and coverage.

This script integrates area calculation and coverage metrics to produce
a consolidated site summary table and report.
"""
from pathlib import Path
import json
import pandas as pd
import geopandas as gpd
import logging
import yaml
import importlib.util
import laspy
from shapely.geometry import box

# Import modules from numbered directory
_module_dir = Path(__file__).parent

spec_area = importlib.util.spec_from_file_location(
    "site_area_calculator",
    _module_dir / "site_area_calculator.py"
)
site_area_calculator = importlib.util.module_from_spec(spec_area)
spec_area.loader.exec_module(site_area_calculator)

spec_coverage = importlib.util.spec_from_file_location(
    "crown_coverage_calculator",
    _module_dir / "crown_coverage_calculator.py"
)
crown_coverage_calculator = importlib.util.module_from_spec(spec_coverage)
spec_coverage.loader.exec_module(crown_coverage_calculator)

calculate_site_area_from_tiles = site_area_calculator.calculate_site_area_from_tiles
calculate_crown_coverage = crown_coverage_calculator.calculate_crown_coverage

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]  # steps/06_site_summary/generate_site_summary.py -> forest_lidar_pipeline/
PARAMS_FILE = REPO_ROOT / "params.yaml"
TILES_DIR = REPO_ROOT / "data" / "04_features" / "segmented_tiles"
GPKG_PATH = REPO_ROOT / "data" / "06_reporting" / "trees.gpkg"
TREE_OUTPUTS_REPORT = REPO_ROOT / "data" / "06_reporting" / "tree_outputs_report.json"
OUTPUT_CSV = REPO_ROOT / "data" / "06_reporting" / "site_summary_table.csv"
OUTPUT_JSON = REPO_ROOT / "data" / "06_reporting" / "site_summary_report.json"


def _load_params():
    """Load parameters from params.yaml."""
    if not PARAMS_FILE.exists():
        return {"site_name_override": None}
    
    with open(PARAMS_FILE) as f:
        params = yaml.safe_load(f)
    
    return params.get("site_summary", {})


def _detect_site_name(tiles_dir: Path, gpkg_path: Path) -> str:
    """Auto-detect site name from data files.
    
    Priority:
    1. First LAZ file name (without tile suffix)
    2. Parent directory name of tiles
    3. Fallback to "site"
    """
    # Try to get name from first LAZ file
    laz_files = sorted(tiles_dir.glob("*.laz"))
    if laz_files:
        # Get filename without extension and remove tile suffix pattern
        filename = laz_files[0].stem
        # Remove segmented-tile suffixes first (e.g. _tile_000_001)
        if "_tile_" in filename:
            site_name = filename.split("_tile_", 1)[0]
            if site_name:
                return site_name

        # Fall back to removing common numeric tile suffixes like _001
        import re
        site_name = re.sub(r'_\d{3,}$', '', filename)
        if site_name and site_name != filename:
            return site_name
        # If no pattern removed, use first part before underscore
        return filename.split('_')[0] if '_' in filename else filename
    
    # Try parent directory name
    if tiles_dir.parent.name != "04_features":
        return tiles_dir.parent.name
    
    # Fallback
    return "site"


def _calculate_tile_metrics(tile_path: Path, apices_gdf: gpd.GeoDataFrame, crowns_gdf: gpd.GeoDataFrame):
    """Calculate metrics for a single tile.
    
    Args:
        tile_path: Path to LAZ tile
        apices_gdf: GeoDataFrame with all tree apices
        crowns_gdf: GeoDataFrame with all tree crowns
        
    Returns:
        dict with tile metrics
    """
    # Get tile bbox
    las = laspy.read(tile_path)
    tile_area_m2 = (las.header.max[0] - las.header.min[0]) * (las.header.max[1] - las.header.min[1])
    tile_area_ha = tile_area_m2 / 10000
    
    # Filter trees within tile bbox
    minx, miny = las.header.min[0], las.header.min[1]
    maxx, maxy = las.header.max[0], las.header.max[1]
    
    tile_apices = apices_gdf.cx[minx:maxx, miny:maxy]
    tile_crowns = crowns_gdf.cx[minx:maxx, miny:maxy]
    
    n_trees = len(tile_apices)
    densidad = n_trees / tile_area_ha if tile_area_ha > 0 else 0
    
    # Calculate coverage for this tile
    if len(tile_crowns) > 0:
        coverage = calculate_crown_coverage(tile_crowns, tile_area_m2)
        crown_area_gross_ha = coverage["crown_area_total_ha"]
        crown_area_net_ha = coverage["crown_area_union_ha"]
        coverage_pct_net = coverage["coverage_pct_net"]
    else:
        crown_area_gross_ha = 0.0
        crown_area_net_ha = 0.0
        coverage_pct_net = 0.0
    
    return {
        "tile": tile_path.stem,
        "area_ha": tile_area_ha,
        "minx": minx,
        "miny": miny,
        "maxx": maxx,
        "maxy": maxy,
        "n_individuos": n_trees,
        "densidad_ind_ha": densidad,
        "crown_area_gross_ha": crown_area_gross_ha,
        "crown_area_net_ha": crown_area_net_ha,
        "coverage_pct_net": coverage_pct_net
    }


def main(
    tiles_dir: Path,
    gpkg_path: Path,
    tree_outputs_report_path: Path,
    output_csv: Path,
    output_json: Path,
    output_geojson: Path = None,
    site_name: str = None
):
    """Generate site summary table and report.
    
    Args:
        tiles_dir: Directory containing segmented LAZ tiles
        gpkg_path: Path to trees.gpkg with apices and crowns layers
        tree_outputs_report_path: Path to tree_outputs_report.json
        output_csv: Path for output CSV table
        output_json: Path for output JSON report
        output_geojson: Optional path for output GeoJSON with tile geometries
        site_name: Name of the site (optional, will auto-detect if None)
    """
    logging.basicConfig(level=logging.INFO)
    
    # Auto-detect site name if not provided
    if site_name is None:
        site_name = _detect_site_name(tiles_dir, gpkg_path)
        logger.info(f"Auto-detected site name: {site_name}")
    
    # Calculate site area from tiles
    logger.info(f"Calculating site area from tiles in {tiles_dir}")
    site_area = calculate_site_area_from_tiles(tiles_dir)
    
    # Load trees from GeoPackage
    logger.info(f"Loading trees from {gpkg_path}")
    apices_gdf = gpd.read_file(gpkg_path, layer="apices")
    crowns_gdf = gpd.read_file(gpkg_path, layer="crowns")
    
    n_individuos = len(apices_gdf)
    densidad_ind_ha = n_individuos / site_area["area_ha"]
    
    # Calculate coverage metrics for whole site
    logger.info("Calculating crown coverage metrics for whole site")
    coverage = calculate_crown_coverage(crowns_gdf, site_area["area_m2"])
    
    # Calculate metrics per tile
    logger.info("Calculating metrics per tile")
    tile_files = sorted(tiles_dir.glob("*.laz"))
    tile_rows = []
    
    for tile_path in tile_files:
        tile_metrics = _calculate_tile_metrics(tile_path, apices_gdf, crowns_gdf)
        tile_metrics["site"] = site_name
        tile_rows.append(tile_metrics)
    
    # Build CSV table with per-tile rows + TOTAL row
    df_tiles = pd.DataFrame(tile_rows)
    
    # Add TOTAL row
    total_row = {
        "site": site_name,
        "tile": "TOTAL",
        "area_ha": round(site_area["area_ha"], 2),
        "n_individuos": n_individuos,
        "densidad_ind_ha": round(densidad_ind_ha, 2),
        "crown_area_gross_ha": round(coverage["crown_area_total_ha"], 2),
        "crown_area_net_ha": round(coverage["crown_area_union_ha"], 2),
        "coverage_pct_net": round(coverage["coverage_pct_net"], 1)
    }
    
    df = pd.concat([df_tiles, pd.DataFrame([total_row])], ignore_index=True)
    
    # Round numeric columns
    df["area_ha"] = df["area_ha"].round(2)
    df["densidad_ind_ha"] = df["densidad_ind_ha"].round(2)
    df["crown_area_gross_ha"] = df["crown_area_gross_ha"].round(2)
    df["crown_area_net_ha"] = df["crown_area_net_ha"].round(2)
    df["coverage_pct_net"] = df["coverage_pct_net"].round(1)
    
    # Reorder columns
    df = df[["site", "tile", "area_ha", "n_individuos", "densidad_ind_ha", 
             "crown_area_gross_ha", "crown_area_net_ha", "coverage_pct_net"]]
    
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_csv, index=False)

    if output_geojson is not None:
        logger.info("Generating GeoJSON with tile geometries")
        geojson_rows = df_tiles.copy()
        geojson_rows["geometry"] = [
            box(row["minx"], row["miny"], row["maxx"], row["maxy"])
            for _, row in geojson_rows.iterrows()
        ]
        geojson_rows = geojson_rows.drop(columns=["minx", "miny", "maxx", "maxy"])
        gdf_tiles = gpd.GeoDataFrame(geojson_rows, geometry="geometry", crs=apices_gdf.crs)
        gdf_tiles = gdf_tiles[gdf_tiles.geometry.notna()]
        output_geojson.parent.mkdir(parents=True, exist_ok=True)
        gdf_tiles.to_file(output_geojson, driver="GeoJSON")
        logger.info(f"GeoJSON written to: {output_geojson} ({len(gdf_tiles)} tiles)")
    
    # Load tree_outputs_report for consistency check
    logger.info(f"Loading tree outputs report from {tree_outputs_report_path}")
    with open(tree_outputs_report_path) as f:
        tree_outputs_report = json.load(f)
    
    n_trees_report = tree_outputs_report.get("n_trees", 0)
    n_trees_apices = len(apices_gdf)
    n_trees_crowns = len(crowns_gdf)
    
    # Check consistency
    match = (n_trees_report == n_trees_apices == n_trees_crowns)
    diff_pct = abs(n_trees_report - n_individuos) / n_trees_report * 100 if n_trees_report > 0 else 0
    
    status = "OK" if match else "WARNING"
    
    if not match:
        logger.warning(
            f"Consistency check failed: tree_outputs_report={n_trees_report}, "
            f"apices={n_trees_apices}, crowns={n_trees_crowns}"
        )
    
    # Build JSON report
    report = {
        "status": status,
        "site": {
            "name": site_name,
            "area_ha": round(site_area["area_ha"], 2),
            "area_m2": round(site_area["area_m2"], 2),
            "calculation_method": site_area["method"]
        },
        "trees": {
            "n_individuos": n_individuos,
            "densidad_ind_ha": round(densidad_ind_ha, 2)
        },
        "coverage": coverage,
        "quality_checks": {
            "consistency_hu3_vs_hu4": {
                "n_trees_tree_outputs_report": n_trees_report,
                "n_trees_apices_layer": n_trees_apices,
                "n_trees_crowns_layer": n_trees_crowns,
                "match": match,
                "diff_pct": round(diff_pct, 2)
            }
        }
    }
    
    output_json.parent.mkdir(parents=True, exist_ok=True)
    with open(output_json, "w") as f:
        json.dump(report, f, indent=2)
    
    logger.info(f"Site summary generated: {n_individuos} trees, {densidad_ind_ha:.1f} ind/ha")
    logger.info(f"CSV written to: {output_csv} ({len(df)} rows: {len(tile_files)} tiles + 1 TOTAL)")
    logger.info(f"JSON written to: {output_json}")


if __name__ == "__main__":
    """Main entry point for DVC execution."""
    logging.basicConfig(level=logging.INFO)
    
    params = _load_params()
    site_name = params.get("site_name_override") or None  # None to trigger auto-detection
    export_geojson = params.get("export_geojson", False)
    
    if site_name:
        logger.info(f"Using site name from params: {site_name}")
    else:
        logger.info("No site name override, will auto-detect from data")

    output_geojson = (
        REPO_ROOT / "data" / "06_reporting" / "site_summary_tiles.geojson"
        if export_geojson
        else None
    )
    
    main(
        tiles_dir=TILES_DIR,
        gpkg_path=GPKG_PATH,
        tree_outputs_report_path=TREE_OUTPUTS_REPORT,
        output_csv=OUTPUT_CSV,
        output_json=OUTPUT_JSON,
        output_geojson=output_geojson,
        site_name=site_name
    )
    
    logger.info("Site summary generation complete")
