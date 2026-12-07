#!/usr/bin/env python3
"""Clip de la demo: segmentación de copas en 3D (un árbol por color).

Reusa el orbit camera de demo_render_nube.py sobre una tesela real, pero los
puntos se colorean por el treeID de la segmentación (watershed), leído del
LAZ segmentado:

  - Puntos con treeID > 0 → color categórico único por árbol (HSV con ángulo
    dorado: IDs distintos quedan bien separados en el círculo).
  - El resto (suelo, sotobosque sin segmentar) → gris neutro tenue, para que
    las copas segmentadas se lean protagonistas.

A diferencia del clip 5 (que coloreaba por polígono de trees.gpkg), acá se
usa el treeID por punto: los polígonos de copa se solapan entre teselas y
116 de ellos en esta tesela no son "sus" puntos (dedup de bordes), mientras
que el treeID del LAZ es la segmentación real punto por punto.

La segmentación no aparece de golpe: un barrido diagonal NW→SE (el mismo
del clip 4) va reemplazando los colores de elevación por los del árbol.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_nube_segmentacion.py --test
  uv run python ../herramientas/scripts/demo_render_nube_segmentacion.py
"""
import argparse
import colorsys
import shutil
import subprocess
import tempfile
from pathlib import Path

import laspy
import numpy as np
import pyvista as pv

import sys  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo_render_nube import FFMPEG, smoothstep  # noqa: E402

BG = "#0b0f14"
NEUTRAL = (74, 82, 90)      # puntos sin segmentar: gris azulado tenue
SWEEP_IN = 30               # arranque del barrido de coloreo
SWEEP_OUT = 130             # fin del barrido
SWEEP_BAND = 0.35           # ancho de la banda de transición (en clave 0..2)


def tree_color(tree_id: int) -> tuple:
    """Color categórico determinista por árbol: ángulo dorado en HSV.

    hue avanza por la razón áurea (cada ID cae en una zona distinta del
    círculo); saturación/brillo varían poco para que no todos los árboles
    tengan el mismo peso visual.
    """
    hue = (tree_id * 0.618033988749895) % 1.0
    sat = 0.55 + 0.25 * ((tree_id * 0.7548776662466927) % 1.0)
    val = 0.80 + 0.20 * ((tree_id * 0.5698402909980532) % 1.0)
    r, g, b = colorsys.hsv_to_rgb(hue, sat, val)
    return (round(r * 255), round(g * 255), round(b * 255))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tile", default="data/04_features/segmented_tiles_dedup/IA_LIDAR_Data_001_tile_001_003.laz")
    ap.add_argument("--out", default="../visuales/demo/clip_06_nube_3d_segmentacion.mp4")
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

    # --- nube segmentada de la tesela (muestreo determinista, igual que clip 1) ---
    las = laspy.read(str(args.tile))
    n = len(las.points)
    rng = np.random.default_rng(0)
    idx = rng.choice(n, size=min(args.n_points, n), replace=False)
    pts = np.column_stack([las.x[idx], las.y[idx], las.z[idx]]).astype(np.float32)
    x, y = pts[:, 0].astype(np.float64), pts[:, 1].astype(np.float64)
    tid = np.asarray(las.treeID)[idx]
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

    # --- segmentación: color único por treeID ---
    rgb_seg = np.empty_like(rgb_elev)
    rgb_seg[:] = NEUTRAL
    seg = tid > 0
    # z normalizada: el suelo bajo el árbol se queda neutro (igual que clip 5)
    seg = seg & (z >= 1.5)
    ids = np.unique(tid[seg])
    lut = {int(i): np.array(tree_color(int(i)), dtype=np.uint8) for i in ids}
    for i in ids:
        rgb_seg[seg & (tid == i)] = lut[int(i)]
    n_seg = int(seg.sum())
    print(f"copas segmentadas: {len(ids)}  puntos en copa: {n_seg:,} "
          f"({100 * n_seg / len(pts):.0f}%)")

    # clave NW→SE del barrido para TODOS los puntos: la ola de coloreo
    # convierte suelo y dosel por igual (árbol o neutro)
    tb = las.header
    x0, y0 = float(tb.mins[0]), float(tb.mins[1])
    x1, y1 = float(tb.maxs[0]), float(tb.maxs[1])
    pkey = ((x - x0) / (x1 - x0) + (y1 - y) / (y1 - y0))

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
    tmp = Path(tempfile.mkdtemp(prefix="demo_nube_seg_"))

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

            # coloreo: elevación → segmentación con banda suave NW→SE
            if SWEEP_IN <= i <= SWEEP_OUT + 10:
                a = np.clip((sweep_alpha(i) - pkey) / SWEEP_BAND, 0.0, 1.0)
                a = a[:, None]
                blended = (rgb_elev * (1 - a) + rgb_seg * a).astype(np.uint8)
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
