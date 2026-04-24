"""Audit ground Z baseline per tile to support normalization decision (HU2).

Reads classified tiles from data/04_features/classified_tiles/, extracts ground
points (ASPRS class 2 by default), computes Z percentile statistics, and records
the decision ('already_normalized' vs 'needs_normalization') in a reproducible
JSON report.

This report feeds as sentinel into normalize_heights.py so that the decision
to apply HAG normalization is always backed by auditable evidence rather than
a fixed assumption.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import laspy
import numpy as np
import yaml

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

INPUT_DIR = Path("data/04_features/classified_tiles")
PARAMS_PATH = Path("params.yaml")
OUTPUT_REPORT = Path("data/06_reporting/ground_baseline_report.json")

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"

_DEFAULTS = {
    "ground_class": 2,
    "autodetect_abs_hag_p95_max": 1.5,
    "autodetect_z_std_max": 2.0,
}


def load_params(params_path: Path = PARAMS_PATH) -> dict:
    if not params_path.exists():
        return dict(_DEFAULTS)

    with params_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    preprocess = raw.get("preprocess", {})
    classification = raw.get("classification", {})

    return {
        "ground_class": int(classification.get("ground_class", _DEFAULTS["ground_class"])),
        "autodetect_abs_hag_p95_max": float(
            preprocess.get("autodetect_abs_hag_p95_max", _DEFAULTS["autodetect_abs_hag_p95_max"])
        ),
        "autodetect_z_std_max": float(
            preprocess.get("autodetect_z_std_max", _DEFAULTS["autodetect_z_std_max"])
        ),
    }


def analyze_tile_baseline(input_path: Path, params: dict) -> dict:
    """Compute ground Z statistics for a single tile and return the baseline result."""
    tile_result: dict = {
        "file": input_path.name,
        "status": STATUS_OK,
        "flags": [],
        "n_points_total": 0,
        "n_ground": 0,
        "ground_fraction": 0.0,
        "z_median": None,
        "z_std": None,
        "z_p5": None,
        "z_p50": None,
        "z_p95": None,
        "z_p99": None,
        "abs_z_p95": None,
        "decision": "no_ground_points",
        "justification": None,
    }

    with laspy.open(input_path) as f:
        las = f.read()

    n_total = len(las.points)
    tile_result["n_points_total"] = int(n_total)

    if n_total == 0:
        tile_result["status"] = STATUS_ERROR
        tile_result["flags"].append("empty_tile")
        tile_result["decision"] = "empty_tile"
        tile_result["justification"] = "tile has 0 points"
        return tile_result

    ground_class = int(params["ground_class"])
    ground_mask = np.asarray(las.classification) == ground_class
    n_ground = int(np.sum(ground_mask))
    tile_result["n_ground"] = n_ground
    tile_result["ground_fraction"] = float(n_ground / n_total)

    if n_ground == 0:
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("no_ground_points")
        tile_result["decision"] = "no_ground_points"
        tile_result["justification"] = "no ground-class points found in tile"
        return tile_result

    z_ground = np.asarray(las.z, dtype=np.float64)[ground_mask]

    z_median = float(np.nanmedian(z_ground))
    z_std = float(np.nanstd(z_ground))
    z_p5 = float(np.nanpercentile(z_ground, 5))
    z_p50 = float(np.nanpercentile(z_ground, 50))
    z_p95 = float(np.nanpercentile(z_ground, 95))
    z_p99 = float(np.nanpercentile(z_ground, 99))
    abs_z_p95 = float(np.nanpercentile(np.abs(z_ground), 95))

    tile_result["z_median"] = z_median if np.isfinite(z_median) else None
    tile_result["z_std"] = z_std if np.isfinite(z_std) else None
    tile_result["z_p5"] = z_p5 if np.isfinite(z_p5) else None
    tile_result["z_p50"] = z_p50 if np.isfinite(z_p50) else None
    tile_result["z_p95"] = z_p95 if np.isfinite(z_p95) else None
    tile_result["z_p99"] = z_p99 if np.isfinite(z_p99) else None
    tile_result["abs_z_p95"] = abs_z_p95 if np.isfinite(abs_z_p95) else None

    abs_p95_max = float(params["autodetect_abs_hag_p95_max"])
    z_std_max = float(params["autodetect_z_std_max"])

    if (
        tile_result["abs_z_p95"] is not None
        and tile_result["z_std"] is not None
        and tile_result["abs_z_p95"] <= abs_p95_max
        and tile_result["z_std"] <= z_std_max
    ):
        tile_result["decision"] = "already_normalized"
        tile_result["justification"] = (
            f"abs_z_p95={tile_result['abs_z_p95']:.3f} \u2264 {abs_p95_max:.3f}"
            f" AND z_std={tile_result['z_std']:.3f} \u2264 {z_std_max:.3f}"
        )
    else:
        tile_result["decision"] = "needs_normalization"
        reasons = []
        if tile_result["abs_z_p95"] is None:
            reasons.append("abs_z_p95 is null/non-finite")
        elif tile_result["abs_z_p95"] > abs_p95_max:
            reasons.append(f"abs_z_p95={tile_result['abs_z_p95']:.3f} > {abs_p95_max:.3f}")
        if tile_result["z_std"] is None:
            reasons.append("z_std is null/non-finite")
        elif tile_result["z_std"] > z_std_max:
            reasons.append(f"z_std={tile_result['z_std']:.3f} > {z_std_max:.3f}")
        tile_result["justification"] = "; ".join(reasons) if reasons else "threshold conditions not met"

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

    total_points = int(sum(r.get("n_points_total", 0) for r in tile_results))
    total_ground = int(sum(r.get("n_ground", 0) for r in tile_results))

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
            "total_points": total_points,
            "total_ground_points": total_ground,
            "tiles_already_normalized": sum(
                1 for r in tile_results if r.get("decision") == "already_normalized"
            ),
            "tiles_needs_normalization": sum(
                1 for r in tile_results if r.get("decision") == "needs_normalization"
            ),
            "tiles_no_ground": sum(
                1 for r in tile_results if r.get("decision") == "no_ground_points"
            ),
            "abs_hag_p95_threshold": float(params["autodetect_abs_hag_p95_max"]),
            "z_std_threshold": float(params["autodetect_z_std_max"]),
        },
        "per_tile": tile_results,
    }


def main() -> None:
    params = load_params()

    tiles = sorted(INPUT_DIR.glob("*.laz"))
    if not tiles:
        logger.error("No .laz tiles found in %s", INPUT_DIR)
        sys.exit(1)

    logger.info("Analyzing ground baseline for %d tiles in %s", len(tiles), INPUT_DIR)

    results = []
    for tile_path in tiles:
        logger.info("  %s", tile_path.name)
        result = analyze_tile_baseline(tile_path, params)
        results.append(result)
        logger.info(
            "    → status=%s decision=%s n_ground=%d",
            result["status"],
            result.get("decision"),
            result.get("n_ground", 0),
        )

    report = build_report(results, params)

    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    s = report["status"]
    logger.info(
        "Done. %d OK / %d WARNING / %d ERROR — Report: %s",
        s["tiles"]["ok"],
        s["tiles"]["warning"],
        s["tiles"]["error"],
        OUTPUT_REPORT,
    )

    if report["status"]["overall"] == STATUS_ERROR:
        sys.exit(1)


if __name__ == "__main__":
    main()
