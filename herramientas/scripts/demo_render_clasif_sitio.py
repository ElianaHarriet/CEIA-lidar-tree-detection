#!/usr/bin/env python3
"""Clip de la demo: asignación Dominante/Codominante sobre el mapa completo.

Sobre el CHM global del sitio, las 2.442 copas se van llenando de color con
un barrido diagonal NW→SE (mismo barrido que el barrido de lectura del
pipeline) y los apices se marcan con el color predicho (estilo QGIS: punto
con borde negro). Sin leyenda: se agrega a mano en el montaje final.

  - Los colores salen de la paleta canónica GRUPO_COLORS (_common.py), la
    misma del mapa impreso y del .qml de QGIS.
  - Relleno de copa en cubetas de opacidad: 8 compuestos por frame en vez
    de 2.442, sin perder el fade individual.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_clasif_sitio.py --test
  uv run python ../herramientas/scripts/demo_render_clasif_sitio.py
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import GRUPO_COLORS, GRUPO_ORDEN  # noqa: E402
from demo_render_chm import (APEX_R, BG_RGB, CROWN_LINE, CROWN_W,  # noqa: E402
                             FFMPEG, organic_ring)
from demo_render_chm_sitio import CHM_RES, build_site_chm  # noqa: E402
from demo_render_nube import smoothstep  # noqa: E402

FILL_IN = 30        # arranque del barrido de coloreo
FILL_OUT = 150      # fin del barrido (todas las copas pintadas)
FILL_DUR = 18       # frames que tarda cada copa en llenarse
APEX_DELAY = 14     # el apice aparece después de pintar su copa
ZOOM_START = 1.10
BUCKETS = 8         # niveles de opacidad para agrupar dibujos

FILL_ALPHA = 225


def hex_rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tiles-dir", default="data/04_features/normalized_tiles")
    ap.add_argument("--trees", default="data/06_reporting/trees.gpkg")
    ap.add_argument("--preds", default="data/06_reporting/species_predictions.gpkg")
    ap.add_argument("--out", default="../visuales/demo/clip_04_clasificacion_sitio.mp4")
    ap.add_argument("--frames", type=int, default=210)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()

    # --- teselas y CHM global ---
    import laspy
    tiles = []
    for p in sorted(Path(args.tiles_dir).glob("*.laz")):
        with laspy.open(str(p)) as fh:
            h = fh.header
            tiles.append((p, (float(h.mins[0]), float(h.mins[1]),
                              float(h.maxs[0]), float(h.maxs[1]))))
    print(f"teselas: {len(tiles)}")

    print("construyendo CHM global ...")
    chm, (gx0, gy0, gx1, gy1) = build_site_chm(tiles, CHM_RES)
    cxs, cys = (gx0 + gx1) / 2, (gy0 + gy1) / 2

    # --- copas + predicción (join por treeID) ---
    crowns = gpd.read_file(args.trees, layer="crowns")
    crowns = crowns[crowns.geom_type.isin(["Polygon", "MultiPolygon"])]
    preds = gpd.read_file(args.preds)[["treeID", "predicted_species"]]
    crowns = crowns.merge(preds, on="treeID", how="inner")
    missing = set(preds.treeID) - set(crowns.treeID)
    if missing:
        print(f"WARNING: {len(missing)} predicciones sin copa poligonal")
    print(f"copas clasificadas: {len(crowns)}")

    # --- apices con su grupo ---
    apices = gpd.read_file(args.trees, layer="apices")
    apices = apices.merge(preds, on="treeID", how="inner")

    # --- barrido NW→SE: p=0 en la esquina noroeste, p=2 en la sureste ---
    x0, y0, x1, y1 = gx0, gy0, gx1, gy1
    cc = crowns.geometry.centroid
    pkey = ((cc.x - x0) / (x1 - x0) + (y1 - cc.y) / (y1 - y0)).to_numpy()
    order = np.argsort(pkey)
    starts = np.zeros(len(crowns))
    rank = np.empty(len(crowns))
    rank[order] = np.arange(len(crowns))
    starts = FILL_IN + rank / max(len(crowns) - 1, 1) * (FILL_OUT - FILL_IN)

    def _largest_polygon(g):
        if g.geom_type == "MultiPolygon":
            return max(g.geoms, key=lambda p: p.area)
        return g

    crowns = crowns.reset_index(drop=True)
    rings, ccol = [], []
    colors = {g: hex_rgb(GRUPO_COLORS[g]) for g in GRUPO_ORDEN}
    for k, geom in enumerate(crowns.geometry):
        rings.append(organic_ring(np.asarray(_largest_polygon(geom).exterior.coords),
                                  (x0, y0, x1, y1)))
        ccol.append(colors[crowns.predicted_species.iloc[k]])
    starts_list = starts.tolist()

    ap_pts, ap_col = [], []
    for geom, grp in zip(apices.geometry, apices.predicted_species):
        ap_pts.append((float(geom.x), float(geom.y)))
        ap_col.append(colors[grp])
    # los apices siguen el mismo barrido: se ordenan por su copa más cercana
    # approximada (misma clave espacial) para que aparezcan con el color que
    # corresponde a la zona barrida
    apx = np.array([p[0] for p in ap_pts])
    apy = np.array([p[1] for p in ap_pts])
    ap_pkey = (apx - x0) / (x1 - x0) + (y1 - apy) / (y1 - y0)
    ap_order = np.argsort(ap_pkey)
    ap_rank = np.empty(len(ap_pts))
    ap_rank[ap_order] = np.arange(len(ap_pts))
    ap_starts = (FILL_IN + ap_rank / max(len(ap_pts) - 1, 1)
                 * (FILL_OUT - FILL_IN) + APEX_DELAY).tolist()

    # --- encuadre 16:9 sobre el sitio ---
    tw, th = x1 - x0, y1 - y0
    h_base = th * 1.06
    w_base = h_base * args.width / args.height
    if w_base < tw * 1.06:
        w_base = tw * 1.06
        h_base = w_base * args.height / args.width
    print(f"encuadre: {w_base:.0f} x {h_base:.0f} m")

    # lienzo con margen: la ventana (≤ w_base) nunca debe salir del CHM, si no
    # el resize de PIL recorta y la imagen sale estirada
    pad_x = max(90.0, (w_base - tw) / 2 + 40)
    pad_y = max(90.0, (h_base - th) / 2 + 40)
    pad_x_px, pad_y_px = int(pad_x / CHM_RES), int(pad_y / CHM_RES)
    canvas = np.full((chm.shape[0] + 2 * pad_y_px,
                      chm.shape[1] + 2 * pad_x_px, 3),
                     BG_RGB, dtype=np.uint8)
    canvas[pad_y_px:pad_y_px + chm.shape[0],
           pad_x_px:pad_x_px + chm.shape[1]] = chm
    canvas_img = Image.fromarray(canvas)
    cx0w, cy1w = x0 - pad_x, y1 + pad_y

    def world_to_canvas_px(wx, wy):
        return ((wx - cx0w) / CHM_RES, (cy1w - wy) / CHM_RES)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo_clasif_"))
    try:
        for i in range(args.frames):
            t = i / max(args.frames - 1, 1)
            z = ZOOM_START - (ZOOM_START - 1.0) * smoothstep(t)
            w = w_base / z
            hh = w * args.height / args.width
            x_left = cxs - w / 2
            y_top = cys + hh / 2

            def sx(wx):
                return (wx - x_left) / w * args.width

            def sy(wy):
                return (y_top - wy) / hh * args.height

            # CHM global (lienzo con margen, igual que la plantilla del clip 2)
            bx0, by0 = world_to_canvas_px(x_left, y_top)
            bx1, by1 = world_to_canvas_px(x_left + w, y_top - hh)
            img = canvas_img.resize((args.width, args.height), Image.LANCZOS,
                                    box=(bx0, by0, bx1, by1)).convert("RGBA")

            # 1) relleno de copas por cubetas de opacidad
            buckets = [[] for _ in range(BUCKETS)]
            for k in range(len(rings)):
                a = smoothstep(min(max((i - starts_list[k]) / FILL_DUR, 0.0), 1.0))
                if a <= 0:
                    continue
                buckets[min(int(a * BUCKETS), BUCKETS - 1)].append(k)
            for b, ks in enumerate(buckets):
                if not ks:
                    continue
                alpha = int(FILL_ALPHA * (b + 1) / BUCKETS)
                ov = Image.new("RGBA", (args.width * 2, args.height * 2),
                               (0, 0, 0, 0))
                dr = ImageDraw.Draw(ov)
                for k in ks:
                    pts = [(sx(wx) * 2, sy(wy) * 2)
                           for wx, wy in rings[k]]
                    dr.polygon(pts, fill=(*ccol[k], alpha))
                img = Image.alpha_composite(
                    img, ov.resize((args.width, args.height), Image.LANCZOS))

            # 2) contornos de copa
            ov = Image.new("RGBA", (args.width * 2, args.height * 2),
                           (0, 0, 0, 0))
            dr = ImageDraw.Draw(ov)
            for ring in rings:
                pts = [(sx(wx) * 2, sy(wy) * 2) for wx, wy in ring]
                dr.line(pts + [pts[0]], fill=CROWN_LINE, width=CROWN_W,
                        joint="curve")
            img = Image.alpha_composite(
                img, ov.resize((args.width, args.height), Image.LANCZOS))

            # 3) apices con el color predicho (estilo QGIS: borde negro)
            ov = Image.new("RGBA", (args.width * 2, args.height * 2),
                           (0, 0, 0, 0))
            dr = ImageDraw.Draw(ov)
            r = APEX_R + 3
            for (wx, wy), col, st in zip(ap_pts, ap_col, ap_starts):
                a = smoothstep(min(max((i - st) / 12, 0.0), 1.0))
                if a <= 0:
                    continue
                cx, cy = sx(wx) * 2, sy(wy) * 2
                rr = r * a
                dr.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                           fill=(*col, int(255 * a)), outline=(11, 15, 20, 255),
                           width=3)
            img = Image.alpha_composite(
                img, ov.resize((args.width, args.height), Image.LANCZOS))

            # 4) leyenda: sin leyenda en el clip — se agrega a mano en el
            #   montaje final (el estilo depende del video)

            img = img.convert("RGB")
            if args.test:
                if i in (0, FILL_IN + 35, FILL_OUT + 30, args.frames - 1):
                    img.save(out.with_suffix(f".test{i}.png"))
                if i >= args.frames - 1:
                    print("test: " + str(out.with_suffix(".test*.png")))
                    return
            img.save(tmp / f"f_{i:04d}.png")
            if i % 30 == 0:
                print(f"frame {i}/{args.frames}")

        cmd = [
            FFMPEG, "-y", "-framerate", str(args.fps), "-i", str(tmp / "f_%04d.png"),
            "-c:v", "libx264", "-preset", "slow", "-crf", "18",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        print(f"listo: {out}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
