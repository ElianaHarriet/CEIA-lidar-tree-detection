#!/usr/bin/env python3
"""Clip 1 de la demo para TODO el sitio: nube de puntos 3D en rotación.

Igual que demo_render_nube.py (aprobado) pero mosaicando las 54 teselas
normalizadas: la órbita barre el sitio completo con RGB real del vuelo.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_nube_sitio.py --test
  uv run python ../herramientas/scripts/demo_render_nube_sitio.py
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pyvista as pv

sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo_render_chm_sitio import load_site_cloud  # noqa: E402
from demo_render_nube import FFMPEG, BG, smoothstep  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tiles-dir", default="data/04_features/normalized_tiles")
    ap.add_argument("--out", default="../visuales/demo/clip_01_nube_3d_sitio.mp4")
    ap.add_argument("--frames", type=int, default=210)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--n-points", type=int, default=6_000_000)
    ap.add_argument("--azimuth-span", type=float, default=180.0)
    ap.add_argument("--el-start", type=float, default=22.0)
    ap.add_argument("--el-end", type=float, default=34.0)
    ap.add_argument("--point-size", type=float, default=2.0)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()

    import laspy
    tiles = []
    for p in sorted(Path(args.tiles_dir).glob("*.laz")):
        with laspy.open(str(p)) as fh:
            h = fh.header
            tiles.append((p, (float(h.mins[0]), float(h.mins[1]),
                              float(h.maxs[0]), float(h.maxs[1]))))
    print(f"teselas: {len(tiles)}")

    frames = 1 if args.test else args.frames
    pts, rgb = load_site_cloud(tiles, args.n_points)
    print(f"puntos: {len(pts):,}  colores: rgb")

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
    cam.position = focal + radius * d / np.linalg.norm(d)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo_nube_sitio_"))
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
