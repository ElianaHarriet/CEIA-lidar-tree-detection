"""
Per-crown LiDAR consistency checks for tree detection pipeline.

Loads Copa.shp (crown polygons) and Arboles.shp (tree attributes) from
data/02_external/, reads cleaned tiles from data/03_interim/cleaned_tiles/,
and produces a detailed consistency report at
data/06_reporting/consistency_report.json.

Checks performed:
  1. ID reconciliation — Copa.Arbol IDs must match Arboles.Arbol IDs.
  2. Empty crowns — crowns with 0 LiDAR points inside are labelled ERROR.
  3. Low density — crowns below min_density_per_crown pts/m² are WARNING.

Note: The field 'Altura' in Arboles.shp is trunk/fuste height (confirmed by
Martín Mosciaro, INTA, 14/04/2026) — NOT total tree height. LiDAR relative
height (z_p95 - z_p05) is reported as informational data but NOT used for
validation flags.
"""

import json
import logging
import sys
from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
import yaml
from shapely import contains_xy
from shapely.strtree import STRtree

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

# Paths (run from forest_lidar_pipeline/)
COPA_PATH = Path("data/02_external/Copa/Copa.shp")
ARBOLES_PATH = Path("data/02_external/Arboles/Arboles.shp")
TILES_DIR = Path("data/03_interim/cleaned_tiles")
PARAMS_PATH = Path("params.yaml")
OUTPUT_PATH = Path("data/06_reporting/consistency_report.json")

# Default thresholds (overridable via params.yaml)
DEFAULT_MIN_POINTS = 50
DEFAULT_MIN_DENSITY = 10.0  # pts/m²
DEFAULT_MAX_HEIGHT_DIFF = 2.0  # metres

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"


# ---------------------------------------------------------------------------
# Params loading
# ---------------------------------------------------------------------------

def load_thresholds(params_path: Path = PARAMS_PATH) -> dict:
    """Read consistency thresholds from params.yaml; fall back to defaults."""
    if params_path.exists():
        with open(params_path) as f:
            raw = yaml.safe_load(f)
        cfg = raw.get("consistency", {})
        return {
            "min_points_per_crown": int(cfg.get("min_points_per_crown", DEFAULT_MIN_POINTS)),
            "min_density_per_crown": float(cfg.get("min_density_per_crown", DEFAULT_MIN_DENSITY)),
            "max_height_diff": float(cfg.get("max_height_diff", DEFAULT_MAX_HEIGHT_DIFF)),
        }
    return {
        "min_points_per_crown": DEFAULT_MIN_POINTS,
        "min_density_per_crown": DEFAULT_MIN_DENSITY,
        "max_height_diff": DEFAULT_MAX_HEIGHT_DIFF,
    }


COPA_ID_COL = "id"       # ID column in Copa.shp (falls back to 'Arbol' if absent)
ARBOLES_ID_COL = "Arbol"  # ID column in Arboles.shp


def _copa_id_col(copa: gpd.GeoDataFrame) -> str:
    """Return the ID column name for copa, preferring 'Arbol', falling back to 'id'."""
    if ARBOLES_ID_COL in copa.columns:
        return ARBOLES_ID_COL
    if COPA_ID_COL in copa.columns:
        return COPA_ID_COL
    raise ValueError(f"Copa GeoDataFrame has neither '{ARBOLES_ID_COL}' nor '{COPA_ID_COL}' column")


def _status_from_flags(flags: list[str]) -> str:
    """Map per-crown flags to a single status value."""
    if "empty_crown" in flags:
        return STATUS_ERROR
    if flags:
        return STATUS_WARNING
    return STATUS_OK


# ---------------------------------------------------------------------------
# Check 1: ID reconciliation
# ---------------------------------------------------------------------------

def reconcile_ids(copa: gpd.GeoDataFrame, arboles: gpd.GeoDataFrame) -> dict:
    """Compare Arbol IDs between Copa and Arboles shapefiles.

    Returns a dict with keys:
      - matched: count of shared IDs
            - copa_only_ids: IDs present in Copa but not Arboles
            - arboles_only_ids: IDs present in Arboles but not Copa
    """
    copa_ids = set(copa[_copa_id_col(copa)].astype(str))
    arbol_ids = set(arboles[ARBOLES_ID_COL].astype(str))
    return {
        "matched": len(copa_ids & arbol_ids),
                "copa_only_ids": sorted(copa_ids - arbol_ids),
                "arboles_only_ids": sorted(arbol_ids - copa_ids),
    }


# ---------------------------------------------------------------------------
# Check 2-4: Per-crown point stats from tiles
# ---------------------------------------------------------------------------

def _accumulate_crown_points(
    copa: gpd.GeoDataFrame, tiles_dir: Path, chunk_size: int = 500_000
) -> dict[int, dict]:
    """Iterate cleaned tiles and accumulate per-crown LiDAR statistics.

    For each crown polygon, returns:
      n_points, z_vals (list of sampled Z), area_m2
    """
    geoms = list(copa.geometry)
    tree = STRtree(geoms)

    # Key: crown integer index in copa
    crown_data: dict[int, dict] = {
        i: {"n": 0, "z_vals": []} for i in range(len(copa))
    }

    tile_files = sorted(tiles_dir.glob("*.laz")) + sorted(tiles_dir.glob("*.las"))
    logger.info("Scanning %d tile(s) for point-in-polygon checks", len(tile_files))

    for tile_path in tile_files:
        with laspy.open(tile_path) as reader:
            for chunk in reader.chunk_iterator(chunk_size):
                xs = np.asarray(chunk.x, dtype=np.float64)
                ys = np.asarray(chunk.y, dtype=np.float64)
                zs = np.asarray(chunk.z, dtype=np.float64)

                # Candidate crowns overlapping this chunk's bounding box
                from shapely.geometry import box as shapely_box
                chunk_bbox = shapely_box(
                    float(xs.min()), float(ys.min()),
                    float(xs.max()), float(ys.max()),
                )
                candidate_idxs = tree.query(chunk_bbox, predicate="intersects")

                for cidx in candidate_idxs:
                    crown_geom = geoms[cidx]
                    minx, miny, maxx, maxy = crown_geom.bounds

                    # Fast bbox pre-filter
                    bbox_mask = (
                        (xs >= minx) & (xs <= maxx) &
                        (ys >= miny) & (ys <= maxy)
                    )
                    if not bbox_mask.any():
                        continue

                    pts_x = xs[bbox_mask]
                    pts_y = ys[bbox_mask]
                    pts_z = zs[bbox_mask]

                    # Exact point-in-polygon (vectorised, shapely 2.x)
                    inside = contains_xy(crown_geom, pts_x, pts_y)

                    n_inside = int(inside.sum())
                    if n_inside:
                        crown_data[cidx]["n"] += n_inside
                        crown_data[cidx]["z_vals"].extend(pts_z[inside].tolist())

    return crown_data


def compute_crown_stats(
    copa: gpd.GeoDataFrame,
    arboles: gpd.GeoDataFrame,
    crown_data: dict[int, dict],
    thresholds: dict,
) -> list[dict]:
    """Build per-crown result dicts and flag issues."""
    # Build lookup: arbol_id (str) → labeled Altura
    arbol_lookup: dict[str, float | None] = {}
    if "Arbol" in arboles.columns and "Altura" in arboles.columns:
        for _, row in arboles.iterrows():
            arbol_lookup[str(row["Arbol"])] = (
                float(row["Altura"]) if row["Altura"] is not None else None
            )

    min_pts = thresholds["min_points_per_crown"]
    min_dens = thresholds["min_density_per_crown"]

    per_crown = []
    for i, crown_row in copa.iterrows():
        row_idx = list(copa.index).index(i)
        id_col = _copa_id_col(copa)
        arbol_id = str(crown_row.get(id_col, i))
        area_m2 = float(crown_row.geometry.area)
        n_pts = crown_data[row_idx]["n"]
        z_vals = crown_data[row_idx]["z_vals"]

        density = n_pts / area_m2 if area_m2 > 0 else 0.0

        # Z statistics
        if z_vals:
            zarr = np.array(z_vals, dtype=np.float64)
            z_max = float(zarr.max())
            z_p95 = float(np.percentile(zarr, 95))
            z_p05 = float(np.percentile(zarr, 5))
            z_mean = float(zarr.mean())
            # Relative height: top of crown minus estimated ground level (p05)
            relative_height = z_p95 - z_p05
        else:
            z_max = z_p95 = z_p05 = z_mean = relative_height = None

        labeled_height = arbol_lookup.get(arbol_id)

        height_diff: float | None = None
        if relative_height is not None and labeled_height is not None:
            height_diff = round(abs(relative_height - labeled_height), 3)

        # Flags
        flags = []
        if n_pts == 0:
            flags.append("empty_crown")
        elif n_pts < min_pts:
            flags.append("low_point_count")
        if density < min_dens and n_pts > 0:
            flags.append("low_density")
        # NOTE: height_diff is kept as informational data only.
        # Arboles.Altura measures fuste/trunk height (confirmed by INTA, 14/04/2026),
        # not total tree height — so mismatches with LiDAR crown height are expected.
        status = _status_from_flags(flags)

        per_crown.append({
            "arbol_id": arbol_id,
            "status": status,
            "area_m2": round(area_m2, 3),
            "n_points": n_pts,
            "density_pts_m2": round(density, 3),
            "z_max": round(z_max, 3) if z_max is not None else None,
            "z_p95": round(z_p95, 3) if z_p95 is not None else None,
            "z_p05": round(z_p05, 3) if z_p05 is not None else None,
            "z_mean": round(z_mean, 3) if z_mean is not None else None,
            "relative_height_m": round(relative_height, 3) if relative_height is not None else None,
            "labeled_height": labeled_height,
            "height_diff": height_diff,
            "flags": flags,
        })

    return per_crown


# ---------------------------------------------------------------------------
# Top-level
# ---------------------------------------------------------------------------

def run_consistency_check(
    copa_path: Path = COPA_PATH,
    arboles_path: Path = ARBOLES_PATH,
    tiles_dir: Path = TILES_DIR,
    params_path: Path = PARAMS_PATH,
) -> dict:
    """Run all consistency checks and return the full report dict."""
    thresholds = load_thresholds(params_path)

    logger.info("Loading %s", copa_path)
    copa = gpd.read_file(copa_path)

    logger.info("Loading %s", arboles_path)
    arboles = gpd.read_file(arboles_path)

    # --- Check 1: ID reconciliation ---
    id_recon = reconcile_ids(copa, arboles)
    logger.info(
        "ID reconciliation — matched: %d | copa-only: %d | arboles-only: %d",
        id_recon["matched"], len(id_recon["copa_only_ids"]), len(id_recon["arboles_only_ids"])
    )

    # --- Checks 2-4: per-crown point stats ---
    crown_data = _accumulate_crown_points(copa, tiles_dir)
    per_crown = compute_crown_stats(copa, arboles, crown_data, thresholds)

    # --- Build issues list ---
    issues = []
    for entry in per_crown:
        for flag in entry["flags"]:
            detail = ""
            if flag == "empty_crown":
                detail = "0 LiDAR points inside crown polygon"
            elif flag == "low_point_count":
                detail = (
                    f"{entry['n_points']} points < "
                    f"{thresholds['min_points_per_crown']} threshold"
                )
            elif flag == "low_density":
                detail = (
                    f"{entry['density_pts_m2']:.2f} pts/m² < "
                    f"{thresholds['min_density_per_crown']} threshold"
                )
            issues.append({"arbol_id": entry["arbol_id"], "type": flag, "detail": detail})

    # --- Summary ---
    flag_sets = {e["arbol_id"]: e["flags"] for e in per_crown}
    n_empty = sum(1 for e in per_crown if "empty_crown" in e["flags"])
    n_low_density = sum(1 for e in per_crown if "low_density" in e["flags"])
    n_low_pts = sum(1 for e in per_crown if "low_point_count" in e["flags"])

    status_counts = {
        STATUS_OK: sum(1 for e in per_crown if e["status"] == STATUS_OK),
        STATUS_WARNING: sum(1 for e in per_crown if e["status"] == STATUS_WARNING),
        STATUS_ERROR: sum(1 for e in per_crown if e["status"] == STATUS_ERROR),
    }
    n_checked = len(per_crown)
    status_percentages = {
        key: round((value / n_checked) * 100, 3) if n_checked else 0.0
        for key, value in status_counts.items()
    }

    has_errors = n_empty > 0
    has_warnings = (
        n_low_density > 0 or n_low_pts > 0
        or id_recon["copa_only_ids"] or id_recon["arboles_only_ids"]
    )

    overall_status = STATUS_OK
    if has_errors:
        overall_status = STATUS_ERROR
    elif has_warnings:
        overall_status = STATUS_WARNING

    report = {
        "status": {
            "trees": {
                "counts": status_counts,
                "percentages": status_percentages,
            },
            "dataset": {
                "overall": overall_status,
                "reasons": {
                    "n_empty_crowns": n_empty,
                    "n_low_point_count": n_low_pts,
                    "n_low_density": n_low_density,
                    "n_copa_only_ids": len(id_recon["copa_only_ids"]),
                    "n_arboles_only_ids": len(id_recon["arboles_only_ids"]),
                },
            },
        },
        "summary": {
            "n_crowns_checked": n_checked,
            "id_reconciliation": id_recon,
            "n_empty_crowns": n_empty,
            "n_low_point_count": n_low_pts,
            "n_low_density": n_low_density,
        },
        "thresholds": thresholds,
        "per_crown": per_crown,
        "issues": issues,
    }

    return report


def main():
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    report = run_consistency_check(
        copa_path=COPA_PATH,
        arboles_path=ARBOLES_PATH,
        tiles_dir=TILES_DIR,
        params_path=PARAMS_PATH,
    )

    with open(OUTPUT_PATH, "w") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)

    logger.info("Consistency report written to %s", OUTPUT_PATH)
    logger.info(
        "Dataset status: %s | Trees OK: %.1f%% | WARNING: %.1f%% | ERROR: %.1f%%",
        report["status"]["dataset"]["overall"],
        report["status"]["trees"]["percentages"][STATUS_OK],
        report["status"]["trees"]["percentages"][STATUS_WARNING],
        report["status"]["trees"]["percentages"][STATUS_ERROR],
    )
    logger.info(
        "Summary | empty: %d | low_density: %d | low_point_count: %d",
        report["summary"]["n_empty_crowns"],
        report["summary"]["n_low_density"],
        report["summary"]["n_low_point_count"],
    )

    if report["status"]["dataset"]["overall"] == STATUS_ERROR:
        for issue in report["issues"]:
            if issue["type"] in ("empty_crown",):
                logger.error("Arbol %s: %s", issue["arbol_id"], issue["detail"])
        sys.exit(1)

    if report["status"]["dataset"]["overall"] == STATUS_WARNING:
        for issue in report["issues"]:
            logger.warning("Arbol %s [%s]: %s", issue["arbol_id"], issue["type"], issue["detail"])


if __name__ == "__main__":
    main()
