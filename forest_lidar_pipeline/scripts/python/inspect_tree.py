"""Inspect all available data sources for a single tree.

Modos de uso:

  1) Árbol de referencia (por ID en Copa/Arboles):
       uv run python scripts/python/inspect_tree.py --arbol-id 48
       uv run python scripts/python/inspect_tree.py --arbol-id 48 --export-figure

  2) Árbol segmentado (por treeID global del pipeline):
       uv run python scripts/python/inspect_tree.py --tree-id 1234
       uv run python scripts/python/inspect_tree.py --tree-id 1234 --no-fig
"""

from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
import sys

import geopandas as gpd
import laspy
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
from shapely import contains_xy
from shapely.geometry import box

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

cc = importlib.import_module("steps.01_ingestion.consistency_check")

COPA_PATH = cc.COPA_PATH
ARBOLES_PATH = cc.ARBOLES_PATH
TILES_DIR = cc.TILES_DIR
REPORT_PATH = cc.OUTPUT_PATH

# Segmented-tree mode
SEGMENTED_TILES_DIR = PROJECT_ROOT / "data" / "04_features" / "segmented_tiles"
TREES_GPKG = PROJECT_ROOT / "data" / "06_reporting" / "trees.gpkg"
SEG_FIGURES_DIR = PROJECT_ROOT / "outputs" / "figures" / "tree_inspection"
ARBOLES_ID_COL = cc.ARBOLES_ID_COL
_copa_id_col = cc._copa_id_col

DEFAULT_BUFFER_M = 10.0
DEFAULT_FIGURES_DIR = Path("data/06_reporting/figures/tree_inspection")


def _normalize_value(value):
    if value is None:
        return None
    if isinstance(value, np.generic):
        return value.item()
    try:
        if np.isnan(value):
            return None
    except TypeError:
        pass
    return value


def _serialize_properties(row, exclude: set[str] | None = None) -> dict:
    exclude = exclude or {"geometry"}
    payload = {}
    for key, value in row.items():
        if key in exclude:
            continue
        payload[key] = _normalize_value(value)
    return payload


def _serialize_geometry(geom) -> dict | None:
    if geom is None:
        return None
    minx, miny, maxx, maxy = geom.bounds
    payload = {
        "type": geom.geom_type,
        "bounds": {
            "minx": round(float(minx), 3),
            "miny": round(float(miny), 3),
            "maxx": round(float(maxx), 3),
            "maxy": round(float(maxy), 3),
        },
        "area_m2": round(float(geom.area), 3),
    }
    centroid = geom.centroid
    payload["centroid"] = {
        "x": round(float(centroid.x), 3),
        "y": round(float(centroid.y), 3),
    }
    if geom.geom_type == "Point":
        payload["coordinates"] = {
            "x": round(float(geom.x), 3),
            "y": round(float(geom.y), 3),
        }
    return payload


def _load_report(report_path: Path) -> dict | None:
    if not report_path.exists():
        return None
    with open(report_path, encoding="utf-8") as fh:
        return json.load(fh)


def _report_id_list(report: dict, preferred_key: str, legacy_key: str) -> list[str]:
    recon = report.get("summary", {}).get("id_reconciliation", {})
    return [str(value) for value in recon.get(preferred_key, recon.get(legacy_key, []))]


def _extract_consistency_context(arbol_id: str, report: dict | None) -> dict:
    if report is None:
        return {
            "report_available": False,
            "tree_in_report": False,
            "tree_status": None,
            "flags": [],
            "dataset_status": None,
            "listed_in_copa_only_ids": False,
            "listed_in_arboles_only_ids": False,
            "entry": None,
        }

    dataset_status = report.get("status")
    if isinstance(dataset_status, dict):
        dataset_status = dataset_status.get("dataset", {}).get(
            "overall", dataset_status.get("overall")
        )

    entry = next(
        (item for item in report.get("per_crown", []) if str(item.get("arbol_id")) == arbol_id),
        None,
    )

    copa_only_ids = _report_id_list(report, "copa_only_ids", "copa_only")
    arboles_only_ids = _report_id_list(report, "arboles_only_ids", "arboles_only")

    return {
        "report_available": True,
        "tree_in_report": entry is not None,
        "tree_status": entry.get("status") if entry else None,
        "flags": entry.get("flags", []) if entry else [],
        "dataset_status": dataset_status,
        "listed_in_copa_only_ids": arbol_id in copa_only_ids,
        "listed_in_arboles_only_ids": arbol_id in arboles_only_ids,
        "entry": entry,
    }


def _tile_bounds(tile_path: Path) -> tuple[float, float, float, float]:
    with laspy.open(tile_path) as reader:
        mins = reader.header.mins
        maxs = reader.header.maxs
    return float(mins[0]), float(mins[1]), float(maxs[0]), float(maxs[1])


def _find_covering_tiles(search_geometry, tiles_dir: Path) -> list[dict]:
    envelope = box(*search_geometry.bounds)
    tile_paths = sorted(tiles_dir.glob("*.laz")) + sorted(tiles_dir.glob("*.las"))
    results = []

    for tile_path in tile_paths:
        minx, miny, maxx, maxy = _tile_bounds(tile_path)
        tile_geom = box(minx, miny, maxx, maxy)
        if not tile_geom.intersects(envelope):
            continue
        results.append({
            "file": tile_path.name,
            "bounds": {
                "minx": round(minx, 3),
                "miny": round(miny, 3),
                "maxx": round(maxx, 3),
                "maxy": round(maxy, 3),
            },
        })

    return results


def _compute_lidar_stats(search_geometry, tiles_dir: Path, chunk_size: int = 500_000) -> dict:
    minx, miny, maxx, maxy = search_geometry.bounds
    z_values: list[float] = []
    tile_summaries = _find_covering_tiles(search_geometry, tiles_dir)

    for tile in tile_summaries:
        tile_path = tiles_dir / tile["file"]
        with laspy.open(tile_path) as reader:
            for chunk in reader.chunk_iterator(chunk_size):
                xs = np.asarray(chunk.x, dtype=np.float64)
                ys = np.asarray(chunk.y, dtype=np.float64)
                zs = np.asarray(chunk.z, dtype=np.float64)

                bbox_mask = (
                    (xs >= minx) & (xs <= maxx) &
                    (ys >= miny) & (ys <= maxy)
                )
                if not bbox_mask.any():
                    continue

                pts_x = xs[bbox_mask]
                pts_y = ys[bbox_mask]
                pts_z = zs[bbox_mask]
                inside = contains_xy(search_geometry, pts_x, pts_y)
                if inside.any():
                    z_values.extend(pts_z[inside].tolist())

    if not z_values:
        return {
            "available": True,
            "n_points": 0,
            "z_min": None,
            "z_max": None,
            "z_mean": None,
            "z_p95": None,
            "tile_count": len(tile_summaries),
            "tiles": tile_summaries,
        }

    z_array = np.asarray(z_values, dtype=np.float64)
    return {
        "available": True,
        "n_points": int(z_array.size),
        "z_min": round(float(z_array.min()), 3),
        "z_max": round(float(z_array.max()), 3),
        "z_mean": round(float(z_array.mean()), 3),
        "z_p95": round(float(np.percentile(z_array, 95)), 3),
        "tile_count": len(tile_summaries),
        "tiles": tile_summaries,
    }


def _nearest_crown_info(target_geometry, copa: gpd.GeoDataFrame, arbol_id: str) -> dict | None:
    copa_id_col = _copa_id_col(copa)
    candidates = copa[copa[copa_id_col].astype(str) != arbol_id].copy()
    if candidates.empty:
        return None

    distances = candidates.geometry.distance(target_geometry)
    nearest_idx = distances.idxmin()
    nearest_row = candidates.loc[nearest_idx]

    return {
        "arbol_id": str(nearest_row[copa_id_col]),
        "distance_m": round(float(distances.loc[nearest_idx]), 3),
        "geometry": _serialize_geometry(nearest_row.geometry),
    }


def _empty_lidar_stats(reason: str) -> dict:
    return {
        "available": False,
        "reason": reason,
        "n_points": 0,
        "z_min": None,
        "z_max": None,
        "z_mean": None,
        "z_p95": None,
        "tile_count": 0,
        "tiles": [],
        "source": None,
        "buffer_used_m": None,
        "search_geometry": None,
    }


def _compute_plot_limits(geometries: list, padding_ratio: float = 0.1) -> tuple[float, float, float, float]:
    bounds = [geom.bounds for geom in geometries if geom is not None]
    minx = min(b[0] for b in bounds)
    miny = min(b[1] for b in bounds)
    maxx = max(b[2] for b in bounds)
    maxy = max(b[3] for b in bounds)

    width = max(maxx - minx, 1.0)
    height = max(maxy - miny, 1.0)
    pad_x = width * padding_ratio
    pad_y = height * padding_ratio
    return minx - pad_x, maxx + pad_x, miny - pad_y, maxy + pad_y


def export_tree_figure(
    arbol_id: str,
    *,
    copa_path: Path = COPA_PATH,
    arboles_path: Path = ARBOLES_PATH,
    figure_path: Path | None = None,
    point_buffer_m: float = DEFAULT_BUFFER_M,
) -> dict:
    """Export a contextual PNG for a tree when at least one geometry is available."""
    arbol_id = str(arbol_id)
    copa = gpd.read_file(copa_path)
    arboles = gpd.read_file(arboles_path)
    copa_id_col = _copa_id_col(copa)

    arbol_match = arboles[arboles[ARBOLES_ID_COL].astype(str) == arbol_id]
    copa_match = copa[copa[copa_id_col].astype(str) == arbol_id]
    arbol_row = arbol_match.iloc[0] if not arbol_match.empty else None
    copa_row = copa_match.iloc[0] if not copa_match.empty else None

    if arbol_row is None and copa_row is None:
        raise ValueError(f"Tree ID {arbol_id} not found in Arboles or Copa")

    crown_geom = copa_row.geometry if copa_row is not None else None
    tree_geom = arbol_row.geometry if arbol_row is not None else None

    if crown_geom is None and tree_geom is None:
        return {
            "generated": False,
            "path": None,
            "reason": "missing_geometry",
        }

    out_path = figure_path or (DEFAULT_FIGURES_DIR / f"tree_{arbol_id}.png")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(7, 7))
    legend_handles = []

    context_geometries = []
    if crown_geom is not None:
        gpd.GeoSeries([crown_geom], crs=copa.crs).plot(
            ax=ax,
            facecolor="#8FD694",
            edgecolor="#2D6A4F",
            linewidth=2,
            alpha=0.7,
        )
        legend_handles.append(Patch(facecolor="#8FD694", edgecolor="#2D6A4F", label="Copa"))
        context_geometries.append(crown_geom)

    if tree_geom is not None:
        gpd.GeoSeries([tree_geom], crs=arboles.crs).plot(
            ax=ax,
            color="#C1121F",
            markersize=60,
            marker="x",
        )
        legend_handles.append(Line2D([0], [0], color="#C1121F", marker="x", linewidth=0, markersize=8, label="Arbol"))
        context_geometries.append(tree_geom)

    if crown_geom is None and tree_geom is not None:
        buffer_geom = tree_geom.buffer(point_buffer_m)
        gpd.GeoSeries([buffer_geom], crs=arboles.crs).plot(
            ax=ax,
            facecolor="none",
            edgecolor="#003049",
            linewidth=1.5,
            linestyle="--",
        )
        legend_handles.append(Line2D([0], [0], color="#003049", linestyle="--", linewidth=1.5, label=f"Buffer {point_buffer_m}m"))
        context_geometries.append(buffer_geom)

    if tree_geom is not None and not copa.empty:
        nearest = _nearest_crown_info(tree_geom, copa, arbol_id)
        if nearest is not None:
            nearest_id = nearest["arbol_id"]
            nearest_row = copa[copa[copa_id_col].astype(str) == nearest_id]
            if not nearest_row.empty:
                nearest_geom = nearest_row.iloc[0].geometry
                gpd.GeoSeries([nearest_geom], crs=copa.crs).plot(
                    ax=ax,
                    facecolor="none",
                    edgecolor="#6A4C93",
                    linewidth=1.5,
                    linestyle=":",
                )
                legend_handles.append(Line2D([0], [0], color="#6A4C93", linestyle=":", linewidth=1.5, label=f"Copa mas cercana ({nearest_id})"))
                context_geometries.append(nearest_geom)

    xmin, xmax, ymin, ymax = _compute_plot_limits(context_geometries)
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal", adjustable="box")
    ax.set_title(f"Inspeccion Arbol {arbol_id}")
    ax.set_xlabel("X")
    ax.set_ylabel("Y")

    if legend_handles:
        deduped = {handle.get_label(): handle for handle in legend_handles}
        ax.legend(deduped.values(), deduped.keys(), loc="best")

    fig.tight_layout()
    fig.savefig(out_path, dpi=180)
    plt.close(fig)

    return {
        "generated": True,
        "path": str(out_path),
        "reason": None,
    }


def inspect_tree(
    arbol_id: str,
    copa_path: Path = COPA_PATH,
    arboles_path: Path = ARBOLES_PATH,
    tiles_dir: Path = TILES_DIR,
    report_path: Path = REPORT_PATH,
    point_buffer_m: float = DEFAULT_BUFFER_M,
) -> dict:
    """Return a consolidated view for a single tree ID across all sources."""
    arbol_id = str(arbol_id)
    copa = gpd.read_file(copa_path)
    arboles = gpd.read_file(arboles_path)
    copa_id_col = _copa_id_col(copa)

    arbol_match = arboles[arboles[ARBOLES_ID_COL].astype(str) == arbol_id]
    copa_match = copa[copa[copa_id_col].astype(str) == arbol_id]

    arbol_row = arbol_match.iloc[0] if not arbol_match.empty else None
    copa_row = copa_match.iloc[0] if not copa_match.empty else None

    if arbol_row is None and copa_row is None:
        raise ValueError(f"Tree ID {arbol_id} not found in Arboles or Copa")

    report = _load_report(report_path)
    consistency = _extract_consistency_context(arbol_id, report)

    copa_geometry = copa_row.geometry if copa_row is not None else None
    arbol_geometry = arbol_row.geometry if arbol_row is not None else None
    base_geometry = copa_geometry if copa_geometry is not None else arbol_geometry

    if base_geometry is None:
        lidar_stats = _empty_lidar_stats("missing_geometry")
    else:
        if copa_geometry is not None:
            search_geometry = base_geometry
            lidar_source = "crown_polygon"
            buffer_used_m = None
        else:
            search_geometry = base_geometry.buffer(point_buffer_m)
            lidar_source = "point_buffer"
            buffer_used_m = point_buffer_m

        lidar_stats = _compute_lidar_stats(search_geometry, tiles_dir)
        lidar_stats["source"] = lidar_source
        lidar_stats["buffer_used_m"] = buffer_used_m
        lidar_stats["search_geometry"] = _serialize_geometry(search_geometry)

    nearest_crown = None
    if arbol_geometry is not None and copa_row is None:
        nearest_crown = _nearest_crown_info(arbol_geometry, copa, arbol_id)

    return {
        "arbol_id": arbol_id,
        "found_in": {
            "arboles": arbol_row is not None,
            "copa": copa_row is not None,
            "consistency_report": consistency["tree_in_report"],
        },
        "arboles": {
            "properties": _serialize_properties(arbol_row) if arbol_row is not None else None,
            "geometry": _serialize_geometry(arbol_row.geometry) if arbol_row is not None else None,
        },
        "copa": {
            "properties": _serialize_properties(copa_row) if copa_row is not None else None,
            "geometry": _serialize_geometry(copa_row.geometry) if copa_row is not None else None,
        },
        "consistency": consistency,
        "lidar": lidar_stats,
        "nearest_crown": nearest_crown,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Segmented-tree inspection  (--tree-id)
# ─────────────────────────────────────────────────────────────────────────────

def _load_segmented_tree_attrs(tree_id: int) -> tuple[dict, dict]:
    """Return (apex_attrs, crown_attrs) from trees.gpkg for the given treeID."""
    apices = gpd.read_file(TREES_GPKG, layer="apices")
    crowns = gpd.read_file(TREES_GPKG, layer="crowns")

    apex_row = apices[apices["treeID"] == tree_id]
    crown_row = crowns[crowns["treeID"] == tree_id]

    if apex_row.empty:
        raise ValueError(f"treeID {tree_id} not found in trees.gpkg (total: {len(apices)})")

    apex = apex_row.iloc[0]
    crown = crown_row.iloc[0]

    return (
        {
            "treeID": int(apex["treeID"]),
            "height_m": float(apex["height_m"]),
            "n_points": int(apex["n_points"]),
            "apex_x": float(apex.geometry.x),
            "apex_y": float(apex.geometry.y),
            "crs": str(apices.crs),
        },
        {
            "treeID": int(crown["treeID"]),
            "area_m2": float(crown["area_m2"]),
            "n_points": int(crown["n_points"]),
            "height_m": float(crown["height_m"]),
            "geometry": crown.geometry,
        },
    )


def _load_segmented_tree_points(
    tree_id: int,
    tiles_dir: Path = SEGMENTED_TILES_DIR,
    chunk_size: int = 100_000,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Collect all LAZ points for tree_id from segmented tiles. Returns (x, y, z, hag)."""
    xs, ys, zs, hags = [], [], [], []
    for tile_path in sorted(tiles_dir.glob("*.laz")):
        with laspy.open(tile_path) as reader:
            for chunk in reader.chunk_iterator(chunk_size):
                ids = np.asarray(chunk["treeID"], dtype=np.int64)
                mask = ids == tree_id
                if not mask.any():
                    continue
                xs.append(np.asarray(chunk.x, dtype=np.float64)[mask])
                ys.append(np.asarray(chunk.y, dtype=np.float64)[mask])
                zs.append(np.asarray(chunk.z, dtype=np.float64)[mask])
                if "HeightAboveGround" in chunk.point_format.dimension_names:
                    hags.append(np.asarray(chunk["HeightAboveGround"], dtype=np.float64)[mask])
                else:
                    hags.append(np.asarray(chunk.z, dtype=np.float64)[mask])

    if not xs:
        raise ValueError(f"No LAZ points found for treeID {tree_id} in {tiles_dir}")

    return (
        np.concatenate(xs),
        np.concatenate(ys),
        np.concatenate(zs),
        np.concatenate(hags),
    )


def _export_segmented_tree_figure(
    tree_id: int,
    apex: dict,
    crown: dict,
    x: np.ndarray,
    y: np.ndarray,
    hag: np.ndarray,
    figure_path: Path,
) -> None:
    """4-panel figure (2×2): top-down XY, side XZ, side YZ, HAG histogram."""
    fig = plt.figure(figsize=(16, 12))
    fig.suptitle(
        f"Árbol segmentado  ID={tree_id}  |  h={apex['height_m']:.1f} m  |  "
        f"A={crown['area_m2']:.0f} m²  |  {apex['n_points']:,} pts",
        fontsize=13,
    )

    crown_geom = crown["geometry"]

    # ── Panel 1: top-down XY ────────────────────────────────────────────────
    ax1 = fig.add_subplot(2, 2, 1)
    sc1 = ax1.scatter(x, y, c=hag, cmap="YlGn", s=1, alpha=0.8, vmin=0, vmax=hag.max())
    plt.colorbar(sc1, ax=ax1, label="HAG (m)", shrink=0.8)
    if crown_geom.geom_type == "Polygon":
        cx, cy = crown_geom.exterior.xy
        ax1.plot(cx, cy, color="#C1121F", linewidth=1.5, label="Copa (hull)")
    ax1.scatter(
        [apex["apex_x"]], [apex["apex_y"]],
        c="#C1121F", s=100, zorder=6, marker="*", label="Ápice",
    )
    ax1.set_aspect("equal")
    ax1.set_xlabel("X (m)")
    ax1.set_ylabel("Y (m)")
    ax1.set_title("Vista superior (XY)")
    ax1.legend(fontsize=8)
    ax1.ticklabel_format(useOffset=False, style="plain")

    # ── Panel 2: side view XZ ────────────────────────────────────────────────
    ax2 = fig.add_subplot(2, 2, 2)
    y_norm = (y - y.min()) / max(y.max() - y.min(), 1e-9)
    sc2 = ax2.scatter(x, hag, c=y_norm, cmap="coolwarm", s=1, alpha=0.6)
    cb2 = plt.colorbar(sc2, ax=ax2, shrink=0.8)
    cb2.set_label("Profundidad Y (norm.)")
    ax2.axhline(
        apex["height_m"], color="#C1121F", linewidth=1.2, linestyle="--",
        label=f"Ápice {apex['height_m']:.1f} m",
    )
    ax2.axvline(apex["apex_x"], color="#C1121F", linewidth=0.8, linestyle=":", alpha=0.6)
    ax2.set_xlabel("X (m)")
    ax2.set_ylabel("HAG (m)")
    ax2.set_title("Vista lateral (XZ)")
    ax2.legend(fontsize=8)
    ax2.ticklabel_format(useOffset=False, style="plain")

    # ── Panel 3: side view YZ ────────────────────────────────────────────────
    ax3 = fig.add_subplot(2, 2, 3)
    x_norm = (x - x.min()) / max(x.max() - x.min(), 1e-9)
    sc3 = ax3.scatter(y, hag, c=x_norm, cmap="coolwarm", s=1, alpha=0.6)
    cb3 = plt.colorbar(sc3, ax=ax3, shrink=0.8)
    cb3.set_label("Profundidad X (norm.)")
    ax3.axhline(
        apex["height_m"], color="#C1121F", linewidth=1.2, linestyle="--",
        label=f"Ápice {apex['height_m']:.1f} m",
    )
    ax3.axvline(apex["apex_y"], color="#C1121F", linewidth=0.8, linestyle=":", alpha=0.6)
    ax3.set_xlabel("Y (m)")
    ax3.set_ylabel("HAG (m)")
    ax3.set_title("Vista lateral (YZ)")
    ax3.legend(fontsize=8)
    ax3.ticklabel_format(useOffset=False, style="plain")

    # ── Panel 4: HAG histogram ───────────────────────────────────────────────
    ax4 = fig.add_subplot(2, 2, 4)
    ax4.hist(hag, bins=40, color="#52B788", edgecolor="white", linewidth=0.3)
    ax4.axvline(
        apex["height_m"], color="#C1121F", linewidth=1.5, linestyle="--",
        label=f"Ápice {apex['height_m']:.1f} m",
    )
    ax4.axvline(
        float(np.median(hag)), color="#6A4C93", linewidth=1.2, linestyle=":",
        label=f"Mediana {float(np.median(hag)):.1f} m",
    )
    ax4.set_xlabel("HAG (m)")
    ax4.set_ylabel("Cantidad de puntos")
    ax4.set_title("Distribución de alturas (HAG)")
    ax4.legend(fontsize=8)
    stats_text = (
        f"min: {hag.min():.2f} m\n"
        f"max: {hag.max():.2f} m\n"
        f"mean: {hag.mean():.2f} m\n"
        f"std: {hag.std():.2f} m\n"
        f"p25: {float(np.percentile(hag, 25)):.2f} m\n"
        f"p75: {float(np.percentile(hag, 75)):.2f} m"
    )
    ax4.text(
        0.97, 0.97, stats_text, transform=ax4.transAxes,
        fontsize=7.5, va="top", ha="right",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.8),
    )

    plt.tight_layout()
    figure_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(figure_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def inspect_segmented_tree(
    tree_id: int,
    tiles_dir: Path = SEGMENTED_TILES_DIR,
    figure_path: Path | None = None,
    export_figure: bool = True,
) -> dict:
    """Return a consolidated JSON view for a segmented treeID and optionally export figure."""
    apex, crown = _load_segmented_tree_attrs(tree_id)
    print(f"  Cargando puntos LAZ para treeID={tree_id} (puede tardar ~30 s)…", file=sys.stderr)
    x, y, z, hag = _load_segmented_tree_points(tree_id, tiles_dir)

    crown_geom = crown["geometry"]
    result: dict = {
        "treeID": apex["treeID"],
        "crs": apex["crs"],
        "apex": {
            "x": round(apex["apex_x"], 3),
            "y": round(apex["apex_y"], 3),
            "height_m": apex["height_m"],
        },
        "crown": {
            "area_m2": crown["area_m2"],
            "geometry_type": crown_geom.geom_type,
            "bounds": {
                "minx": round(float(crown_geom.bounds[0]), 3),
                "miny": round(float(crown_geom.bounds[1]), 3),
                "maxx": round(float(crown_geom.bounds[2]), 3),
                "maxy": round(float(crown_geom.bounds[3]), 3),
            },
        },
        "points": {
            "n_points": int(x.size),
            "hag": {
                "min": round(float(hag.min()), 3),
                "max": round(float(hag.max()), 3),
                "mean": round(float(hag.mean()), 3),
                "median": round(float(np.median(hag)), 3),
                "std": round(float(hag.std()), 3),
                "p05": round(float(np.percentile(hag, 5)), 3),
                "p25": round(float(np.percentile(hag, 25)), 3),
                "p75": round(float(np.percentile(hag, 75)), 3),
                "p95": round(float(np.percentile(hag, 95)), 3),
            },
            "extent": {
                "x_min": round(float(x.min()), 3),
                "x_max": round(float(x.max()), 3),
                "y_min": round(float(y.min()), 3),
                "y_max": round(float(y.max()), 3),
                "z_min": round(float(z.min()), 3),
                "z_max": round(float(z.max()), 3),
            },
        },
        "figure": None,
    }

    if export_figure:
        out_fig = figure_path or (SEG_FIGURES_DIR / f"tree_{tree_id}.png")
        _export_segmented_tree_figure(tree_id, apex, crown, x, y, hag, out_fig)
        result["figure"] = str(out_fig)

    return result


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect all available data for a tree ID")
    parser.add_argument("--arbol-id", default=None, help="Árbol de referencia ID (Copa/Arboles)")
    parser.add_argument("--tree-id", type=int, default=None, help="Árbol segmentado: treeID global del pipeline")
    parser.add_argument("--no-fig", action="store_true", help="Omitir generación de figura (solo modo --tree-id)")
    parser.add_argument("--copa-path", type=Path, default=COPA_PATH)
    parser.add_argument("--arboles-path", type=Path, default=ARBOLES_PATH)
    parser.add_argument("--tiles-dir", type=Path, default=TILES_DIR)
    parser.add_argument("--report-path", type=Path, default=REPORT_PATH)
    parser.add_argument(
        "--point-buffer-m",
        type=float,
        default=DEFAULT_BUFFER_M,
        help="Buffer radius in meters when the tree has no crown polygon",
    )
    parser.add_argument(
        "--export-figure",
        action="store_true",
        help="Export a PNG figure for the inspected tree when geometry is available",
    )
    parser.add_argument(
        "--figure-path",
        type=Path,
        default=None,
        help="Optional output PNG path; defaults to data/06_reporting/figures/tree_inspection/tree_<id>.png",
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()

    if args.tree_id is not None:
        # ── Modo segmentado: --tree-id ───────────────────────────────────────
        result = inspect_segmented_tree(
            tree_id=args.tree_id,
            export_figure=not args.no_fig,
            figure_path=args.figure_path,
        )
    elif args.arbol_id is not None:
        # ── Modo referencia: --arbol-id ──────────────────────────────────────
        result = inspect_tree(
            arbol_id=args.arbol_id,
            copa_path=args.copa_path,
            arboles_path=args.arboles_path,
            tiles_dir=args.tiles_dir,
            report_path=args.report_path,
            point_buffer_m=args.point_buffer_m,
        )
        if args.export_figure:
            result["figure"] = export_tree_figure(
                arbol_id=args.arbol_id,
                copa_path=args.copa_path,
                arboles_path=args.arboles_path,
                figure_path=args.figure_path,
                point_buffer_m=args.point_buffer_m,
            )
    else:
        print("Error: se requiere --arbol-id o --tree-id", file=sys.stderr)
        _build_parser().print_help()
        sys.exit(1)

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()