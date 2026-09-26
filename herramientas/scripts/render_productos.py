#!/usr/bin/env python3
"""Mapas temáticos LiDAR estilo profesional INTA/CONAE.

Productos:
  - chm_map: CHM con copas rellenas por clase + relieve fusionado + leyenda + escala + norte
  - dsm_hillshade: relieve DSM con copas rellenas por clase

Estilo: paleta profesional, escala gráfica, norte, leyenda con conteos, tipografía limpia.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

RPT = Path("forest_lidar_pipeline/data/06_reporting")
FEAT = Path("forest_lidar_pipeline/data/04_features")
GRUPO_COLORS = {"Dominante": "#1b7d32", "Subdominante": "#e65c00"}
ESPECIE_COLORS = {
    "SCLO": "#1b7d32", "HAIM": "#2e7d32", "ASQU": "#e65c00",
    "ANCO": "#f57c00", "CAPA": "#ffb300",
}

ESPECIE_LABEL = {
    "SCLO": "Schinopsis lorentzii (quebracho colorado)",
    "HAIM": "Handroanthus impetiginosus (lapacho rosado)",
    "ASQU": "Aspidosperma quebracho-blanco",
    "ANCO": "Anadenanthera colubrina (cebil)",
    "CAPA": "Calycophyllum multiflorum (palo blanco)",
}


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Mapas temáticos LiDAR estilo profesional")
    ap.add_argument("--tile", default="IA_LIDAR_Data_001_tile_001_003")
    ap.add_argument("--level", choices=["grupo", "especie"], default="grupo")
    ap.add_argument("--products", nargs="+", choices=["chm_map", "dsm_hillshade"],
                    default=["chm_map", "dsm_hillshade"])
    ap.add_argument("--output-dir", default="visuales")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--data-dir", default=str(RPT))
    ap.add_argument("--feat-dir", default=str(FEAT))
    return ap.parse_args(argv)


def load_tile(feat_dir, tile):
    import rasterio
    dsm_p = Path(feat_dir) / "dsm" / f"{tile}_dsm.tif"
    dtm_p = Path(feat_dir) / "dtm" / f"{tile}_dtm.tif"
    for p in (dsm_p, dtm_p):
        if not p.exists():
            sys.exit(f"error: falta {p}")
    with rasterio.open(dsm_p) as src:
        dsm = src.read(1).astype(float)
        transform, crs, bounds = src.transform, src.crs, src.bounds
    with rasterio.open(dtm_p) as src:
        dtm = src.read(1).astype(float)
    chm = np.clip(dsm - dtm, 0, None)
    return chm, dsm, transform, crs, bounds


def load_vectors(data_dir, level, bounds):
    import geopandas as gpd
    trees_p = Path(data_dir) / "trees.gpkg"
    spec_name = "species_predictions.gpkg" if level == "grupo" else "species_predictions_especie.gpkg"
    spec_p = Path(data_dir) / spec_name
    for p in (trees_p, spec_p):
        if not p.exists():
            sys.exit(f"error: falta {p}")
    xmin, ymin, xmax, ymax = bounds.left, bounds.bottom, bounds.right, bounds.top
    crowns = gpd.read_file(trees_p, layer="crowns", bbox=(xmin, ymin, xmax, ymax))
    try:
        spec = gpd.read_file(spec_p, layer="predictions", bbox=(xmin, ymin, xmax, ymax))
    except Exception:
        spec = gpd.read_file(spec_p, bbox=(xmin, ymin, xmax, ymax))
    return crowns, spec


def colors_for(spec, level):
    import matplotlib.pyplot as plt
    if level == "grupo":
        return [GRUPO_COLORS.get(v, "#777777") for v in spec["predicted_species"]], GRUPO_COLORS
    cmap = plt.get_cmap("tab10")
    cats = sorted(spec["predicted_species"].unique())
    lut = {c: cmap(i % 10) for i, c in enumerate(cats)}
    return [lut[v] for v in spec["predicted_species"]], lut


def style_axes(ax, title, subtitle, crs_note="EPSG:5346"):
    ax.set_title(title, fontsize=13, fontweight="bold", loc="left", pad=10)
    ax.text(0.0, 1.02, subtitle, transform=ax.transAxes, fontsize=9, color="#555555",
            ha="left", va="bottom")
    ax.set_axis_off()
    ax.set_facecolor("#f2f2f2")
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_edgecolor("#333333")
        spine.set_linewidth(1.2)


def add_scalebar(ax, extent, length_m=50):
    from matplotlib.patches import Rectangle
    xmin, xmax, ymin, ymax = extent
    x0, y0 = xmin + (xmax - xmin) * 0.03, ymin + (ymax - ymin) * 0.04
    ax.add_patch(Rectangle((x0, y0), length_m, (ymax - ymin) * 0.008,
                           facecolor="black", edgecolor="white", linewidth=0.8, zorder=5))
    ax.text(x0 + length_m / 2, y0 + (ymax - ymin) * 0.02, f"{length_m} m",
            ha="center", va="bottom", fontsize=8, zorder=5,
            bbox=dict(facecolor="white", edgecolor="none", pad=1.5, alpha=0.85))


def add_north(ax):
    ax.annotate("N", xy=(0.96, 0.10), xytext=(0.96, 0.05), xycoords="axes fraction",
                ha="center", va="center", fontsize=11, fontweight="bold",
                arrowprops=dict(arrowstyle="-|>", color="black", lw=1.5),
                bbox=dict(facecolor="white", edgecolor="black", boxstyle="circle,pad=0.35", alpha=0.9))


def class_legend(ax, lut, counts=None):
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    if counts:
        handles = [Patch(facecolor=c, edgecolor="black", linewidth=0.6,
                         label=f"{k} (n={counts.get(k, 0)})")
                   for k, c in sorted(lut.items())]
    else:
        handles = [Line2D([0], [0], marker="o", color="w", markerfacecolor=c,
                          markeredgecolor="black", markersize=8, label=k)
                   for k, c in sorted(lut.items())]
    leg = ax.legend(handles=handles, title="Clase predicha", loc="upper right",
                    fontsize=8, title_fontsize=9, framealpha=0.94, edgecolor="#333333")
    leg.get_frame().set_linewidth(0.8)


def hillshade(arr, azdeg=315, altdeg=45):
    az, alt = np.radians(azdeg), np.radians(altdeg)
    dy, dx = np.gradient(arr)
    slope = np.pi / 2 - np.arctan(np.hypot(dx, dy))
    aspect = np.arctan2(-dx, dy)
    shaded = np.sin(alt) * np.sin(slope) + np.cos(alt) * np.cos(slope) * np.cos(az - aspect)
    return np.clip(shaded, 0, 1)


def relief_blend(values, vmin, vmax, cmap_name="viridis", shade_strength=0.55):
    """Tintura de elevación fusionada con sombreado: aspecto de mapa LiDAR profesional."""
    import numpy as np
    import matplotlib.pyplot as plt
    norm = np.clip((np.nan_to_num(values) - vmin) / max(vmax - vmin, 1e-9), 0, 1)
    rgb = plt.get_cmap(cmap_name)(norm)[..., :3]
    shade = hillshade(np.nan_to_num(values))[..., None]
    return np.clip(rgb * (1 - shade_strength + shade_strength * shade), 0, 1)


def main(argv=None):
    args = parse_args(argv)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    data_dir = Path(args.data_dir)
    feat_dir = Path(args.feat_dir)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    chm, dsm, transform, crs, bounds = load_tile(feat_dir, args.tile)
    crowns, spec = load_vectors(data_dir, args.level, bounds)
    extent = [bounds.left, bounds.right, bounds.bottom, bounds.top]
    cols, lut = colors_for(spec, args.level)
    subtitle = f"{args.tile} · {len(spec)} árboles · {crs.to_string() if crs else 'EPSG:5346'}"

    made = []
    if "chm_map" in args.products:
        vmax = float(np.nanpercentile(chm, 99)) if np.any(~np.isnan(chm)) else 1.0
        vmax = max(vmax, 0.5)
        fig, ax = plt.subplots(figsize=(10, 10.5))
        ax.imshow(relief_blend(chm, 0, vmax), extent=extent, origin="upper")
        if not crowns.empty and not spec.empty:
            merged = crowns.merge(spec[["treeID", "predicted_species"]], on="treeID", how="left")
            for cls, sub in merged.groupby("predicted_species", dropna=False):
                color = dict(lut).get(cls, "#777777") if isinstance(cls, str) else "#777777"
                sub.plot(ax=ax, facecolor=color, edgecolor="black", linewidth=0.4,
                         alpha=0.55, zorder=3)
        style_axes(ax, "Altura de copas (CHM) con predicción por árbol", subtitle)
        sm = plt.cm.ScalarMappable(cmap="viridis", norm=plt.Normalize(vmin=0, vmax=vmax))
        cbar = fig.colorbar(sm, ax=ax, shrink=0.82, pad=0.02)
        cbar.set_label("Altura sobre el suelo (m)", fontsize=9)
        class_legend(ax, lut, spec["predicted_species"].value_counts().to_dict())
        add_scalebar(ax, extent)
        add_north(ax)
        p = out_dir / f"{args.tile}_{args.level}_chm_map.png"
        fig.savefig(p, dpi=args.dpi, bbox_inches="tight")
        plt.close(fig)
        made.append(p)

    if "dsm_hillshade" in args.products:
        fig, ax = plt.subplots(figsize=(10, 10.5))
        shade = hillshade(np.nan_to_num(dsm))[..., None]
        ax.imshow(np.repeat(shade, 3, axis=2), cmap="gray", extent=extent, origin="upper")
        if not crowns.empty and not spec.empty:
            merged = crowns.merge(spec[["treeID", "predicted_species"]], on="treeID", how="left")
            for cls, sub in merged.groupby("predicted_species", dropna=False):
                color = dict(lut).get(cls, "#777777") if isinstance(cls, str) else "#777777"
                sub.plot(ax=ax, facecolor=color, edgecolor="white", linewidth=0.4,
                         alpha=0.6, zorder=3)
        if not spec.empty:
            ax.scatter(spec.geometry.x, spec.geometry.y, c="black", s=8,
                       edgecolors="white", linewidths=0.4, zorder=4)
        style_axes(ax, "Relieve del dosel (DSM) con copas por clase", subtitle)
        class_legend(ax, lut, spec["predicted_species"].value_counts().to_dict())
        add_scalebar(ax, extent)
        add_north(ax)
        p = out_dir / f"{args.tile}_{args.level}_dsm_hillshade.png"
        fig.savefig(p, dpi=args.dpi, bbox_inches="tight")
        plt.close(fig)
        made.append(p)

    for p in made:
        print(f"escrito: {p}")


if __name__ == "__main__":
    main()