"""Inspect a segmented tree by its global treeID from the pipeline.

Modos de uso:
  uv run python scripts/python/inspect_segmented_tree.py --tree-id 1234
  uv run python scripts/python/inspect_segmented_tree.py --tree-id 1234 --no-fig
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import laspy
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SEGMENTED_TILES_DIR = PROJECT_ROOT / "data" / "04_features" / "segmented_tiles"
TREES_GPKG = PROJECT_ROOT / "data" / "06_reporting" / "trees.gpkg"
SEG_FIGURES_DIR = PROJECT_ROOT / "outputs" / "figures" / "tree_inspection"
LAZ_CHUNK_SIZE = 100_000


def _load_segmented_tree_attrs(tree_id: int) -> tuple[dict, dict]:
    """Return (apex_attrs, crown_attrs) from trees.gpkg for the given treeID."""
    where_clause = f"treeID = {tree_id}"
    apices = gpd.read_file(TREES_GPKG, layer="apices", where=where_clause)
    crowns = gpd.read_file(TREES_GPKG, layer="crowns", where=where_clause)

    if apices.empty:
        total = len(gpd.read_file(TREES_GPKG, layer="apices", columns=["treeID"]))
        raise ValueError(f"treeID {tree_id} not found in trees.gpkg (total: {total})")

    apex = apices.iloc[0]
    crown = crowns.iloc[0]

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
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Collect all LAZ points for tree_id from segmented tiles. Returns (x, y, z, hag)."""
    xs, ys, zs, hags = [], [], [], []
    for tile_path in sorted(tiles_dir.glob("*.laz")):
        with laspy.open(tile_path) as reader:
            for chunk in reader.chunk_iterator(LAZ_CHUNK_SIZE):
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


def _render_xy_panel(ax, x, y, hag, apex, crown_geom) -> None:
    """Top-down XY view coloured by HAG."""
    sc = ax.scatter(x, y, c=hag, cmap="YlGn", s=1, alpha=0.8, vmin=0, vmax=hag.max())
    plt.colorbar(sc, ax=ax, label="HAG (m)", shrink=0.8)
    if crown_geom.geom_type == "Polygon":
        cx, cy = crown_geom.exterior.xy
        ax.plot(cx, cy, color="#C1121F", linewidth=1.5, label="Copa (hull)")
    ax.scatter([apex["apex_x"]], [apex["apex_y"]], c="#C1121F", s=100, zorder=6,
               marker="*", label="Ápice")
    ax.set_aspect("equal")
    ax.set_xlabel("X (m)")
    ax.set_ylabel("Y (m)")
    ax.set_title("Vista superior (XY)")
    ax.legend(fontsize=8)
    ax.ticklabel_format(useOffset=False, style="plain")


def _render_xz_panel(ax, x, y, hag, apex) -> None:
    """Side view XZ coloured by Y depth."""
    y_norm = (y - y.min()) / max(y.max() - y.min(), 1e-9)
    sc = ax.scatter(x, hag, c=y_norm, cmap="coolwarm", s=1, alpha=0.6)
    plt.colorbar(sc, ax=ax, shrink=0.8).set_label("Profundidad Y (norm.)")
    ax.axhline(apex["height_m"], color="#C1121F", linewidth=1.2, linestyle="--",
               label=f"Ápice {apex['height_m']:.1f} m")
    ax.axvline(apex["apex_x"], color="#C1121F", linewidth=0.8, linestyle=":", alpha=0.6)
    ax.set_xlabel("X (m)")
    ax.set_ylabel("HAG (m)")
    ax.set_title("Vista lateral (XZ)")
    ax.legend(fontsize=8)
    ax.ticklabel_format(useOffset=False, style="plain")


def _render_yz_panel(ax, x, y, hag, apex) -> None:
    """Side view YZ coloured by X depth."""
    x_norm = (x - x.min()) / max(x.max() - x.min(), 1e-9)
    sc = ax.scatter(y, hag, c=x_norm, cmap="coolwarm", s=1, alpha=0.6)
    plt.colorbar(sc, ax=ax, shrink=0.8).set_label("Profundidad X (norm.)")
    ax.axhline(apex["height_m"], color="#C1121F", linewidth=1.2, linestyle="--",
               label=f"Ápice {apex['height_m']:.1f} m")
    ax.axvline(apex["apex_y"], color="#C1121F", linewidth=0.8, linestyle=":", alpha=0.6)
    ax.set_xlabel("Y (m)")
    ax.set_ylabel("HAG (m)")
    ax.set_title("Vista lateral (YZ)")
    ax.legend(fontsize=8)
    ax.ticklabel_format(useOffset=False, style="plain")


def _render_hag_histogram(ax, hag, apex) -> None:
    """HAG histogram with apex and median lines."""
    ax.hist(hag, bins=40, color="#52B788", edgecolor="white", linewidth=0.3)
    ax.axvline(apex["height_m"], color="#C1121F", linewidth=1.5, linestyle="--",
               label=f"Ápice {apex['height_m']:.1f} m")
    median_hag = float(np.median(hag))
    ax.axvline(median_hag, color="#6A4C93", linewidth=1.2, linestyle=":",
               label=f"Mediana {median_hag:.1f} m")
    ax.set_xlabel("HAG (m)")
    ax.set_ylabel("Cantidad de puntos")
    ax.set_title("Distribución de alturas (HAG)")
    ax.legend(fontsize=8)
    stats_text = (
        f"min: {hag.min():.2f} m\nmax: {hag.max():.2f} m\n"
        f"mean: {hag.mean():.2f} m\nstd: {hag.std():.2f} m\n"
        f"p25: {float(np.percentile(hag, 25)):.2f} m\n"
        f"p75: {float(np.percentile(hag, 75)):.2f} m"
    )
    ax.text(0.97, 0.97, stats_text, transform=ax.transAxes,
            fontsize=7.5, va="top", ha="right",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.8))


def _export_segmented_tree_figure(
    tree_id: int,
    apex: dict,
    crown: dict,
    x: np.ndarray,
    y: np.ndarray,
    hag: np.ndarray,
    figure_path: Path,
) -> None:
    """4-panel figure (2x2): top-down XY, side XZ, side YZ, HAG histogram."""
    fig = plt.figure(figsize=(16, 12))
    fig.suptitle(
        f"Árbol segmentado  ID={tree_id}  |  h={apex['height_m']:.1f} m  |  "
        f"A={crown['area_m2']:.0f} m²  |  {apex['n_points']:,} pts",
        fontsize=13,
    )
    _render_xy_panel(fig.add_subplot(2, 2, 1), x, y, hag, apex, crown["geometry"])
    _render_xz_panel(fig.add_subplot(2, 2, 2), x, y, hag, apex)
    _render_yz_panel(fig.add_subplot(2, 2, 3), x, y, hag, apex)
    _render_hag_histogram(fig.add_subplot(2, 2, 4), hag, apex)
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect a segmented tree by treeID")
    parser.add_argument("--tree-id", type=int, required=True,
                        help="treeID global del pipeline")
    parser.add_argument("--no-fig", action="store_true",
                        help="Omitir generación de figura")
    parser.add_argument("--figure-path", type=Path, default=None,
                        help="Optional output PNG path")
    args = parser.parse_args()

    result = inspect_segmented_tree(
        tree_id=args.tree_id,
        export_figure=not args.no_fig,
        figure_path=args.figure_path,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
