"""Generate DSM rasters from classified LiDAR tiles using max-Z binning + TIN gap-fill."""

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
OUTPUT_DIR = Path("data/04_features/dsm")
PARAMS_PATH = Path("params.yaml")
OUTPUT_REPORT = Path("data/06_reporting/dsm_report.json")

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"

_DEFAULTS = {
    "resolution_m": 2.0,
    "crs": "EPSG:5346",
    "nodata_value": -9999.0,
    "dsm_gap_fill": True,
    "dsm_min_points_per_tile": 10,
    "min_coverage_warning_pct": 50.0,
}


def load_params(params_path: Path = PARAMS_PATH) -> dict:
    if not params_path.exists():
        return dict(_DEFAULTS)

    with params_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    rast = raw.get("rasterization", {})

    return {
        "resolution_m": float(rast.get("resolution_m", _DEFAULTS["resolution_m"])),
        "crs": str(rast.get("crs", _DEFAULTS["crs"])),
        "nodata_value": float(rast.get("nodata_value", _DEFAULTS["nodata_value"])),
        "dsm_gap_fill": bool(rast.get("dsm_gap_fill", _DEFAULTS["dsm_gap_fill"])),
        "dsm_min_points_per_tile": int(
            rast.get("dsm_min_points_per_tile", _DEFAULTS["dsm_min_points_per_tile"])
        ),
        "min_coverage_warning_pct": float(
            rast.get("min_coverage_warning_pct", _DEFAULTS["min_coverage_warning_pct"])
        ),
    }


def _build_grid(x: np.ndarray, y: np.ndarray, resolution: float):
    minx, maxx = float(np.min(x)), float(np.max(x))
    miny, maxy = float(np.min(y)), float(np.max(y))

    if np.isclose(maxx, minx):
        maxx = minx + resolution
    if np.isclose(maxy, miny):
        maxy = miny + resolution

    width = max(1, int(np.ceil((maxx - minx) / resolution)))
    height = max(1, int(np.ceil((maxy - miny) / resolution)))
    transform = from_origin(minx, maxy, resolution, resolution)

    return minx, maxy, width, height, transform


def _max_z_binning(
    x: np.ndarray, y: np.ndarray, z: np.ndarray,
    minx: float, maxy: float, width: int, height: int, resolution: float,
) -> np.ndarray:
    col = np.clip(((x - minx) / resolution).astype(int), 0, width - 1)
    row = np.clip(((maxy - y) / resolution).astype(int), 0, height - 1)

    grid = np.full((height, width), np.nan, dtype=np.float64)
    flat_idx = row * width + col

    for i in range(len(z)):
        idx = flat_idx[i]
        if np.isnan(grid.flat[idx]) or z[i] > grid.flat[idx]:
            grid.flat[idx] = z[i]

    return grid


def _gap_fill_tin(grid: np.ndarray, minx: float, maxy: float, resolution: float) -> np.ndarray:
    valid = np.isfinite(grid)
    if valid.all() or not np.any(valid):
        return grid

    rows_v, cols_v = np.where(valid)
    x_v = minx + (cols_v + 0.5) * resolution
    y_v = maxy - (rows_v + 0.5) * resolution
    z_v = grid[valid]

    if np.unique(x_v).size < 2 or np.unique(y_v).size < 2:
        return grid

    rows_nan, cols_nan = np.where(~valid)
    if len(rows_nan) == 0:
        return grid

    x_nan = minx + (cols_nan + 0.5) * resolution
    y_nan = maxy - (rows_nan + 0.5) * resolution

    try:
        interp = LinearNDInterpolator(np.column_stack([x_v, y_v]), z_v, fill_value=np.nan)
        filled = interp(x_nan, y_nan)
        result = grid.copy()
        result[~valid] = filled
        return result
    except QhullError:
        return grid


def _write_geotiff(path: Path, grid: np.ndarray, transform, crs: str, nodata_value: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path, "w", driver="GTiff",
        height=grid.shape[0], width=grid.shape[1], count=1,
        dtype="float32", crs=crs, transform=transform,
        nodata=float(nodata_value), compress="deflate",
    ) as dst:
        dst.write(grid.astype(np.float32), 1)


def generate_dsm_tile(input_path: Path, output_path: Path, params: dict) -> dict:
    tile_result = {
        "file": input_path.name,
        "status": STATUS_OK,
        "flags": [],
        "n_points": 0,
        "dsm_min": None,
        "dsm_max": None,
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

    if n_points < int(params["dsm_min_points_per_tile"]):
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("sparse_points")

    x = np.asarray(las.x, dtype=np.float64)
    y = np.asarray(las.y, dtype=np.float64)
    z = np.asarray(las.z, dtype=np.float64)

    if np.unique(x).size < 2 or np.unique(y).size < 2:
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("insufficient_geometry")
        if output_path.exists():
            output_path.unlink()
        return tile_result

    resolution = float(params["resolution_m"])
    minx, maxy, width, height, transform = _build_grid(x, y, resolution)

    grid = _max_z_binning(x, y, z, minx, maxy, width, height, resolution)

    if params.get("dsm_gap_fill", True):
        grid = _gap_fill_tin(grid, minx, maxy, resolution)

    valid_mask = np.isfinite(grid)
    if np.any(valid_mask):
        tile_result["dsm_min"] = float(np.nanmin(grid))
        tile_result["dsm_max"] = float(np.nanmax(grid))

    coverage_pct = float(np.sum(valid_mask) / valid_mask.size * 100.0)
    tile_result["coverage_pct"] = coverage_pct

    if tile_result["dsm_min"] is None:
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("no_valid_dsm_cells")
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

    return {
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
            "tiles_with_dsm": sum(1 for r in tile_results if r.get("dsm_min") is not None),
            "tiles_empty": sum(1 for r in tile_results if "empty_tile" in r.get("flags", [])),
            "tiles_sparse": sum(1 for r in tile_results if "sparse_points" in r.get("flags", [])),
            "resolution_m": float(params["resolution_m"]),
            "gap_fill": bool(params.get("dsm_gap_fill", True)),
            "min_coverage_warning_pct": float(params["min_coverage_warning_pct"]),
        },
        "per_tile": tile_results,
    }


def main() -> None:
    params = load_params()
    tile_paths = sorted(INPUT_DIR.glob("*.laz"))

    if not tile_paths:
        raise SystemExit("No input tiles found in data/04_features/classified_tiles/")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)

    results = []
    for input_path in tile_paths:
        output_name = f"{input_path.stem}_dsm.tif"
        output_path = OUTPUT_DIR / output_name
        results.append(generate_dsm_tile(input_path, output_path, params))

    report = build_report(results, params)

    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("DSM generation finished. Overall=%s", report["status"]["overall"])
    if report["status"]["overall"] == STATUS_ERROR:
        sys.exit(1)


if __name__ == "__main__":
    main()
