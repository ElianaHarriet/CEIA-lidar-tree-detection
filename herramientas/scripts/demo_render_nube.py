#!/usr/bin/env python3
"""Clip 1 de la demo: nube de puntos 3D en rotación (orbit camera).

Renderiza una tesela real del vuelo con PyVista offscreen y encode a mp4.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_nube.py --test
  uv run python ../herramientas/scripts/demo_render_nube.py --out ../visuales/demo/clip_01_nube_3d.mp4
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


def load_cloud(path: Path, n_points: int, colors: str):
    las = laspy.read(str(path))
    n = len(las.points)
    rng = np.random.default_rng(0)
    idx = rng.choice(n, size=min(n_points, n), replace=False)
    pts = np.column_stack([las.x[idx], las.y[idx], las.z[idx]]).astype(np.float32)
    if colors == "rgb":
        rgb = np.column_stack([
            np.asarray(las.red)[idx] // 257,
            np.asarray(las.green)[idx] // 257,
            np.asarray(las.blue)[idx] // 257,
        ]).astype(np.uint8)
        return pts, rgb
    # elevación: rampa azul → verde → ámbar sobre fondo oscuro
    z = pts[:, 2].astype(np.float64)
    lo, hi = np.percentile(z, 2), np.percentile(z, 99)
    t = np.clip((z - lo) / (hi - lo), 0, 1)
    stops = np.array([[27, 58, 110], [35, 120, 120], [90, 170, 90], [240, 176, 60], [255, 240, 210]])
    pos = t * (len(stops) - 1)
    i0 = np.clip(np.floor(pos).astype(int), 0, len(stops) - 2)
    frac = (pos - i0)[:, None]
    rgb = (stops[i0] * (1 - frac) + stops[i0 + 1] * frac).astype(np.uint8)
    return pts, rgb


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tile", default="data/04_features/normalized_tiles/IA_LIDAR_Data_001_tile_001_003.laz")
    ap.add_argument("--out", default="../visuales/demo/clip_01_nube_3d.mp4")
    ap.add_argument("--frames", type=int, default=210)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--n-points", type=int, default=1_500_000)
    ap.add_argument("--colors", choices=["rgb", "z"], default="rgb")
    ap.add_argument("--azimuth-span", type=float, default=180.0)
    ap.add_argument("--el-start", type=float, default=22.0)
    ap.add_argument("--el-end", type=float, default=34.0)
    ap.add_argument("--point-size", type=float, default=2.0)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--test", action="store_true", help="renderiza 1 solo frame y no encodea")
    args = ap.parse_args()

    frames = 1 if args.test else args.frames
    pts, rgb = load_cloud(Path(args.tile), args.n_points, args.colors)
    print(f"puntos: {len(pts):,}  colores: {args.colors}")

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
    radius = float(np.linalg.norm(d)) * 0.85  # encuadre más cerrado
    az0 = float(np.degrees(np.arctan2(d[1], d[0])))
    # fija la cámara en la dirección resultante para leer az/el reales
    cam.position = focal + radius * d / np.linalg.norm(d)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo_nube_"))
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
            if i % 30 == 0:
                print(f"frame {i}/{frames}")
        # último frame a parte: lo usa la transición del clip 2
        shutil.copy(tmp / f"f_{frames - 1:04d}.png", out.with_suffix(".last.png"))
        if args.test:
            shutil.copy(tmp / "f_0000.png", out.with_suffix(".test.png"))
            print(f"test: {out.with_suffix('.test.png')}")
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
