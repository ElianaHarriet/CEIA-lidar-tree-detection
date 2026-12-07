#!/usr/bin/env python3
"""Clip final de la demo: bosque 3D con la clasificación Dominante/Codominante.

Reusa el orbit camera de demo_render_nube.py sobre una tesela real, pero los
puntos se colorean por la predicción de Random Forest:

  - Puntos dentro de una copa poligonal → color del grupo (GRUPO_COLORS).
  - El resto (suelo, sotobosque, puntos fuera de copa) → gris neutro tenue,
    para que el dosel clasificado se lea protagonista.

La clasificación no aparece de golpe: un barrido diagonal NW→SE (el mismo
del clip 4) va reemplazando los colores de elevación por los del grupo.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_nube_clasif.py --test
  uv run python ../herramientas/scripts/demo_render_nube_clasif.py
"""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import laspy
import numpy as np
import pyvista as pv
import shapely
from shapely.geometry import box

import sys  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import GRUPO_COLORS, GRUPO_ORDEN  # noqa: E402
from demo_render_nube import FFMPEG, smoothstep  # noqa: E402

BG = "#0b0f14"
NEUTRAL = (74, 82, 90)      # puntos sin copa: gris azulado tenue
SWEEP_IN = 30               # arranque del barrido de coloreo
SWEEP_OUT = 130             # fin del barrido
SWEEP_BAND = 0.35           # ancho de la banda de transición (en clave 0..2)


def hex_rgb(h: str) -> tuple:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tile", default="data/04_features/normalized_tiles/IA_LIDAR_Data_001_tile_001_003.laz")
    ap.add_argument("--trees", default="data/06_reporting/trees.gpkg")
    ap.add_argument("--preds", default="data/06_reporting/species_predictions.gpkg")
    ap.add_argument("--out", default="../visuales/demo/clip_05_nube_3d_clasif.mp4")
    ap.add_argument("--frames", type=int, default=210)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--n-points", type=int, default=1_500_000)
    ap.add_argument("--azimuth-span", type=float, default=180.0)
    ap.add_argument("--el-start", type=float, default=22.0)
    ap.add_argument("--el-end", type=float, default=34.0)
    ap.add_argument("--point-size", type=float, default=2.0)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--test", action="store_true",
                    help="guarda 3 frames (inicio/mitad/final) sin encodear")
    args = ap.parse_args()

    # --- nube de la tesela (muestreo determinista, igual que clip 1) ---
    las = laspy.read(str(args.tile))
    n = len(las.points)
    rng = np.random.default_rng(0)
    idx = rng.choice(n, size=min(args.n_points, n), replace=False)
    pts = np.column_stack([las.x[idx], las.y[idx], las.z[idx]]).astype(np.float32)
    x, y = pts[:, 0].astype(np.float64), pts[:, 1].astype(np.float64)
    print(f"puntos: {len(pts):,}")

    # --- colores de elevación (misma rampa que clip 1) ---
    z = pts[:, 2].astype(np.float64)
    lo, hi = np.percentile(z, 2), np.percentile(z, 99)
    t = np.clip((z - lo) / (hi - lo), 0, 1)
    stops = np.array([[27, 58, 110], [35, 120, 120], [90, 170, 90],
                      [240, 176, 60], [255, 240, 210]])
    pos = t * (len(stops) - 1)
    i0 = np.clip(np.floor(pos).astype(int), 0, len(stops) - 2)
    frac = (pos - i0)[:, None]
    rgb_elev = (stops[i0] * (1 - frac) + stops[i0 + 1] * frac).astype(np.uint8)

    # --- copas + predicción: qué puntos caen dentro de cada polígono ---
    import geopandas as gpd
    crowns = gpd.read_file(args.trees, layer="crowns")
    crowns = crowns[crowns.geom_type.isin(["Polygon", "MultiPolygon"])]
    preds = gpd.read_file(args.preds)[["treeID", "predicted_species"]]
    crowns = crowns.merge(preds, on="treeID", how="inner")
    # recortar a la tesela: solo los polígonos que la tocan
    with laspy.open(str(args.tile)) as fh:
        tb = box(fh.header.mins[0], fh.header.mins[1],
                 fh.header.maxs[0], fh.header.maxs[1])
    crowns = crowns[crowns.intersects(tb)]
    print(f"copas en la tesela: {len(crowns)}")

    colors = {g: np.array(hex_rgb(GRUPO_COLORS[g]), dtype=np.uint8)
              for g in GRUPO_ORDEN}

    rgb_cls = np.empty_like(rgb_elev)
    rgb_cls[:] = NEUTRAL
    # clave NW→SE del barrido para TODOS los puntos: la ola de coloreo
    # convierte suelo y dosel por igual (grupo o neutro)
    x0, y0, x1, y1 = tb.bounds
    pkey = ((x - x0) / (x1 - x0) + (y1 - y) / (y1 - y0))

    for geom, grp in zip(crowns.geometry, crowns.predicted_species):
        if geom.geom_type == "MultiPolygon":
            geom = max(geom.geoms, key=lambda p: p.area)
        gx0, gy0, gx1, gy1 = geom.bounds
        cand = np.nonzero((x >= gx0) & (x <= gx1) & (y >= gy0) & (y <= gy1))[0]
        if not len(cand):
            continue
        inside = shapely.contains_xy(geom, x[cand], y[cand])
        hit = cand[inside]
        # solo el dosel: la z está normalizada (altura sobre el suelo), el
        # suelo bajo la copa se queda neutro
        hit = hit[z[hit] >= 1.5]
        rgb_cls[hit] = colors[grp]
    n_cls = int(np.sum(np.any(rgb_cls != np.array(NEUTRAL, dtype=np.uint8),
                              axis=1)))
    print(f"puntos en copa clasificada: {n_cls:,} ({100 * n_cls / len(pts):.0f}%)")

    # --- PyVista: mismo orbit que el clip 1 ---
    mesh = pv.PolyData(pts)
    rgb0 = rgb_elev.copy()
    mesh.point_data["RGB"] = rgb0
    plotter = pv.Plotter(off_screen=True, window_size=(args.width, args.height))
    plotter.set_background(BG)
    plotter.add_mesh(
        mesh, scalars="RGB", rgb=True, style="points",
        point_size=args.point_size, render_points_as_spheres=True, lighting=False,
    )
    plotter.reset_camera()
    cam = plotter.camera
    focal = np.array(cam.focal_point, dtype=np.float64)
    d = np.array(cam.position, dtype=np.float64) - focal
    radius = float(np.linalg.norm(d)) * 0.85
    az0 = float(np.degrees(np.arctan2(d[1], d[0])))
    cam.position = focal + radius * d / np.linalg.norm(d)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo_nube_cls_"))

    # barrido: progreso 0..1 de la clave NW→SE por frame
    def sweep_alpha(i):
        s = smoothstep(min(max((i - SWEEP_IN) / (SWEEP_OUT - SWEEP_IN), 0.0), 1.0))
        return s * 2.0 + SWEEP_BAND   # la banda llega a 2 para cubrir pkey≤2

    frames = args.frames
    save_test = {0, frames // 2, frames - 1} if args.test else None
    try:
        for i in range(frames):
            t = smoothstep(i / max(frames - 1, 1))
            az = np.radians(az0 + args.azimuth_span * t)
            el = np.radians(args.el_start + (args.el_end - args.el_start) * t)
            cam.position = focal + radius * np.array([
                np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)
            ])

            # coloreo: elevación → clasificación con banda suave NW→SE
            if SWEEP_IN <= i <= SWEEP_OUT + 10:
                a = np.clip((sweep_alpha(i) - pkey) / SWEEP_BAND, 0.0, 1.0)
                a = a[:, None]
                blended = (rgb_elev * (1 - a) + rgb_cls * a).astype(np.uint8)
                mesh.point_data["RGB"] = blended

            plotter.render()
            if args.test:
                if i in save_test:
                    plotter.screenshot(str(out.with_suffix(f".test{i}.png")))
                if i == frames - 1:
                    print("test: " + str(out.with_suffix(".test*.png")))
                    return
                continue

            plotter.screenshot(str(tmp / f"f_{i:04d}.png"))
            if i % 30 == 0:
                print(f"frame {i}/{frames}")

        # último frame a parte: lo usa la transición del clip 2
        shutil.copy(tmp / f"f_{frames - 1:04d}.png", out.with_suffix(".last.png"))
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
