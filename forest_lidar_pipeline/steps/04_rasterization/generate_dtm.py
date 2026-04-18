"""Generate DTM rasters from classified LiDAR tiles using TIN interpolation."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import laspy
import numpy as np
import rasterio
import yaml
from rasterio.transform import from_origin
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import QhullError

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

INPUT_DIR = Path("data/04_features/classified_tiles")
OUTPUT_DIR = Path("data/04_features/dtm")
PARAMS_PATH = Path("params.yaml")
OUTPUT_REPORT = Path("data/06_reporting/dtm_report.json")

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"

_DEFAULTS = {
    "resolution_m": 2.0,
    "interpolation_method": "tin",
    "crs": "EPSG:5346",
    "nodata_value": -9999.0,
    "ground_class": 2,
    "min_ground_points_per_tile": 10,
    "min_coverage_warning_pct": 50.0,
}


def load_params(params_path: Path = PARAMS_PATH) -> dict:
    if not params_path.exists():
        return dict(_DEFAULTS)

    with params_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    rasterization = raw.get("rasterization", {})
    classification = raw.get("classification", {})

    return {
        "resolution_m": float(rasterization.get("resolution_m", _DEFAULTS["resolution_m"])),
        "interpolation_method": str(
            rasterization.get("interpolation_method", _DEFAULTS["interpolation_method"])
        ).lower(),
        "crs": str(rasterization.get("crs", _DEFAULTS["crs"])),
        "nodata_value": float(rasterization.get("nodata_value", _DEFAULTS["nodata_value"])),
        "ground_class": int(classification.get("ground_class", _DEFAULTS["ground_class"])),
        "min_ground_points_per_tile": int(
            rasterization.get("min_ground_points_per_tile", _DEFAULTS["min_ground_points_per_tile"])
        ),
        "min_coverage_warning_pct": float(
            rasterization.get("min_coverage_warning_pct", _DEFAULTS["min_coverage_warning_pct"])
        ),
    }


def _build_grid(x: np.ndarray, y: np.ndarray, resolution: float):
    minx = float(np.min(x))
    maxx = float(np.max(x))
    miny = float(np.min(y))
    maxy = float(np.max(y))

    if np.isclose(maxx, minx):
        maxx = minx + resolution
    if np.isclose(maxy, miny):
        maxy = miny + resolution

    width = max(1, int(np.ceil((maxx - minx) / resolution)))
    height = max(1, int(np.ceil((maxy - miny) / resolution)))

    transform = from_origin(minx, maxy, resolution, resolution)

    x_centers = minx + (np.arange(width) + 0.5) * resolution
    y_centers = maxy - (np.arange(height) + 0.5) * resolution
    xx, yy = np.meshgrid(x_centers, y_centers)
    return xx, yy, transform


def _interpolate_tin(x: np.ndarray, y: np.ndarray, z: np.ndarray, xx: np.ndarray, yy: np.ndarray) -> np.ndarray:
    points_xy = np.column_stack([x, y])
    interpolator = LinearNDInterpolator(points_xy, z, fill_value=np.nan)
    return interpolator(xx, yy)


def _write_geotiff(path: Path, grid: np.ndarray, transform, crs: str, nodata_value: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=grid.shape[0],
        width=grid.shape[1],
        count=1,
        dtype="float32",
        crs=crs,
        transform=transform,
        nodata=float(nodata_value),
        compress="deflate",
    ) as dst:
        dst.write(grid.astype(np.float32), 1)


def generate_dtm_tile(input_path: Path, output_path: Path, params: dict) -> dict:
    tile_result = {
        "file": input_path.name,
        "status": STATUS_OK,
        "flags": [],
        "n_points": 0,
        "n_ground": 0,
        "dtm_min": None,
        "dtm_max": None,
        "coverage_pct": 0.0,
    }

    with laspy.open(input_path) as f:
        las = f.read()

    n_points = len(las.points)
    tile_result["n_points"] = int(n_points)

    if n_points == 0:
        tile_result["status"] = STATUS_ERROR
        tile_result["flags"].append("empty_tile")
        if output_path.exists():
            output_path.unlink()
        return tile_result

    ground_mask = las.classification == int(params["ground_class"])
    n_ground = int(np.sum(ground_mask))
    tile_result["n_ground"] = n_ground

    if n_ground == 0:
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("no_ground_points")
        if output_path.exists():
            output_path.unlink()
        return tile_result

    if n_ground < int(params["min_ground_points_per_tile"]):
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("sparse_ground_points")

    x = np.asarray(las.x[ground_mask], dtype=np.float64)
    y = np.asarray(las.y[ground_mask], dtype=np.float64)
    z = np.asarray(las.z[ground_mask], dtype=np.float64)

    if n_ground < 3 or np.unique(x).size < 2 or np.unique(y).size < 2:
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("insufficient_ground_geometry")
        if output_path.exists():
            output_path.unlink()
        return tile_result

    try:
        xx, yy, transform = _build_grid(x, y, float(params["resolution_m"]))
        grid = _interpolate_tin(x, y, z, xx, yy)
    except QhullError:
        tile_result["status"] = STATUS_ERROR
        tile_result["flags"].append("tin_failed")
        if output_path.exists():
            output_path.unlink()
        return tile_result
    except Exception as exc:
        tile_result["status"] = STATUS_ERROR
        tile_result["flags"].append("tin_failed")
        tile_result["flags"].append(str(exc))
        if output_path.exists():
            output_path.unlink()
        return tile_result

    valid_mask = np.isfinite(grid)
    if np.any(valid_mask):
        tile_result["dtm_min"] = float(np.nanmin(grid))
        tile_result["dtm_max"] = float(np.nanmax(grid))

    coverage_pct = float(np.sum(valid_mask) / valid_mask.size * 100.0)
    tile_result["coverage_pct"] = coverage_pct

    if tile_result["dtm_min"] is None:
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("no_valid_dtm_cells")
        if output_path.exists():
            output_path.unlink()
        return tile_result

    if coverage_pct < float(params["min_coverage_warning_pct"]):
        if tile_result["status"] == STATUS_OK:
            tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("low_raster_coverage")

    nodata_value = float(params["nodata_value"])
    out_grid = np.where(valid_mask, grid, nodata_value)

    try:
        _write_geotiff(output_path, out_grid, transform, str(params["crs"]), nodata_value)
    except Exception as exc:
        tile_result["status"] = STATUS_ERROR
        tile_result["flags"].append("write_failed")
        tile_result["flags"].append(str(exc))
        if output_path.exists():
            output_path.unlink()

    return tile_result


def build_report(tile_results: list[dict], params: dict) -> dict:
    n_ok = sum(1 for r in tile_results if r["status"] == STATUS_OK)
    n_warning = sum(1 for r in tile_results if r["status"] == STATUS_WARNING)
    n_error = sum(1 for r in tile_results if r["status"] == STATUS_ERROR)

    if n_error > 0:
        overall = STATUS_ERROR
    elif n_warning > 0:
        overall = STATUS_WARNING
    else:
        overall = STATUS_OK

    report = {
        "status": {
            "overall": overall,
            "tiles": {
                "total": len(tile_results),
                "ok": n_ok,
                "warning": n_warning,
                "error": n_error,
            },
        },
        "summary": {
            "total_points": int(sum(r.get("n_points", 0) for r in tile_results)),
            "total_ground_points": int(sum(r.get("n_ground", 0) for r in tile_results)),
            "tiles_with_dtm": sum(1 for r in tile_results if r.get("dtm_min") is not None),
            "tiles_without_ground": sum(1 for r in tile_results if "no_ground_points" in r.get("flags", [])),
            "tiles_sparse_ground": sum(1 for r in tile_results if "sparse_ground_points" in r.get("flags", [])),
            "resolution_m": float(params["resolution_m"]),
            "interpolation_method": str(params["interpolation_method"]),
            "min_coverage_warning_pct": float(params["min_coverage_warning_pct"]),
        },
        "per_tile": tile_results,
    }
    return report


def main() -> None:
    params = load_params()
    tile_paths = sorted(INPUT_DIR.glob("*.laz"))

    if not tile_paths:
        raise SystemExit("No input tiles found in data/04_features/classified_tiles/")

    if str(params["interpolation_method"]).lower() != "tin":
        raise SystemExit("Only interpolation_method='tin' is currently supported")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)

    results = []
    for input_path in tile_paths:
        output_name = f"{input_path.stem}_dtm.tif"
        output_path = OUTPUT_DIR / output_name
        results.append(generate_dtm_tile(input_path, output_path, params))

    report = build_report(results, params)

    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("DTM generation finished. Overall=%s", report["status"]["overall"])
    if report["status"]["overall"] == STATUS_ERROR:
        sys.exit(1)


if __name__ == "__main__":
    main()
