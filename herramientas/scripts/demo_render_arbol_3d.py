#!/usr/bin/env python3
"""Clip de cierre de la demo: un árbol individual .laz rotando en 3D.

Renderiza una nube por árbol (tree_clouds_labeled) con PyVista offscreen.
Usa HeightAboveGround como eje Z (el z crudo del archivo no es altitude)
y RGB real del vuelo.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_arbol_3d.py --test
  uv run python ../herramientas/scripts/demo_render_arbol_3d.py
"""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import laspy
import numpy as np
import pyvista as pv

FFMPEG = "/opt/homebrew/bin/ffmpeg"
BG = "#0b0f14"


def smoothstep(t: float) -> float:
    return t * t * (3 - 2 * t)


def load_tree(path: Path, n_points: int, colors: str):
    las = laspy.read(str(path))
    # el z del archivo no es altura real: usamos HAG (metro sobre el suelo)
    x = np.asarray(las.x, dtype=np.float64)
    y = np.asarray(las.y, dtype=np.float64)
    z = np.asarray(las.HeightAboveGround, dtype=np.float64)
    # centro XY en el origen para que la órbita gire sobre el árbol
    x = x - (x.min() + x.max()) / 2
    y = y - (y.min() + y.max()) / 2

    n = len(x)
    rng = np.random.default_rng(0)
    idx = rng.choice(n, size=min(n_points, n), replace=False)
    pts = np.column_stack([x[idx], y[idx], z[idx]]).astype(np.float32)

    if colors == "rgb":
        rgb = np.column_stack([
            np.asarray(las.red)[idx] // 257,
            np.asarray(las.green)[idx] // 257,
            np.asarray(las.blue)[idx] // 257,
        ]).astype(np.uint8)
        return pts, rgb, float(z[idx].max())
    # elevación (HAG): misma rampa azul → verde → ámbar que los otros clips
    zz = pts[:, 2].astype(np.float64)
    lo, hi = np.percentile(zz, 2), np.percentile(zz, 99)
    t = np.clip((zz - lo) / max(hi - lo, 1e-6), 0, 1)
    stops = np.array([[27, 58, 110], [35, 120, 120], [90, 170, 90],
                      [240, 176, 60], [255, 240, 210]])
    pos = t * (len(stops) - 1)
    i0 = np.clip(np.floor(pos).astype(int), 0, len(stops) - 2)
    frac = (pos - i0)[:, None]
    rgb = (stops[i0] * (1 - frac) + stops[i0 + 1] * frac).astype(np.uint8)
    return pts, rgb, float(zz.max())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", default="data/04_features/tree_clouds_labeled/1513.laz",
                    help="nube individual .laz (por defecto: el árbol más alto, 21 m)")
    ap.add_argument("--out", default="../visuales/demo/clip_08_arbol_3d.mp4")
    ap.add_argument("--frames", type=int, default=210)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--n-points", type=int, default=200_000)
    ap.add_argument("--colors", choices=["rgb", "z"], default="rgb")
    ap.add_argument("--azimuth-span", type=float, default=360.0)
    ap.add_argument("--el-start", type=float, default=14.0)
    ap.add_argument("--el-end", type=float, default=30.0)
    ap.add_argument("--point-size", type=float, default=3.0)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--test", action="store_true",
                    help="guarda frames de prueba sin encodear")
    args = ap.parse_args()

    pts, rgb, h_max = load_tree(Path(args.tree), args.n_points, args.colors)
    print(f"árbol: {args.tree}  puntos: {len(pts):,}  "
          f"altura: {h_max:.1f} m  colores: {args.colors}")

    mesh = pv.PolyData(pts)
    plotter = pv.Plotter(off_screen=True, window_size=(args.width, args.height))
    plotter.set_background(BG)
    plotter.add_mesh(
        mesh, scalars=rgb, rgb=True, style="points",
        point_size=args.point_size, render_points_as_spheres=True, lighting=False,
    )
    plotter.reset_camera()
    cam = plotter.camera
    focal = np.array(cam.focal_point, dtype=np.float64)
    d = np.array(cam.position, dtype=np.float64) - focal
    radius = float(np.linalg.norm(d)) * 1.15  # margen: que no toque los bordes
    az0 = float(np.degrees(np.arctan2(d[1], d[0])))
    cam.position = focal + radius * d / np.linalg.norm(d)

    frames = args.frames
    save_test = {0, frames // 2, frames - 1} if args.test else None
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo_arbol_"))
    try:
        for i in range(frames):
            t = smoothstep(i / max(frames - 1, 1))
            az = np.radians(az0 + args.azimuth_span * t)
            el = np.radians(args.el_start + (args.el_end - args.el_start) * t)
            cam.position = focal + radius * np.array([
                np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)
            ])
            plotter.render()
            plotter.screenshot(str(tmp / f"f_{i:04d}.png"))
            if save_test is not None and i in save_test:
                shutil.copy(tmp / f"f_{i:04d}.png",
                            out.with_suffix(f".test{i}.png"))
            if i % 30 == 0:
                print(f"frame {i}/{frames}")
        if args.test:
            print(f"test: {out.with_suffix('.test*.png')}")
            return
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
