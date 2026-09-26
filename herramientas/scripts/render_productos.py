#!/usr/bin/env python3
"""Genera productos visuales desde resultados del pipeline (reutilizable).

Productos: chm_copas (CHM = DSM-DTM con copas y ápices por clase) y
dsm_relieve (sombreado del DSM con ápices). Parametrizable por tesela,
nivel taxonómico y salida. Salidas PNG, no se commitean salvo ejemplos.

Uso:
  uv run --with rasterio --with geopandas --with matplotlib python \\
    herramientas/scripts/render_productos.py --tile IA_LIDAR_Data_001_tile_000_002 \\
    --level grupo --output-dir /tmp/visuales
"""
import argparse
import sys
from pathlib import Path

RPT = Path("forest_lidar_pipeline/data/06_reporting")
FEAT = Path("forest_lidar_pipeline/data/04_features")
GRUPO_COLORS = {"Dominante": "#2e7d32", "Subdominante": "#ef6c00"}


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Render de productos visuales desde resultados")
    ap.add_argument("--tile", default="IA_LIDAR_Data_001_tile_000_002")
    ap.add_argument("--level", choices=["grupo", "especie"], default="grupo")
    ap.add_argument("--products", nargs="+", choices=["chm_copas", "dsm_relieve"],
                    default=["chm_copas", "dsm_relieve"])
    ap.add_argument("--output-dir", default="visuales")
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--data-dir", default=str(RPT))
    ap.add_argument("--feat-dir", default=str(FEAT))
    return ap.parse_args(argv)


def load_tile(feat_dir, tile):
    import rasterio
    dsm_p = feat_dir / "dsm" / f"{tile}_dsm.tif"
    dtm_p = feat_dir / "dtm" / f"{tile}_dtm.tif"
    for p in (dsm_p, dtm_p):
        if not p.exists():
            sys.exit(f"error: falta {p}")
    with rasterio.open(dsm_p) as src:
        dsm = src.read(1).astype(float)
        transform, crs, bounds = src.transform, src.crs, src.bounds
    with rasterio.open(dtm_p) as src:
        dtm = src.read(1).astype(float)
    import numpy as np
    chm = np.clip(dsm - dtm, 0, None)
    return chm, dsm, transform, crs, bounds


def load_vectors(data_dir, level, bounds):
    import geopandas as gpd
    trees_p = data_dir / "trees.gpkg"
    spec_name = "species_predictions.gpkg" if level == "grupo" else "species_predictions_especie.gpkg"
    spec_p = data_dir / spec_name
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
        return [GRUPO_COLORS.get(v, "#777777") for v in spec["predicted_species"]]
    cmap = plt.get_cmap("tab10")
    cats = sorted(spec["predicted_species"].unique())
    lut = {c: cmap(i % 10) for i, c in enumerate(cats)}
    return [lut[v] for v in spec["predicted_species"]]


def hillshade(arr, azdeg=315, altdeg=45):
    import numpy as np
    az, alt = np.radians(azdeg), np.radians(altdeg)
    dy, dx = np.gradient(arr)
    slope = np.pi / 2 - np.arctan(np.hypot(dx, dy))
    aspect = np.arctan2(-dx, dy)
    shaded = np.sin(alt) * np.sin(slope) + np.cos(alt) * np.cos(slope) * np.cos(az - aspect)
    return np.clip(shaded, 0, 1)


def main(argv=None):
    args = parse_args(argv)

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    data_dir, feat_dir = Path(args.data_dir), Path(args.feat_dir)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    chm, dsm, transform, crs, bounds = load_tile(feat_dir, args.tile)
    crowns, spec = load_vectors(data_dir, args.level, bounds)
    extent = [bounds.left, bounds.right, bounds.bottom, bounds.top]
    cols = colors_for(spec, args.level)

    made = []
    if "chm_copas" in args.products:
        fig, ax = plt.subplots(figsize=(10, 10))
        ax.imshow(chm, cmap="viridis", extent=extent, origin="upper")
        if not crowns.empty:
            crowns.boundary.plot(ax=ax, color="white", linewidth=0.6)
        if not spec.empty:
            ax.scatter(spec.geometry.x, spec.geometry.y, c=cols, s=12, edgecolors="black", linewidths=0.3)
        ax.set_title(f"{args.tile} — CHM con copas y ápices ({args.level}, n={len(spec)})")
        ax.set_axis_off()
        p = out_dir / f"{args.tile}_{args.level}_chm_copas.png"
        fig.savefig(p, dpi=args.dpi, bbox_inches="tight")
        plt.close(fig)
        made.append(p)

    if "dsm_relieve" in args.products:
        fig, ax = plt.subplots(figsize=(10, 10))
        ax.imshow(hillshade(np.nan_to_num(dsm)), cmap="gray", extent=extent, origin="upper")
        if not spec.empty:
            ax.scatter(spec.geometry.x, spec.geometry.y, c=cols, s=12, edgecolors="white", linewidths=0.3)
        ax.set_title(f"{args.tile} — relieve DSM con ápices ({args.level}, n={len(spec)})")
        ax.set_axis_off()
        p = out_dir / f"{args.tile}_{args.level}_dsm_relieve.png"
        fig.savefig(p, dpi=args.dpi, bbox_inches="tight")
        plt.close(fig)
        made.append(p)

    for p in made:
        print(f"escrito: {p}")


if __name__ == "__main__":
    main()
