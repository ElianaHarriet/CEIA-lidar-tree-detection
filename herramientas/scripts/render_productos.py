#!/usr/bin/env python3
"""Mapas temáticos LiDAR para inventario y campo (estilo operativo).

Productos:
  - chm_map: altura de copas fusionada con sombreado + copas por clase
  - dsm_hillshade: relieve del dosel fusionado con sombreado + copas por clase

Ambos comparten un mismo sistema cartográfico: marco con coordenadas, CRS,
escala gráfica graduada, norte, leyenda con conteos, encabezado y pie con fuente.

Dependencias de render: rasterio, geopandas, matplotlib.
Opcionales: mapclassify (cortes Fisher-Jenks en la leyenda), matplotlib-scalebar
(escala grafica) y matplotlib-map-utils (norte). Si no estan, el script cae a
equivalentes construidos internamente y el resultado sigue siendo utilizable.

Uso:
  uv run --with rasterio --with geopandas --with matplotlib --with mapclassify \\
      --with matplotlib-scalebar --with matplotlib-map-utils \\
      python herramientas/scripts/render_productos.py \\
      --tile IA_LIDAR_Data_001_tile_001_003 --level grupo \\
      --products chm_map dsm_hillshade --output-dir visuales
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import FEAT, GRUPO_COLORS, RPT  # noqa: E402

GRUPO_LABEL = {"Dominante": "Dominante", "Subdominante": "Subdominante"}

ESPECIE_COLORS = {
    "SCLO": "#2d6a4f", "HAIM": "#5a9367", "ASQU": "#8fbc8f",
    "ANCO": "#c98a4b", "CAPA": "#a4674a",
}
ESPECIE_LABEL = {
    "SCLO": "Schinopsis lorentzii (quebracho colorado)",
    "HAIM": "Handroanthus impetiginosus (lapacho rosado)",
    "ASQU": "Aspidosperma quebracho-blanco",
    "ANCO": "Anadenanthera colubrina (cebil)",
    "CAPA": "Calycophyllum multiflorum (palo blanco)",
}

CHM_RAMP = ["#f2efe6", "#e3dcc8", "#cfc4a5", "#b8a97f", "#9c8b5f", "#7d6c45", "#5c4e2f"]
DSM_RAMP = ["#e9efe0", "#cdd9bc", "#adc294", "#c9b458", "#b3853f", "#8a5a2b", "#5c3a1e"]

INK = "#1a1a1a"
MUTED = "#5a5a5a"
FAINT = "#7a7a7a"
PANEL = "#f7f7f4"


def parse_args(argv=None):
    ap = argparse.ArgumentParser(
        description="Mapas temáticos LiDAR (operativo) con escala, norte y leyenda")
    ap.add_argument("--tile", default="IA_LIDAR_Data_001_tile_001_003",
                    help="nombre de la tesela, sin sufijos _dsm/_dtm")
    ap.add_argument("--level", choices=["grupo", "especie"], default="grupo")
    ap.add_argument("--products", nargs="+", choices=["chm_map", "dsm_hillshade"],
                    default=["chm_map", "dsm_hillshade"])
    ap.add_argument("--output-dir", default="visuales")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--azimuth", type=float, default=315.0, help="azimut del sol (deg)")
    ap.add_argument("--altitude", type=float, default=50.0, help="altura del sol (deg)")
    ap.add_argument("--data-dir", default=str(RPT))
    ap.add_argument("--feat-dir", default=str(FEAT))
    ap.add_argument("--list-tiles", action="store_true",
                    help="Listar teselas renderizables y salir")
    return ap.parse_args(argv)


def list_tiles(feat_dir):
    """Teselas con DSM y DTM, que es lo que exige un render.

    No alcanza con mirar 04_features/dsm/: hay mas DSM que DTM, y las teselas
    sin DTM fallan al restar.
    """
    dsm_dir = Path(feat_dir) / "dsm"
    dtm_dir = Path(feat_dir) / "dtm"
    if not dsm_dir.exists():
        sys.exit(f"error: no existe {dsm_dir} (corre el pipeline o pasa --feat-dir)")
    dsm = {p.name[: -len("_dsm.tif")] for p in dsm_dir.glob("*_dsm.tif")}
    dtm = {p.name[: -len("_dtm.tif")] for p in dtm_dir.glob("*_dtm.tif")} \
        if dtm_dir.exists() else set()
    ok = sorted(dsm & dtm)
    faltan = sorted(dsm - dtm)
    print(f"renderizables: {len(ok)} de {len(dsm)} teselas con DSM")
    if faltan:
        print(f"sin DTM (no renderizables): {len(faltan)}")
        for t in faltan:
            print(f"  {t}")
    return ok


def load_tile(feat_dir, tile):
    """Lee DSM y DTM de la tesela y enmascara nodata antes de restar."""
    import numpy as np
    import rasterio
    dsm_p = Path(feat_dir) / "dsm" / f"{tile}_dsm.tif"
    dtm_p = Path(feat_dir) / "dtm" / f"{tile}_dtm.tif"
    for p in (dsm_p, dtm_p):
        if not p.exists():
            sys.exit(f"error: falta {p}")
    with rasterio.open(dsm_p) as src:
        dsm = src.read(1).astype(float)
        nod = -9999.0 if src.nodata is None else float(src.nodata)
        transform, crs, bounds, res = src.transform, src.crs, src.bounds, src.res
    with rasterio.open(dtm_p) as src:
        dtm = src.read(1).astype(float)
    valid = np.isfinite(dsm) & np.isfinite(dtm) & (dsm > nod + 1) & (dtm > nod + 1)
    if not valid.any():
        sys.exit(f"error: {tile} no tiene celdas válidas")
    chm = np.where(valid, np.clip(dsm - dtm, 0.0, None), np.nan)
    dsm_clean = np.where(valid, dsm, np.nan)
    return chm, dsm_clean, transform, crs, bounds, res


def load_vectors(data_dir, level, bounds):
    import geopandas as gpd
    trees_p = Path(data_dir) / "trees.gpkg"
    spec_p = Path(data_dir) / (
        "species_predictions.gpkg" if level == "grupo"
        else "species_predictions_especie.gpkg")
    for p in (trees_p, spec_p):
        if not p.exists():
            sys.exit(f"error: falta {p}")
    bbox = (bounds.left, bounds.bottom, bounds.right, bounds.top)
    crowns = gpd.read_file(trees_p, layer="crowns", bbox=bbox)
    try:
        spec = gpd.read_file(spec_p, layer="predictions", bbox=bbox)
    except Exception:
        spec = gpd.read_file(spec_p, bbox=bbox)
    merged = crowns.merge(spec[["treeID", "predicted_species"]], on="treeID", how="left")
    return merged, spec


def palette_for(level, values):
    if level == "grupo":
        base = GRUPO_COLORS
    else:
        base = ESPECIE_COLORS
    uniq = sorted({v for v in values if isinstance(v, str)})
    lut = {v: base[v] for v in uniq if v in base}
    lut.update({v: "#8a8a8a" for v in uniq if v not in base})
    labels = {v: (ESPECIE_LABEL.get(v, v) if level == "especie" else GRUPO_LABEL.get(v, v))
              for v in lut}
    if level == "especie":
        # Una especie que no este en la paleta significa que el modelo predijo
        # una clase que el pipeline no documenta. Se avisa en vez de dibujarla
        # en gris sin explicacion.
        desconocidas = [v for v in lut if v not in ESPECIE_COLORS]
        if desconocidas:
            print(f"aviso: especies sin color definido: {desconocidas}",
                  file=sys.stderr)
    return lut, labels


def ramp(name):
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list(name, CHM_RAMP if name == "chm" else DSM_RAMP)


def hillshade(arr, azimuth=315.0, altitude=50.0, vert_exag=1.6):
    import numpy as np
    a = np.where(np.isfinite(arr), arr, np.nanmin(arr))
    dy, dx = np.gradient(a * vert_exag)
    slope = np.pi / 2 - np.arctan(np.hypot(dx, dy))
    aspect = np.arctan2(-dx, dy)
    az, alt = np.radians(azimuth), np.radians(altitude)
    shaded = np.sin(alt) * np.sin(slope) + np.cos(alt) * np.cos(slope) * np.cos(az - aspect)
    return np.clip(shaded, 0.0, 1.0)


def shaded_rgb(values, cmap, vmin, vmax, azimuth, altitude, shade_mix=0.55):
    import numpy as np
    from matplotlib.colors import Normalize
    norm = Normalize(vmin=vmin, vmax=vmax)
    filled = np.where(np.isfinite(values), values, vmin)
    rgb = cmap(norm(filled))[..., :3]
    shade = hillshade(values, azimuth, altitude)[..., None]
    return np.clip(rgb * (1.0 - shade_mix + shade_mix * shade), 0.0, 1.0), norm


def colorbar_ticks(values, k=5):
    """Cortes Fisher-Jenks redondeados a multiplos legibles para la barra de color."""
    import numpy as np
    vals = values[np.isfinite(values)]
    vals = vals[vals > 0.5]
    hi = float(np.nanpercentile(vals, 98)) if vals.size >= 20 else 0.0
    if hi > 0:
        try:
            import mapclassify
            bins = np.asarray(mapclassify.FisherJenks(vals, k=k).bins, dtype=float)
            if bins.size:
                hi = float(bins[-1])
        except Exception:
            pass
    if hi <= 0:
        finite = values[np.isfinite(values)]
        hi = float(np.nanmax(finite)) if finite.size else 1.0
    step = max(round(hi / k), 0.5)
    ticks = [round(step * i, 1) for i in range(1, k + 1) if step * i < hi]
    return ticks or [round(hi, 1)]


def add_scalebar(ax, width_m, length_frac=0.22):
    """Escala gráfica graduada con longitud redondeada (1-2-5)."""
    import numpy as np
    target = width_m * length_frac
    mag = 10 ** np.floor(np.log10(max(target, 1e-6)))
    length = mag * 10
    for mult in (1, 2, 2.5, 5, 10):
        if mag * mult >= target:
            length = mag * mult
            break
    try:
        from matplotlib_scalebar.scalebar import ScaleBar
        ax.add_artist(ScaleBar(
            1, units="m", fixed_value=length, fixed_units="m", location="lower left",
            box_alpha=0.88, box_color=PANEL, color=INK, border_pad=0.5, sep=3,
            font_properties={"size": 7.5}))
        return
    except Exception:
        pass
    from matplotlib.patches import Rectangle
    x0 = ax.get_xlim()[0] + width_m * 0.04
    y0 = ax.get_ylim()[0] + (ax.get_ylim()[1] - ax.get_ylim()[0]) * 0.035
    h = (ax.get_ylim()[1] - ax.get_ylim()[0]) * 0.006
    ax.add_patch(Rectangle((x0, y0), length / 2, h, facecolor=INK,
                           edgecolor=INK, linewidth=0.6, zorder=6))
    ax.add_patch(Rectangle((x0 + length / 2, y0), length / 2, h, facecolor="white",
                           edgecolor=INK, linewidth=0.6, zorder=6))
    ax.text(x0, y0 + h * 2.2, "0", ha="center", va="bottom", fontsize=7, zorder=6)
    ax.text(x0 + length, y0 + h * 2.2, f"{length:g} m", ha="center", va="bottom",
            fontsize=7, zorder=6)


def add_north(ax, crs):
    """Norte cartográfico; usa matplotlib-map-utils si está disponible."""
    try:
        from matplotlib_map_utils.north_arrows import NorthArrow
        ax.add_artist(NorthArrow(
            ax=ax, loc="upper right", scale=0.085,
            rotation={"crs": crs} if crs is not None else 0,
            facecolor=PANEL, edgecolor=INK, linewidth=0.9))
        return
    except Exception:
        pass
    ax.annotate("N", xy=(0.955, 0.955), xytext=(0.955, 0.865),
                xycoords="axes fraction", textcoords="axes fraction",
                ha="center", va="center", fontsize=9, fontweight="bold", color=INK,
                arrowprops=dict(arrowstyle="-|>,head_width=0.2,head_length=0.45",
                                color=INK, lw=1.1), zorder=6)


def frame_map(ax, extent, crs):
    ax.set_xlim(extent.left, extent.right)
    ax.set_ylim(extent.bottom, extent.top)
    ax.set_aspect("equal")
    ax.set_facecolor("white")
    for sp in ax.spines.values():
        sp.set_visible(True)
        sp.set_color(INK)
        sp.set_linewidth(0.9)
    ax.tick_params(direction="out", length=3, width=0.7, colors=INK, labelsize=7.5)
    ax.set_xlabel("Easting (m)", fontsize=7.5, color=INK)
    ax.set_ylabel("Northing (m)", fontsize=7.5, color=INK)
    ax.text(0.5, -0.085, f"CRS: {crs.to_string() if crs is not None else 'desconocido'}",
            transform=ax.transAxes, ha="center", va="top", fontsize=6.8, color=FAINT)


def draw_crowns(ax, merged, lut, filled=True, alpha=0.6):
    for cls, sub in merged.groupby("predicted_species", dropna=True):
        color = lut.get(cls, "#8a8a8a")
        sub.plot(ax=ax, facecolor=color if filled else "none",
                 edgecolor="white" if filled else INK,
                 linewidth=0.35, alpha=alpha if filled else 0.85, zorder=3)


def add_legend(ax, lut, labels, counts, title):
    from matplotlib.patches import Patch
    order = sorted(lut, key=lambda k: (-int(counts.get(k, 0)), k))
    handles = [Patch(facecolor=lut[k], edgecolor=INK, linewidth=0.6,
                     label=f"{labels[k]}  (n={int(counts.get(k, 0))})")
               for k in order]
    leg = ax.legend(handles=handles, title=title, loc="upper left",
                    bbox_to_anchor=(0.0, -0.075), fontsize=7.5, title_fontsize=8,
                    frameon=True, framealpha=0.95, edgecolor=INK, borderpad=0.7,
                    labelspacing=0.5, handlelength=1.4, handletextpad=0.7)
    leg.get_frame().set_linewidth(0.7)
    leg.get_frame().set_facecolor("white")


def new_figure():
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(9.0, 9.9))
    gs = fig.add_gridspec(1, 2, width_ratios=[1, 0.04], left=0.078, right=0.90,
                          top=0.895, bottom=0.115, wspace=0.045)
    return fig, fig.add_subplot(gs[0]), fig.add_subplot(gs[1])


def add_header(fig, title, subtitle):
    fig.text(0.035, 0.972, title, ha="left", va="top", fontsize=13,
             fontweight="bold", color=INK)
    fig.text(0.035, 0.940, subtitle, ha="left", va="top", fontsize=8.5, color=MUTED)


def add_footer(fig, text):
    fig.text(0.035, 0.022, text, ha="left", va="bottom", fontsize=6.8, color=FAINT)


def main(argv=None):
    args = parse_args(argv)
    if args.list_tiles:
        list_tiles(args.feat_dir)
        return
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    chm, dsm, _transform, crs, bounds, res = load_tile(args.feat_dir, args.tile)
    merged, spec = load_vectors(args.data_dir, args.level, bounds)
    lut, labels = palette_for(args.level, spec["predicted_species"])
    counts = spec["predicted_species"].value_counts().to_dict()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    extent = [bounds.left, bounds.right, bounds.bottom, bounds.top]
    width_m = bounds.right - bounds.left
    subtitle = (f"{len(spec)} árboles · {width_m:.0f} × "
                f"{bounds.top - bounds.bottom:.0f} m · resolución {res[0]:.0f} m · "
                f"sombreado {args.azimuth:.0f}°/{args.altitude:.0f}°")
    legend_title = "Predicción (grupo)" if args.level == "grupo" else "Predicción (especie)"
    source = "CEIA FIUBA / INTA Yuto · fuente: forest_lidar_pipeline · MDT/CHM derivados de LiDAR"

    made = []
    if "chm_map" in args.products:
        fig, ax, cax = new_figure()
        cmap = ramp("chm")
        vmax = float(np.nanpercentile(chm, 98))
        rgb, norm = shaded_rgb(chm, cmap, 0.0, max(vmax, 0.5),
                               args.azimuth, args.altitude, shade_mix=0.5)
        rgb[np.isnan(chm)] = 1.0
        ax.imshow(rgb, extent=extent, origin="upper", interpolation="bilinear", zorder=1)
        draw_crowns(ax, merged, lut, filled=True, alpha=0.55)
        ax.scatter(spec.geometry.x, spec.geometry.y, s=3.5, c=INK,
                   edgecolors="none", zorder=4, alpha=0.6)
        frame_map(ax, bounds, crs)
        add_scalebar(ax, width_m)
        add_north(ax, crs)
        cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap), cax=cax)
        cb.set_ticks(colorbar_ticks(chm))
        cb.ax.tick_params(labelsize=7.5, colors=INK, length=3, width=0.7)
        cb.outline.set_linewidth(0.7)
        cb.outline.set_color(INK)
        cb.set_label("Altura sobre el suelo (m)", fontsize=8.5, color=INK, labelpad=8)
        add_legend(ax, lut, labels, counts, legend_title)
        add_header(fig, f"Altura de copas y composición por {args.level} — {args.tile}",
                   subtitle)
        add_footer(fig, source)
        p = out_dir / f"{args.tile}_{args.level}_chm_map.png"
        fig.savefig(p, dpi=args.dpi, facecolor="white")
        plt.close(fig)
        made.append(p)

    if "dsm_hillshade" in args.products:
        fig, ax, cax = new_figure()
        cmap = ramp("dsm")
        z = dsm - np.nanmin(dsm)
        lo = float(np.nanpercentile(z, 2))
        hi = float(np.nanpercentile(z, 99))
        rgb, norm = shaded_rgb(z, cmap, lo, max(hi, lo + 0.5),
                               args.azimuth, args.altitude, shade_mix=0.6)
        rgb[np.isnan(z)] = 1.0
        ax.imshow(rgb, extent=extent, origin="upper", interpolation="bilinear", zorder=1)
        draw_crowns(ax, merged, lut, filled=True, alpha=0.62)
        ax.scatter(spec.geometry.x, spec.geometry.y, s=3.5, c=INK,
                   edgecolors="none", zorder=4, alpha=0.65)
        frame_map(ax, bounds, crs)
        add_scalebar(ax, width_m)
        add_north(ax, crs)
        cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap), cax=cax)
        cb.outline.set_linewidth(0.7)
        cb.outline.set_color(INK)
        cb.ax.tick_params(labelsize=7.5, colors=INK, length=3, width=0.7)
        cb.set_label("Cota sobre el nivel del mar (m)", fontsize=8.5, color=INK, labelpad=8)
        add_legend(ax, lut, labels, counts, legend_title)
        add_header(fig, f"Relieve del dosel y cobertura arbórea — {args.tile}", subtitle)
        add_footer(fig, source + " · puntos = ápice de copa")
        p = out_dir / f"{args.tile}_{args.level}_dsm_hillshade.png"
        fig.savefig(p, dpi=args.dpi, facecolor="white")
        plt.close(fig)
        made.append(p)

    for p in made:
        print(f"escrito: {p}")
    if not made:
        sys.exit("error: ningún producto generado")


if __name__ == "__main__":
    main()
