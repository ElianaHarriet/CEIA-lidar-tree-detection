"""
Label ingestion and validation for LiDAR tree detection.

Loads Copa.shp (crown polygons) and Arboles.shp (tree points with
species / DBH) from data/02_external/, validates CRS alignment with
the LiDAR file in data/01_raw/, and produces a JSON report at
data/06_reporting/label_ingestion_report.json.
"""

import json
import logging
import sys
from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

EXPECTED_CRS = "EPSG:5346"
COPA_PATH = Path("data/02_external/Copa/Copa.shp")
ARBOLES_PATH = Path("data/02_external/Arboles/Arboles.shp")
RAW_DIR = Path("data/01_raw")
OUTPUT_PATH = Path("data/06_reporting/label_ingestion_report.json")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _las_bounds(las_path: Path) -> dict:
    """Return bounding box of a LAS/LAZ file from its header."""
    with laspy.open(las_path) as f:
        h = f.header
        return {
            "x_min": float(h.x_min), "x_max": float(h.x_max),
            "y_min": float(h.y_min), "y_max": float(h.y_max),
        }


def _check_crs(gdf: gpd.GeoDataFrame, name: str, expected: str) -> str | None:
    """Return an error string if CRS does not match, else None."""
    actual = f"EPSG:{gdf.crs.to_epsg()}" if gdf.crs else "None"
    if actual != expected:
        return f"{name}: expected {expected}, got {actual}"
    return None


def _bounds_overlap(bounds: dict, gdf: gpd.GeoDataFrame) -> bool:
    """Check whether the LAS bounding box overlaps with the GeoDataFrame extent."""
    minx, miny, maxx, maxy = gdf.total_bounds
    return not (
        maxx < bounds["x_min"] or minx > bounds["x_max"] or
        maxy < bounds["y_min"] or miny > bounds["y_max"]
    )


# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

def validate_and_report(
    copa_path: Path = COPA_PATH,
    arboles_path: Path = ARBOLES_PATH,
    raw_dir: Path = RAW_DIR,
    expected_crs: str = EXPECTED_CRS,
) -> dict:
    """
    Load shapefiles, validate CRS and spatial overlap with the LAS file,
    and return a structured report dictionary.
    """
    errors = []

    # --- Load shapefiles ---
    logger.info("Loading %s", copa_path)
    copa = gpd.read_file(copa_path)

    logger.info("Loading %s", arboles_path)
    arboles = gpd.read_file(arboles_path)

    # --- CRS validation ---
    for err in [_check_crs(copa, "Copa", expected_crs),
                _check_crs(arboles, "Arboles", expected_crs)]:
        if err:
            errors.append(err)

    # --- LAS bounds ---
    las_files = sorted(raw_dir.glob("*.las")) + sorted(raw_dir.glob("*.laz"))
    if not las_files:
        errors.append(f"No LAS/LAZ files found in {raw_dir}")
        las_bounds = {}
    else:
        las_path = las_files[0]
        logger.info("Reading LAS header: %s", las_path.name)
        las_bounds = _las_bounds(las_path)

    # --- Spatial overlap ---
    copa_overlap = _bounds_overlap(las_bounds, copa) if las_bounds else False
    arboles_overlap = _bounds_overlap(las_bounds, arboles) if las_bounds else False
    if not copa_overlap:
        errors.append("Copa shapefile does not overlap with LAS bounding box")
    if not arboles_overlap:
        errors.append("Arboles shapefile does not overlap with LAS bounding box")

    # --- Crown statistics ---
    copa_area_m2 = float(copa.geometry.area.sum()) if copa.crs else 0.0
    copa_area_ha = copa_area_m2 / 10_000

    # --- Species distribution ---
    species_counts: dict = {}
    if "Especie" in arboles.columns:
        species_counts = arboles["Especie"].value_counts().to_dict()

    # --- Numeric stats for Arboles fields ---
    numeric_stats: dict = {}
    for col in ["Perimetro", "Altura"]:
        if col in arboles.columns:
            vals = arboles[col].dropna().astype(float)
            if len(vals):
                numeric_stats[col] = {
                    "mean": round(float(vals.mean()), 3),
                    "std": round(float(vals.std()), 3),
                    "min": round(float(vals.min()), 3),
                    "max": round(float(vals.max()), 3),
                    "n": int(len(vals)),
                }

    report = {
        "status": "OK" if not errors else "ERROR",
        "errors": errors,
        "crs": {
            "expected": expected_crs,
            "copa": f"EPSG:{copa.crs.to_epsg()}" if copa.crs else None,
            "arboles": f"EPSG:{arboles.crs.to_epsg()}" if arboles.crs else None,
        },
        "las_bounds": las_bounds,
        "copa": {
            "n_polygons": int(len(copa)),
            "total_area_ha": round(copa_area_ha, 4),
            "mean_crown_area_m2": round(copa_area_m2 / len(copa), 3) if len(copa) else 0,
            "spatial_overlap_with_las": copa_overlap,
        },
        "arboles": {
            "n_trees": int(len(arboles)),
            "columns": list(arboles.columns.drop("geometry")),
            "species_counts": species_counts,
            "numeric_stats": numeric_stats,
            "spatial_overlap_with_las": arboles_overlap,
        },
    }

    return report


def main():
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    report = validate_and_report(
        copa_path=COPA_PATH,
        arboles_path=ARBOLES_PATH,
        raw_dir=RAW_DIR,
        expected_crs=EXPECTED_CRS,
    )

    with open(OUTPUT_PATH, "w") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)

    logger.info("Report written to %s", OUTPUT_PATH)

    if report["status"] == "ERROR":
        for err in report["errors"]:
            logger.error("Validation error: %s", err)
        sys.exit(1)

    logger.info(
        "Labels OK — Copa: %d polygons (%.2f ha) | Arboles: %d trees",
        report["copa"]["n_polygons"],
        report["copa"]["total_area_ha"],
        report["arboles"]["n_trees"],
    )


if __name__ == "__main__":
    main()
