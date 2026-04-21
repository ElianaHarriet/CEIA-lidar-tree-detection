"""
Classify ground / non-ground points in cleaned LiDAR tiles (HU2).

Sprint 3 classification scheme (provider-assigned, confirmed via audit):
  - Class 0 = unclassified  → non-ground / vegetation
  - Class 2 = ground        → suelo
  - Class 7 = low point     → noise, excluded from output

Reads tiles from data/03_interim/cleaned_tiles/, validates per-tile class
distribution, removes class-7 noise points, and writes the result to
data/04_features/classified_tiles/.

Produces a consolidated report at data/06_reporting/classification_report.json
with per-tile stats and the documented classification decision.
"""

import json
import logging
import sys
from pathlib import Path

import laspy
import numpy as np
import yaml

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)


def _cleanup_enabled(params_path: Path = Path("params.yaml")) -> bool:
    if not params_path.exists():
        return False
    with params_path.open() as f:
        raw = yaml.safe_load(f) or {}
    return bool(raw.get("pipeline", {}).get("cleanup_intermediate", False))


def _delete_laz(directory: Path) -> None:
    deleted = 0
    for p in directory.glob("*.laz"):
        try:
            p.unlink()
            deleted += 1
        except OSError as exc:
            logger.warning("Cleanup: failed to delete %s: %s", p, exc)
    logger.info("Cleanup: deleted %d LAZ tile(s) from %s", deleted, directory)

# Paths (run from forest_lidar_pipeline/)
INPUT_DIR = Path("data/03_interim/cleaned_tiles")
OUTPUT_DIR = Path("data/04_features/classified_tiles")
PARAMS_PATH = Path("params.yaml")
OUTPUT_REPORT = Path("data/06_reporting/classification_report.json")

# ASPRS class codes used in this dataset
_GROUND_CLASS = 2
_NOISE_CLASS = 7
_NON_GROUND_CLASS = 0

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"

_DEFAULTS = {
    "ground_class": _GROUND_CLASS,
    "noise_class": _NOISE_CLASS,
    "min_ground_fraction": 0.05,
    "expected_classes": [0, 2, 7],
}


# ---------------------------------------------------------------------------
# Params loading
# ---------------------------------------------------------------------------

def load_params(params_path: Path = PARAMS_PATH) -> dict:
    """Load classification params from params.yaml; fall back to defaults."""
    if params_path.exists():
        with open(params_path) as f:
            raw = yaml.safe_load(f) or {}
        cfg = raw.get("classification", {})
        return {
            "ground_class": int(cfg.get("ground_class", _DEFAULTS["ground_class"])),
            "noise_class": int(cfg.get("noise_class", _DEFAULTS["noise_class"])),
            "min_ground_fraction": float(
                cfg.get("min_ground_fraction", _DEFAULTS["min_ground_fraction"])
            ),
            "expected_classes": [
                int(c) for c in cfg.get("expected_classes", _DEFAULTS["expected_classes"])
            ],
        }
    return dict(_DEFAULTS)


# ---------------------------------------------------------------------------
# Per-tile processing
# ---------------------------------------------------------------------------

def classify_tile(input_path: Path, output_path: Path, params: dict) -> dict:
    """
    Validate and filter a single cleaned tile.

    Steps:
      1. Read the full tile.
      2. Count class distribution, flag anomalies (low ground fraction,
         unexpected class codes).
      3. Remove noise points (class 7 by default).
      4. Write the filtered tile to output_path.

    Returns a per-tile summary dict consumed by build_report().
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    ground_class = params["ground_class"]
    noise_class = params["noise_class"]
    min_ground_frac = params["min_ground_fraction"]
    expected_classes = set(params["expected_classes"])

    with laspy.open(input_path) as reader:
        las = reader.read()

    cls = np.asarray(las.classification)
    total_in = len(cls)

    if total_in == 0:
        if output_path.exists():
            output_path.unlink()
        return {
            "file": input_path.name,
            "status": STATUS_ERROR,
            "flags": ["empty_tile"],
            "class_counts": {},
            "n_points_in": 0,
            "n_points_out": 0,
            "n_ground": 0,
            "n_non_ground": 0,
            "n_noise": 0,
            "ground_fraction": 0.0,
        }

    unique, counts = np.unique(cls, return_counts=True)
    class_counts = {int(k): int(v) for k, v in zip(unique, counts)}

    n_ground = int(class_counts.get(ground_class, 0))
    n_noise = int(class_counts.get(noise_class, 0))
    n_non_ground = total_in - n_ground - n_noise

    ground_fraction = n_ground / total_in

    present_classes = set(class_counts.keys())
    unexpected = sorted(present_classes - expected_classes)

    flags: list[str] = []
    if ground_fraction < min_ground_frac:
        flags.append("low_ground_fraction")
    if unexpected:
        flags.append(f"unexpected_classes:{unexpected}")

    # Keep everything except noise
    keep_mask = cls != noise_class
    filtered = las[keep_mask]

    with laspy.open(output_path, mode="w", header=las.header) as writer:
        writer.write_points(filtered.points)

    return {
        "file": input_path.name,
        "status": STATUS_WARNING if flags else STATUS_OK,
        "flags": flags,
        "class_counts": class_counts,
        "n_points_in": total_in,
        "n_points_out": int(keep_mask.sum()),
        "n_ground": n_ground,
        "n_non_ground": n_non_ground,
        "n_noise": n_noise,
        "ground_fraction": round(ground_fraction, 4),
    }


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def build_report(tile_results: list[dict], params: dict) -> dict:
    """Consolidate per-tile results into the final classification report."""
    total = len(tile_results)
    ok = sum(1 for r in tile_results if r["status"] == STATUS_OK)
    warn = sum(1 for r in tile_results if r["status"] == STATUS_WARNING)
    err = sum(1 for r in tile_results if r["status"] == STATUS_ERROR)

    pts_in = sum(r.get("n_points_in", 0) for r in tile_results)
    pts_out = sum(r.get("n_points_out", 0) for r in tile_results)
    total_ground = sum(r.get("n_ground", 0) for r in tile_results)
    total_non_ground = sum(r.get("n_non_ground", 0) for r in tile_results)
    total_noise = sum(r.get("n_noise", 0) for r in tile_results)

    if err > 0:
        overall = STATUS_ERROR
    elif warn > 0:
        overall = STATUS_WARNING
    else:
        overall = STATUS_OK

    return {
        "status": {
            "overall": overall,
            "tiles": {"total": total, "ok": ok, "warning": warn, "error": err},
        },
        "summary": {
            "total_points_in": pts_in,
            "total_points_out": pts_out,
            "total_ground": total_ground,
            "total_non_ground": total_non_ground,
            "total_noise_removed": total_noise,
            "ground_fraction_overall": (
                round(total_ground / pts_in, 4) if pts_in > 0 else 0.0
            ),
        },
        "classification_scheme": {
            "ground_class": params["ground_class"],
            "noise_class": params["noise_class"],
            "non_ground_class": _NON_GROUND_CLASS,
            "reported_non_ground_definition": (
                "All non-noise input points that are not ground."
            ),
            "source": "provider_assigned",
            "note": (
                "Classification provided by INTA/provider. "
                "Class 2=ground, class 0=unclassified/non-ground (vegetation for forest data), "
                "class 7=low-point noise (excluded from output). "
                "Reported non-ground totals/counts are defined as all non-noise, non-ground "
                "input points, so unexpected classes are included in those totals if present. "
                "Reclassification may be revisited in future sprints if needed."
            ),
        },
        "per_tile": tile_results,
    }


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------

def main() -> None:
    params = load_params()

    tiles = sorted(INPUT_DIR.glob("*.laz"))
    if not tiles:
        logger.error("No .laz tiles found in %s", INPUT_DIR)
        sys.exit(1)

    logger.info("Classifying %d tile(s) from %s", len(tiles), INPUT_DIR)

    results = []
    for tile_path in tiles:
        out_path = OUTPUT_DIR / tile_path.name
        logger.info("  %s", tile_path.name)
        try:
            result = classify_tile(tile_path, out_path, params)
            results.append(result)
            logger.info(
                "    status=%-7s  ground=%.1f%%  noise_removed=%d",
                result["status"],
                result.get("ground_fraction", 0.0) * 100,
                result.get("n_noise", 0),
            )
        except Exception as exc:
            logger.error("Failed on %s: %s", tile_path.name, exc)
            raise

    report = build_report(results, params)

    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_REPORT, "w") as f:
        json.dump(report, f, indent=2)

    logger.info(
        "Done. %d OK / %d WARNING / %d ERROR. Report: %s",
        report["status"]["tiles"]["ok"],
        report["status"]["tiles"]["warning"],
        report["status"]["tiles"]["error"],
        OUTPUT_REPORT,
    )

    overall_status = report["status"]["overall"]
    if overall_status == STATUS_WARNING:
        logger.warning("Classification completed with warnings.")
    elif overall_status == STATUS_ERROR:
        logger.error("Classification completed with errors.")
        sys.exit(1)

    if _cleanup_enabled():
        _delete_laz(INPUT_DIR)


if __name__ == "__main__":
    main()
