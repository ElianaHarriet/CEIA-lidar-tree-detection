"""Serialization and figure export helpers for inspect_tree.py."""

from __future__ import annotations

import importlib
import sys
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

cc = importlib.import_module("steps.01_ingestion.consistency_check")
_copa_id_col = cc._copa_id_col
ARBOLES_ID_COL = cc.ARBOLES_ID_COL


def _normalize_value(value):
    """Convert numpy scalars and NaN to Python-native types."""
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
    """Serialize a GeoDataFrame row to a plain dict, excluding geometry by default."""
    exclude = exclude or {"geometry"}
    return {key: _normalize_value(value) for key, value in row.items() if key not in exclude}


def _serialize_geometry(geom) -> dict | None:
    """Serialize a Shapely geometry to a JSON-friendly dict."""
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
    payload["centroid"] = {"x": round(float(centroid.x), 3), "y": round(float(centroid.y), 3)}
    if geom.geom_type == "Point":
        payload["coordinates"] = {"x": round(float(geom.x), 3), "y": round(float(geom.y), 3)}
    return payload


def _nearest_crown_info(target_geometry, copa: gpd.GeoDataFrame, arbol_id: str) -> dict | None:
    """Return info about the nearest crown to target_geometry (excluding arbol_id itself)."""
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
    """Return a no-data lidar stats dict with a reason string."""
    return {
        "available": False, "reason": reason, "n_points": 0,
        "z_min": None, "z_max": None, "z_mean": None, "z_p95": None,
        "tile_count": 0, "tiles": [], "source": None,
        "buffer_used_m": None, "search_geometry": None,
    }


def _compute_plot_limits(
    geometries: list, padding_ratio: float = 0.1
) -> tuple[float, float, float, float]:
    """Return (xmin, xmax, ymin, ymax) padded bounding box for all geometries."""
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


DEFAULT_BUFFER_M = 10.0
DEFAULT_FIGURES_DIR = Path("data/06_reporting/figures/tree_inspection")


@dataclass(frozen=True)
class TreePlotContext:
    copa: gpd.GeoDataFrame
    arboles: gpd.GeoDataFrame
    copa_id_col: str
    arbol_id: str
    point_buffer_m: float = DEFAULT_BUFFER_M


def _plot_tree_geometries(
    ax,
    crown_geom,
    tree_geom,
    context: TreePlotContext,
) -> tuple[list, list]:
    """Plot all geometry layers onto ax; return (legend_handles, context_geometries)."""
    legend_handles = []
    context_geometries = []

    if crown_geom is not None:
        gpd.GeoSeries([crown_geom], crs=context.copa.crs).plot(
            ax=ax, facecolor="#8FD694", edgecolor="#2D6A4F", linewidth=2, alpha=0.7,
        )
        legend_handles.append(Patch(facecolor="#8FD694", edgecolor="#2D6A4F", label="Copa"))
        context_geometries.append(crown_geom)

    if tree_geom is not None:
        gpd.GeoSeries([tree_geom], crs=context.arboles.crs).plot(
            ax=ax, color="#C1121F", markersize=60, marker="x",
        )
        legend_handles.append(
            Line2D([0], [0], color="#C1121F", marker="x", linewidth=0, markersize=8, label="Arbol")
        )
        context_geometries.append(tree_geom)

    if crown_geom is None and tree_geom is not None:
        buffer_geom = tree_geom.buffer(context.point_buffer_m)
        gpd.GeoSeries([buffer_geom], crs=context.arboles.crs).plot(
            ax=ax, facecolor="none", edgecolor="#003049", linewidth=1.5, linestyle="--",
        )
        legend_handles.append(Line2D(
            [0], [0], color="#003049", linestyle="--", linewidth=1.5,
            label=f"Buffer {context.point_buffer_m}m",
        ))
        context_geometries.append(buffer_geom)

    if tree_geom is not None and not context.copa.empty:
        nearest = _nearest_crown_info(tree_geom, context.copa, context.arbol_id)
        if nearest is not None:
            nearest_id = nearest["arbol_id"]
            nearest_rows = context.copa[context.copa[context.copa_id_col].astype(str) == nearest_id]
            if not nearest_rows.empty:
                nearest_geom = nearest_rows.iloc[0].geometry
                gpd.GeoSeries([nearest_geom], crs=context.copa.crs).plot(
                    ax=ax, facecolor="none", edgecolor="#6A4C93", linewidth=1.5, linestyle=":",
                )
                legend_handles.append(Line2D(
                    [0], [0], color="#6A4C93", linestyle=":", linewidth=1.5,
                    label=f"Copa mas cercana ({nearest_id})",
                ))
                context_geometries.append(nearest_geom)

    return legend_handles, context_geometries


def export_tree_figure(
    arbol_id: str,
    copa: gpd.GeoDataFrame,
    arboles: gpd.GeoDataFrame,
    copa_id_col: str,
    *,
    figure_path: Path | None = None,
    point_buffer_m: float = DEFAULT_BUFFER_M,
) -> dict:
    """Render and save a contextual PNG for a reference tree."""
    arbol_id = str(arbol_id)
    arbol_match = arboles[arboles[ARBOLES_ID_COL].astype(str) == arbol_id]
    copa_match = copa[copa[copa_id_col].astype(str) == arbol_id]
    arbol_row = arbol_match.iloc[0] if not arbol_match.empty else None
    copa_row = copa_match.iloc[0] if not copa_match.empty else None

    if arbol_row is None and copa_row is None:
        raise ValueError(f"Tree ID {arbol_id} not found in Arboles or Copa")

    crown_geom = copa_row.geometry if copa_row is not None else None
    tree_geom = arbol_row.geometry if arbol_row is not None else None

    if crown_geom is None and tree_geom is None:
        return {"generated": False, "path": None, "reason": "missing_geometry"}

    out_path = figure_path or (DEFAULT_FIGURES_DIR / f"tree_{arbol_id}.png")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(7, 7))
    context = TreePlotContext(
        copa=copa,
        arboles=arboles,
        copa_id_col=copa_id_col,
        arbol_id=arbol_id,
        point_buffer_m=point_buffer_m,
    )
    legend_handles, context_geometries = _plot_tree_geometries(
        ax, crown_geom, tree_geom, context,
    )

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

    return {"generated": True, "path": str(out_path), "reason": None}
