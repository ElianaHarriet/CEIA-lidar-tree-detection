"""Normalize LiDAR point heights above local ground surface (HU3).

Reads tiles from data/04_features/classified_tiles and computes Height Above Ground
using PDAL filters.hag_nn when enough ground points are present.
"""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path

import laspy
import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timestamps import pdal_las_header_opts

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

INPUT_DIR = Path("data/04_features/classified_tiles")
OUTPUT_DIR = Path("data/04_features/normalized_tiles")
PARAMS_PATH = Path("params.yaml")
OUTPUT_REPORT = Path("data/06_reporting/normalization_report.json")
BASELINE_REPORT_PATH = Path("data/06_reporting/ground_baseline_report.json")
CLASSIFY_SCRIPT = (
    Path(__file__).resolve().parents[1] / "02_classification" / "classify_ground_vegetation.py"
)

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"

_DEFAULTS = {
    "normalize_height": True,
    "hag_neighbors": 8,
    "ground_class": 2,
    "hag_min_warning_threshold": -2.5,
    "auto_detect_normalized_baseline": True,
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
        "normalize_height": bool(preprocess.get("normalize_height", _DEFAULTS["normalize_height"])),
        "hag_neighbors": int(preprocess.get("hag_neighbors", _DEFAULTS["hag_neighbors"])),
        "ground_class": int(classification.get("ground_class", _DEFAULTS["ground_class"])),
        "hag_min_warning_threshold": float(
            preprocess.get("hag_min_warning_threshold", _DEFAULTS["hag_min_warning_threshold"])
        ),
        "auto_detect_normalized_baseline": bool(
            preprocess.get(
                "auto_detect_normalized_baseline",
                _DEFAULTS["auto_detect_normalized_baseline"],
            )
        ),
        "autodetect_abs_hag_p95_max": float(
            preprocess.get(
                "autodetect_abs_hag_p95_max",
                _DEFAULTS["autodetect_abs_hag_p95_max"],
            )
        ),
        "autodetect_z_std_max": float(
            preprocess.get(
                "autodetect_z_std_max",
                _DEFAULTS["autodetect_z_std_max"],
            )
        ),
    }


def _should_force_normalization(baseline_report_path: Path = BASELINE_REPORT_PATH) -> bool:
    """Return True if baseline report shows any tile needs normalization (→ force PDAL for all tiles)."""
    if not baseline_report_path.exists():
        return False
    try:
        with baseline_report_path.open("r", encoding="utf-8") as f:
            report = json.load(f)
        tiles_needs_normalization = int(report.get("summary", {}).get("tiles_needs_normalization", 0))
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        logger.error("Invalid baseline report at %s: %s", baseline_report_path, exc)
        raise SystemExit(f"Invalid baseline report: {baseline_report_path}") from exc

    return tiles_needs_normalization > 0


def _detect_already_normalized(
    z_values: np.ndarray,
    classifications: np.ndarray,
    ground_class: int,
    params: dict,
) -> tuple[bool, dict]:
    """Detect if tile is already height-normalized, using only ground-class points.

    DT-01: Uses ONLY ground-class (typically class 2) points to compute percentiles,
    aligned with check_ground_baseline.analyze_tile_baseline().
    """
    z = np.asarray(z_values, dtype=np.float64)
    cls = np.asarray(classifications, dtype=np.uint8)

    if z.shape[0] != cls.shape[0]:
        raise ValueError(
            "z_values and classifications must have matching first-dimension lengths; "
            f"got shapes {z.shape} and {cls.shape}"
        )

    ground_mask = cls == int(ground_class)
    z_ground = z[ground_mask]
    n_ground = int(np.sum(ground_mask))

    if z_ground.size == 0:
        return False, {"abs_p95": None, "z_std": None, "n_ground": 0}

    abs_p95_raw = float(np.nanpercentile(np.abs(z_ground), 95))
    z_std_raw = float(np.nanstd(z_ground))

    metrics = {
        "abs_p95": abs_p95_raw if np.isfinite(abs_p95_raw) else None,
        "z_std": z_std_raw if np.isfinite(z_std_raw) else None,
        "n_ground": n_ground,
    }

    if metrics["abs_p95"] is None or metrics["z_std"] is None:
        return False, metrics

    detected = (
        metrics["abs_p95"] <= float(params["autodetect_abs_hag_p95_max"])
        and metrics["z_std"] <= float(params["autodetect_z_std_max"])
    )

    return detected, metrics


def _run_pdal_hag(input_path: Path, output_path: Path, hag_neighbors: int) -> None:
    pipeline = {
        "pipeline": [
            str(input_path),
            {"type": "filters.hag_nn", "count": int(hag_neighbors)},
            {
                "type": "writers.las",
                "filename": str(output_path),
                "compression": "laszip",
                "extra_dims": "all",
                **pdal_las_header_opts(),  # creation date/software fijos -> md5 estable
            },
        ]
    }

    command = ["pdal", "pipeline", "--stdin"]
    completed = subprocess.run(
        command,
        input=json.dumps(pipeline),
        text=True,
        capture_output=True,
        check=False,
    )

    if completed.returncode != 0:
        raise RuntimeError(completed.stderr.strip() or "PDAL pipeline failed")


def normalize_tile(input_path: Path, output_path: Path, params: dict) -> dict:
    tile_result = {
        "file": input_path.name,
        "status": STATUS_OK,
        "flags": [],
        "n_points": 0,
        "hag_min": None,
        "hag_max": None,
        "autodetect_abs_p95": None,
        "autodetect_z_std": None,
        "autodetect_n_ground": None,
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

    if not bool(params["normalize_height"]):
        tile_result["status"] = STATUS_OK
        tile_result["flags"].append("normalization_disabled")
        # Passthrough: copy input to output without HAG processing
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(input_path, output_path)
        return tile_result

    has_ground = bool(np.any(las.classification == int(params["ground_class"])))
    if not has_ground:
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("no_ground_points")
        if output_path.exists():
            output_path.unlink()
        return tile_result

    if bool(params.get("auto_detect_normalized_baseline", False)):
        detected, metrics = _detect_already_normalized(
            z_values=np.asarray(las.z, dtype=np.float64),
            classifications=np.asarray(las.classification),
            ground_class=int(params["ground_class"]),
            params=params,
        )
        tile_result["autodetect_abs_p95"] = metrics["abs_p95"]
        tile_result["autodetect_z_std"] = metrics["z_std"]
        tile_result["autodetect_n_ground"] = metrics.get("n_ground")
        if detected:
            tile_result["status"] = STATUS_OK
            tile_result["flags"].append("already_normalized_autodetected")
            logger.info(
                "%s: already_normalized_autodetected "
                "(ground_class=%s, abs_p95=%.3fm, z_std=%.3fm, n_ground=%d)",
                input_path.name,
                params["ground_class"],
                metrics["abs_p95"] or 0.0,
                metrics["z_std"] or 0.0,
                metrics.get("n_ground", 0),
            )
            output_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(input_path, output_path)
            return tile_result

    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        _run_pdal_hag(input_path, output_path, int(params["hag_neighbors"]))
    except Exception as exc:
        tile_result["status"] = STATUS_ERROR
        tile_result["flags"].append("pdal_failed")
        tile_result["flags"].append(str(exc))
        if output_path.exists():
            output_path.unlink()
        return tile_result

    with laspy.open(output_path) as f:
        normalized = f.read()

    try:
        hag = np.asarray(normalized.HeightAboveGround)
        if hag.size > 0:
            tile_result["hag_min"] = float(np.nanmin(hag))
            tile_result["hag_max"] = float(np.nanmax(hag))
    except Exception:
        tile_result["status"] = STATUS_ERROR
        tile_result["flags"].append("missing_hag_dimension")
        if output_path.exists():
            output_path.unlink()

    return tile_result


def build_report(tile_results: list[dict], params: dict) -> dict:
    hag_min_warning_threshold = float(params["hag_min_warning_threshold"])

    for r in tile_results:
        hag_min = r.get("hag_min")
        if (
            r.get("status") == STATUS_OK
            and hag_min is not None
            and float(hag_min) < hag_min_warning_threshold
        ):
            r["status"] = STATUS_WARNING
            r.setdefault("flags", []).append("hag_min_below_threshold")

    n_ok = sum(1 for r in tile_results if r["status"] == STATUS_OK)
    n_warning = sum(1 for r in tile_results if r["status"] == STATUS_WARNING)
    n_error = sum(1 for r in tile_results if r["status"] == STATUS_ERROR)

    if n_error > 0:
        overall = STATUS_ERROR
    elif n_warning > 0:
        overall = STATUS_WARNING
    else:
        overall = STATUS_OK

    total_points = int(sum(r.get("n_points", 0) for r in tile_results))
    tiles_with_hag = [r for r in tile_results if r.get("hag_min") is not None and r.get("hag_max") is not None]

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
            "total_points": total_points,
            "tiles_with_hag": len(tiles_with_hag),
            "tiles_without_ground": sum(1 for r in tile_results if "no_ground_points" in r.get("flags", [])),
            "tiles_autodetected_normalized": sum(
                1 for r in tile_results if "already_normalized_autodetected" in r.get("flags", [])
            ),
            "tiles_hag_below_threshold": sum(
                1 for r in tile_results if "hag_min_below_threshold" in r.get("flags", [])
            ),
            "hag_min_warning_threshold": hag_min_warning_threshold,
        },
        "per_tile": tile_results,
    }
    return report


def _ensure_classified_tiles() -> None:
    """Regenerate classified_tiles/ when it is missing (self-heal).

    cleanup_classified deletes these tiles after a full run, while
    classify_ground_veg stays "up to date" in DVC because its reports are
    deterministic — so a later re-run of this stage would otherwise die with
    "No input tiles found". Run the classify step first instead.
    """
    logger.warning(
        "classified_tiles/ is empty or missing → running classify_ground_vegetation.py first"
    )
    completed = subprocess.run([sys.executable, str(CLASSIFY_SCRIPT)], check=False)
    if completed.returncode != 0:
        raise RuntimeError(
            f"classify_ground_vegetation.py failed (exit code {completed.returncode}) "
            "while regenerating classified_tiles — see its output above"
        )


def main() -> None:
    params = load_params()

    if _should_force_normalization(BASELINE_REPORT_PATH):
        logger.info("Baseline report: some tiles need normalization → forcing PDAL for all tiles")
        params["auto_detect_normalized_baseline"] = False

    tile_paths = sorted(INPUT_DIR.glob("*.laz"))

    if not tile_paths:
        _ensure_classified_tiles()
        tile_paths = sorted(INPUT_DIR.glob("*.laz"))

    if not tile_paths:
        raise SystemExit(
            "No input tiles found in data/04_features/classified_tiles/ "
            "(even after running classify_ground_vegetation.py)"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)

    results = []
    for input_path in tile_paths:
        output_path = OUTPUT_DIR / input_path.name
        result = normalize_tile(input_path, output_path, params)
        results.append(result)

    report = build_report(results, params)

    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("Normalization finished. Overall=%s", report["status"]["overall"])
    if report["status"]["overall"] == STATUS_ERROR:
        sys.exit(1)


if __name__ == "__main__":
    main()
