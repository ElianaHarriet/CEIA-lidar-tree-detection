#!/usr/bin/env python3
"""Clip de la demo: disolución nube→CHM sobre el MAPA COMPLETO del sitio.

Igual que demo_render_chm.py pero sin recorte a una tesela: mosaicá las 54
teselas normalizadas en un solo CHM global y dibuja las 2.442 copas, con un
zoom centrado suave sobre todo el sitio.

  - CHM global a 0,2 m (el encuadre nunca baja de ~0,4 m/px: sobra nitidez
    y la memoria se mantiene ~600 MB).
  - Las teselas se dibujan como grilla: se lee el trabajo de tiling.
  - Cámara como el clip 04: zoom centrado suave (1,10x → 1,00x con
    smoothstep), sin vuelo diagonal — el encuadre siempre queda centrado
    en el sitio.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_chm_sitio.py --test
  uv run python ../herramientas/scripts/demo_render_chm_sitio.py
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
from scipy.ndimage import gaussian_filter
from shapely.geometry import box as shapely_box

sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo_render_chm import (APEX_DOT, APEX_R, BG, BG_RGB, CROWN_LINE,  # noqa: E402
                             CROWN_W, FFMPEG, RAMP_H, RAMP_RGB, TILE_BORDER,
                             TILE_BORDER_W, organic_ring)
from demo_render_nube import smoothstep  # noqa: E402

CHM_RES = 0.2           # m por celda del CHM global
CHM_PAD = 90.0          # m de margen alrededor del sitio (lienzo)
TILE_MARGIN = 1.20      # factor: el sitio ocupa 1/1.20 del alto inicial
ZOOM_START = 1.10       # zoom centrado inicial (mismo arco que el clip 04:
                        # 1,10x → 1,00x con smoothstep, sin vuelo lateral)


def build_site_chm(tiles, res):
    """CHM global 0,2 m a partir de todas las teselas + sombreado.

    tiles: lista de (path, (x0, y0, x1, y1)). Acumula el máximo de altura por
    celda sobre una grilla global (sin costuras entre teselas) y devuelve
    uint8 (nrow, ncol, 3).
    """
    import laspy

    gx0 = min(b[0] for _, b in tiles)
    gy0 = min(b[1] for _, b in tiles)
    gx1 = max(b[2] for _, b in tiles)
    gy1 = max(b[3] for _, b in tiles)
    ncol = int(round((gx1 - gx0) / res))
    nrow = int(round((gy1 - gy0) / res))
    print(f"sitio: {(gx1 - gx0):.0f} x {(gy1 - gy0):.0f} m  "
          f"| grilla {nrow} x {ncol} @ {res} m")

    field = np.full((nrow, ncol), -1e9, dtype=np.float32)
    for path, (x0, y0, x1, y1) in tiles:
        las = laspy.read(str(path))
        lx, ly = np.asarray(las.x), np.asarray(las.y)
        lt = int(round((x1 - x0) / res))
        lb = int(round((y1 - y0) / res))
        col0 = int(round((x0 - gx0) / res))
        row0 = int(round((gy1 - y1) / res))   # fila 0 = norte
        ix = np.clip(((lx - x0) / res).astype(np.int64), 0, lt - 1) + col0
        iy = np.clip(((y1 - ly) / res).astype(np.int64), 0, lb - 1) + row0
        z = np.clip(np.asarray(las.z, dtype=np.float32), 0.0, None)
        np.maximum.at(field, (iy, ix), z)

    field[field < -1e8] = 0.0                 # huecos del mosaico: suelo
    field = gaussian_filter(field, sigma=1.5)  # 0,3 m físicos = sigma 3 @ 0,1

    # sombreado: luz desde el noroeste (mismo criterio que el clip por tesela)
    gy, gx = np.gradient(field)
    gx /= res
    gy = -gy / res
    nz = np.ones_like(field)
    norm = np.sqrt(gx * gx + gy * gy + 1.0)
    lx, ly, lz = -0.45, 0.45, 0.75
    lnorm = np.sqrt(lx * lx + ly * ly + lz * lz)
    shade = np.clip(0.62 + 0.55 * ((-gx * lx + -gy * ly + nz * lz) /
                                   (norm * lnorm)), 0.45, 1.25)

    rgb = np.empty(field.shape + (3,), dtype=np.float32)
    for c in range(3):
        rgb[..., c] = np.interp(field, RAMP_H, RAMP_RGB[:, c])
    rgb *= shade[..., None]
    return np.clip(rgb, 0, 255).astype(np.uint8), (gx0, gy0, gx1, gy1)


def load_site_cloud(tiles, n_points):
    """Muestrea cada tesela proporcional a su cantidad de puntos (RGB real)."""
    import laspy

    counts = []
    for path, _ in tiles:
        with laspy.open(str(path)) as fh:
            counts.append(fh.header.point_count)
    total = sum(counts)
    rng = np.random.default_rng(0)
    pts_l, rgb_l = [], []
    for (path, _), n_i in zip(tiles, counts):
        k = max(int(round(n_points * n_i / total)), 1)
        las = laspy.read(str(path))
        idx = rng.choice(n_i, size=min(k, n_i), replace=False)
        pts_l.append(np.column_stack([las.x[idx], las.y[idx],
                                      las.z[idx]]).astype(np.float32))
        rgb_l.append(np.column_stack([np.asarray(las.red)[idx] // 257,
                                      np.asarray(las.green)[idx] // 257,
                                      np.asarray(las.blue)[idx] // 257
                                      ]).astype(np.uint8))
        del las
    return np.vstack(pts_l), np.vstack(rgb_l)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tiles-dir", default="data/04_features/normalized_tiles")
    ap.add_argument("--gpkg", default="data/06_reporting/trees.gpkg")
    ap.add_argument("--out", default="../visuales/demo/clip_02_sitio_completo.mp4")
    ap.add_argument("--frames", type=int, default=210)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--dissolve", type=int, default=105,
                    help="frames de la disolución nube→CHM (105 = 3,5 s de 7 s)")
    ap.add_argument("--zoom", type=float, default=ZOOM_START)
    ap.add_argument("--n-points", type=int, default=2_500_000)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()

    # --- teselas del sitio ---
    import laspy
    tiles = []
    for p in sorted(Path(args.tiles_dir).glob("*.laz")):
        with laspy.open(str(p)) as fh:
            h = fh.header
            tiles.append((p, (float(h.mins[0]), float(h.mins[1]),
                              float(h.maxs[0]), float(h.maxs[1]))))
    print(f"teselas: {len(tiles)}")

    # --- CHM global ---
    print("construyendo CHM global ...")
    chm, (gx0, gy0, gx1, gy1) = build_site_chm(tiles, CHM_RES)
    tw, th = gx1 - gx0, gy1 - gy0

    # margen del lienzo: debe cubrir la ventana final (1,00x, centrada),
    # si no PIL recorta el resize
    h0 = th * TILE_MARGIN
    w0 = h0 * args.width / args.height
    pad_x = max(CHM_PAD, (w0 - tw) / 2 + 10.0)
    pad_y = max(CHM_PAD, (h0 - th) / 2 + 10.0)
    print(f"lienzo con margen {pad_x:.0f} x {pad_y:.0f} m")
    pad_x_px, pad_y_px = int(pad_x / CHM_RES), int(pad_y / CHM_RES)
    canvas = np.full((chm.shape[0] + 2 * pad_y_px, chm.shape[1] + 2 * pad_x_px, 3),
                     BG_RGB, dtype=np.uint8)
    canvas[pad_y_px:pad_y_px + chm.shape[0],
           pad_x_px:pad_x_px + chm.shape[1]] = chm
    canvas_img = Image.fromarray(canvas)
    cx0w, cy1w = gx0 - pad_x, gy1 + pad_y   # esquina sup-izq (mundo)

    def world_to_canvas_px(wx, wy):
        return ((wx - cx0w) / CHM_RES, (cy1w - wy) / CHM_RES)

    # --- copas y apices de todo el sitio ---
    print("cargando copas ...")
    site_box = shapely_box(gx0, gy0, gx1, gy1)
    crowns = gpd.read_file(args.gpkg, layer="crowns")
    crowns = crowns[crowns.intersects(site_box)].copy()
    crowns["geometry"] = crowns.geometry.intersection(site_box)
    crowns = crowns[crowns.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    crowns = crowns[~crowns.geometry.is_empty]
    apices = gpd.read_file(args.gpkg, layer="apices")
    apices = apices[apices.within(site_box)]

    def _largest_polygon(g):
        if g.geom_type == "MultiPolygon":
            return max(g.geoms, key=lambda p: p.area)
        return g

    crown_rings = [organic_ring(np.asarray(_largest_polygon(g).exterior.coords),
                                (gx0, gy0, gx1, gy1))
                   for g in crowns.geometry
                   if g is not None and not g.is_empty]
    apex_xy = np.asarray([[p.x, p.y] for p in apices.geometry])
    print(f"copas: {len(crown_rings)}  apices: {len(apex_xy)}")

    # --- cámara: zoom centrado suave, igual que el clip 04 ---
    h0 = th * TILE_MARGIN
    w0 = h0 * args.width / args.height
    cxs, cys = (gx0 + gx1) / 2, (gy0 + gy1) / 2

    def window_at(t):
        s = smoothstep(t)
        # escala: arranca en args.zoom (1,10x) y abre hasta 1,00x — siempre
        # centrada en el sitio, sin vuelo lateral
        scale = 1.0 + (args.zoom - 1.0) * (1.0 - s)
        w = w0 / scale
        hh = w * args.height / args.width
        return cxs, cys, w, hh

    def draw_vectors(win, supersample=2):
        """Copas + apices + grilla de teselas en un overlay RGBA."""
        cx, cy, w, hh = win
        x_left, y_top = cx - w / 2, cy + hh / 2
        sw, sh = args.width * supersample, args.height * supersample
        ov = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        dr = ImageDraw.Draw(ov)

        def to_screen(ring):
            sx = (ring[:, 0] - x_left) / w * sw
            sy = (y_top - ring[:, 1]) / hh * sh
            return list(zip(sx, sy))

        for ring in crown_rings:
            dr.polygon(to_screen(ring), outline=CROWN_LINE, width=CROWN_W)
        for ax, ay in apex_xy:
            px, py = (ax - x_left) / w * sw, (y_top - ay) / hh * sh
            dr.ellipse([px - APEX_R, py - APEX_R, px + APEX_R, py + APEX_R],
                       fill=APEX_DOT)
        # grilla de teselas (muestra el tiling del pipeline)
        for _, (tx0, ty0, tx1, ty1) in tiles:
            dr.rectangle([(tx0 - x_left) / w * sw, (y_top - ty1) / hh * sh,
                          (tx1 - x_left) / w * sw, (y_top - ty0) / hh * sh],
                         outline=TILE_BORDER, width=TILE_BORDER_W)
        if supersample != 1:
            ov = ov.resize((args.width, args.height), Image.LANCZOS)
        return ov

    def chm_frame(win):
        cx, cy, w, hh = win
        bx0, by0 = world_to_canvas_px(cx - w / 2, cy + hh / 2)
        bx1, by1 = world_to_canvas_px(cx + w / 2, cy - hh / 2)
        base = canvas_img.resize((args.width, args.height), Image.LANCZOS,
                                 box=(bx0, by0, bx1, by1)).convert("RGBA")
        base.alpha_composite(draw_vectors(win))
        return base.convert("RGB")

    # --- nube cenital de todo el sitio ---
    import pyvista as pv

    print("cargando nube del sitio ...")
    pts, rgb = load_site_cloud(tiles, args.n_points)
    print(f"puntos: {len(pts):,}")
    mesh = pv.PolyData(pts)
    plotter = pv.Plotter(off_screen=True, window_size=(args.width, args.height))
    plotter.set_background(BG)
    plotter.add_mesh(mesh, scalars=rgb, rgb=True, style="points",
                     point_size=2.2, render_points_as_spheres=True,
                     lighting=False)

    def cloud_frame(win):
        cx, cy, w, hh = win
        cam = plotter.camera
        cam.parallel_projection = True
        cam.position = (cx, cy, 2000.0)
        cam.focal_point = (cx, cy, 0.0)
        cam.SetViewUp(0.0, 1.0, 0.0)
        cam.parallel_scale = hh / 2.0
        plotter.reset_camera_clipping_range()
        plotter.render()
        return Image.fromarray(plotter.screenshot()).convert("RGB")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo_sitio_"))
    try:
        n_diss = min(args.dissolve, args.frames)
        for i in range(args.frames):
            t = i / max(args.frames - 1, 1)
            win = window_at(t)
            frame = chm_frame(win)
            if i < n_diss:
                c = cloud_frame(win)
                a = smoothstep((i + 1) / (n_diss + 1))
                frame = Image.blend(c, frame, a)
            if args.test:
                if i in (0, n_diss // 2, n_diss, args.frames - 1):
                    frame.save(out.with_suffix(f".test{i}.png"))
                if i >= args.frames - 1:
                    print("test: " + str(out.with_suffix(".test*.png")))
                    return
            frame.save(tmp / f"f_{i:04d}.png")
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
