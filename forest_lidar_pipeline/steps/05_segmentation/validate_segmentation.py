"""Validate individual tree segmentation against Copa.shp crown polygons (HU5).

Reads segmented tiles from data/04_features/segmented_tiles (with treeID and
HeightAboveGround extra dims), extracts one apex per tree (highest HAG point),
then spatially joins apices with Copa.shp crown polygons.

Metrics:
  recall    = crowns with ≥1 apex inside / total crowns
  precision = crowns with ≥1 apex inside / apices inside any crown
              (spurious detections outside all polygons are excluded)
  f1        = harmonic mean of recall and precision
  status    = OK if recall ≥ 0.80 AND precision ≥ 0.80 AND f1 ≥ 0.75, else WARNING

  Only apices within the bounding box of Copa.shp are used for precision
  and F1. Apices from tiles with no labeled crowns are excluded so that
  correctly-detected trees outside the reference area do not penalise the
  metrics.

Per-crown status:
  TP      = exactly 1 apex inside the crown
  FN      = 0 apices inside (missed tree)
  overseg = ≥2 apices inside (over-segmentation)
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import geopandas as gpd
import laspy
import numpy as np
from shapely.geometry import Point

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

SEGMENTED_DIR = Path("data/04_features/segmented_tiles")
COPA_SHP = Path("data/02_external/Copa/Copa.shp")
OUTPUT_REPORT = Path("data/06_reporting/segmentation_validation_report.json")

RECALL_THRESHOLD = 0.80
PRECISION_THRESHOLD = 0.80
F1_THRESHOLD = 0.75


def _extract_apices(segmented_dir: Path) -> gpd.GeoDataFrame:
    """Extract the highest-HAG point per treeID across all segmented tiles.

    Returns GeoDataFrame with columns [treeID, hag, tile] and Point geometry.
    The ``tile`` column stores the source filename and is used downstream by
    ``_deduplicate_apices`` to distinguish cross-tile from same-tile apices.
    CRS is EPSG:5346 (POSGAR 2007 Zone 4 — project standard).
    Returns empty GeoDataFrame if no valid tiles found.
    """
    # Key is (tile_name, treeID) to handle per-tile IDs that restart from 1 each tile.
    apex_map: dict[tuple[str, int], tuple[int, float, float, float]] = {}  # (tile, treeID) → (treeID, x, y, hag)

    for tile_path in sorted(segmented_dir.glob("*.laz")):
        las = laspy.read(tile_path)
        extra_names = [d.name for d in las.point_format.extra_dimensions]
        if "treeID" not in extra_names or "HeightAboveGround" not in extra_names:
            logger.warning("Skipping %s: missing treeID or HeightAboveGround dim", tile_path.name)
            continue

        tree_ids = np.array(las["treeID"], dtype=np.int64)
        hag = np.array(las["HeightAboveGround"], dtype=np.float64)
        xs = np.array(las.x, dtype=np.float64)
        ys = np.array(las.y, dtype=np.float64)

        mask = tree_ids > 0
        if not np.any(mask):
            continue

        for tid in np.unique(tree_ids[mask]):
            key = (tile_path.name, int(tid))
            tid_mask = mask & (tree_ids == tid)
            h_arr = hag[tid_mask]
            best = int(np.argmax(h_arr))
            h = float(h_arr[best])
            if key not in apex_map or h > apex_map[key][3]:
                apex_map[key] = (int(tid), float(xs[tid_mask][best]), float(ys[tid_mask][best]), h)

    if not apex_map:
        return gpd.GeoDataFrame(
            columns=["treeID", "hag"],
            geometry=gpd.GeoSeries([], dtype="geometry"),
            crs="EPSG:5346",
        )

    records = [
        {"treeID": v[0], "hag": v[3], "tile": k[0], "geometry": Point(v[1], v[2])}
        for k, v in apex_map.items()
    ]
    return gpd.GeoDataFrame(records, crs="EPSG:5346")


def _deduplicate_apices(apices_gdf: gpd.GeoDataFrame, cell_m: float = 1.0) -> gpd.GeoDataFrame:
    """Remove cross-tile duplicate apices introduced by tile overlap.

    Tiles are generated with a spatial overlap so the same physical tree can
    appear in multiple adjacent tiles with different treeIDs. When apices from
    *different* tiles land in the same 1-m floor-grid cell, they are treated as
    the same tree and only the one with the highest HAG is kept.

    Apices from the *same* tile that share a 1-m cell are NOT collapsed: the
    segmentation runs on a 0.5-m CHM, so two distinct nearby crowns can share
    one 1-m bucket and must both be preserved.

    The ``tile`` column (added by ``_extract_apices``) is consumed here and
    dropped from the returned GeoDataFrame.
    """
    if len(apices_gdf) == 0:
        return apices_gdf
    df = apices_gdf.copy()
    df["_gx"] = (df.geometry.x / cell_m).apply(np.floor).astype(int)
    df["_gy"] = (df.geometry.y / cell_m).apply(np.floor).astype(int)

    def _keep_cross_tile_best(group):
        if group["tile"].nunique() > 1:
            # Cross-tile duplicate: keep the apex with the highest HAG
            return group.loc[[group["hag"].idxmax()]]
        # All from the same tile — distinct trees, keep all
        return group

    result = df.groupby(["_gx", "_gy"], group_keys=False).apply(_keep_cross_tile_best, include_groups=False)
    return (
        gpd.GeoDataFrame(result, crs=apices_gdf.crs, geometry="geometry")
        .drop(columns=["tile"])
        .reset_index(drop=True)
    )


def _load_crown_polygons(shp_path: Path) -> gpd.GeoDataFrame:
    """Load Copa.shp crown polygons, filter null geometries, assign crown_id column.

    Reprojects to EPSG:5346 (project standard) if the source CRS differs or is
    missing, so that the spatial join and bbox clip always use the correct CRS.
    """
    gdf = gpd.read_file(shp_path)
    gdf = gdf[gdf.geometry.notna()].copy()
    if gdf.crs is None or gdf.crs.to_epsg() != 5346:
        gdf = gdf.to_crs("EPSG:5346")
    gdf["crown_id"] = range(len(gdf))
    return gdf.reset_index(drop=True)


def _filter_apices_to_labeled_zone(
    apices_gdf: gpd.GeoDataFrame,
    crowns_gdf: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    """Keep only apices within the bounding box of the Copa.shp labeled area.

    Apices from tiles that don't overlap the labeled zone are excluded so that
    precision and F1 are not penalised by correctly-detected trees outside
    the reference area.
    """
    if len(apices_gdf) == 0 or len(crowns_gdf) == 0:
        return apices_gdf.iloc[:0].copy()
    minx, miny, maxx, maxy = crowns_gdf.total_bounds
    return apices_gdf.cx[minx:maxx, miny:maxy].reset_index(drop=True)


def _compute_per_crown_metrics(
    apices_gdf: gpd.GeoDataFrame,
    crowns_gdf: gpd.GeoDataFrame,
) -> list[dict]:
    """For each crown polygon, count how many apices fall inside it.

    Uses geopandas spatial join (predicate='within').

    Returns list of per-crown dicts:
        crown_id, n_apices_inside, status (TP | FN | overseg)
    """
    if len(apices_gdf) == 0:
        return [
            {"crown_id": int(row["crown_id"]), "n_apices_inside": 0, "status": "FN"}
            for _, row in crowns_gdf.iterrows()
        ]

    joined = gpd.sjoin(
        apices_gdf,
        crowns_gdf[["crown_id", "geometry"]],
        how="left",
        predicate="within",
    )
    counts = joined.groupby("crown_id")["treeID"].count().to_dict()

    results = []
    for _, crown in crowns_gdf.iterrows():
        cid = int(crown["crown_id"])
        n = int(counts.get(cid, 0))
        if n == 0:
            status = "FN"
        elif n == 1:
            status = "TP"
        else:
            status = "overseg"
        results.append({"crown_id": cid, "n_apices_inside": n, "status": status})

    return results


def _compute_summary(per_crown: list[dict], n_total_apices: int) -> dict:
    """Compute aggregate metrics from per-crown results.

    recall    = crowns_with_any_apex / n_crowns
    precision = crowns_with_any_apex / apices_inside_any_crown
                (spurious apices outside all polygons excluded from denominator)
    f1        = harmonic mean
    """
    n_crowns = len(per_crown)
    tp = sum(1 for r in per_crown if r["status"] == "TP")
    fn = sum(1 for r in per_crown if r["status"] == "FN")
    fp_overseg = sum(1 for r in per_crown if r["status"] == "overseg")

    crowns_with_apex = tp + fp_overseg
    apices_inside = sum(r["n_apices_inside"] for r in per_crown)
    fp_spurious = max(0, n_total_apices - apices_inside)

    recall = crowns_with_apex / n_crowns if n_crowns > 0 else 0.0
    precision = crowns_with_apex / apices_inside if apices_inside > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    return {
        "n_crowns": n_crowns,
        "n_apices_in_labeled_zone": n_total_apices,
        "tp": tp,
        "fn": fn,
        "fp_overseg": fp_overseg,
        "fp_spurious": fp_spurious,
        "recall": round(recall, 4),
        "precision": round(precision, 4),
        "f1": round(f1, 4),
        "meets_recall_threshold": recall >= RECALL_THRESHOLD,
        "meets_precision_threshold": precision >= PRECISION_THRESHOLD,
        "meets_f1_threshold": f1 >= F1_THRESHOLD,
    }


def main(
    segmented_dir: Path = SEGMENTED_DIR,
    copa_shp: Path = COPA_SHP,
    output_report: Path = OUTPUT_REPORT,
) -> None:
    logger.info("Extracting apices from %s", segmented_dir)
    apices_gdf = _extract_apices(segmented_dir)
    n_raw_apices = len(apices_gdf)
    logger.info("Extracted %d raw apices (all tiles)", n_raw_apices)

    logger.info("Loading crown polygons from %s", copa_shp)
    crowns_gdf = _load_crown_polygons(copa_shp)
    logger.info("Loaded %d crown polygons", len(crowns_gdf))

    apices_gdf = _filter_apices_to_labeled_zone(apices_gdf, crowns_gdf)
    logger.info("Apices in labeled zone (before dedup): %d", len(apices_gdf))
    apices_gdf = _deduplicate_apices(apices_gdf)
    logger.info("Apices in labeled zone (after dedup): %d", len(apices_gdf))

    per_crown = _compute_per_crown_metrics(apices_gdf, crowns_gdf)
    summary = _compute_summary(per_crown, n_total_apices=len(apices_gdf))
    summary["n_total_apices"] = n_raw_apices

    overall = "OK" if (summary["meets_recall_threshold"] and summary["meets_precision_threshold"] and summary["meets_f1_threshold"]) else "WARNING"
    logger.info(
        "Validation: recall=%.4f  precision=%.4f  F1=%.4f  → %s",
        summary["recall"], summary["precision"], summary["f1"], overall,
    )

    report = {
        "status": {
            "overall": overall,
            "criteria": {
                "recall_ok": summary["meets_recall_threshold"],
                "precision_ok": summary["meets_precision_threshold"],
                "f1_ok": summary["meets_f1_threshold"],
            },
            "thresholds": {
                "recall": RECALL_THRESHOLD,
                "precision": PRECISION_THRESHOLD,
                "f1": F1_THRESHOLD,
            },
        },
        "summary": summary,
        "per_crown": per_crown,
    }

    output_report.parent.mkdir(parents=True, exist_ok=True)
    with output_report.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    logger.info("Report written to %s", output_report)


if __name__ == "__main__":
    main()
