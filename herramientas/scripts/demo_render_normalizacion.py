#!/usr/bin/env python3
"""Clip de la demo: normalización de alturas (HAG) con medición de altura.

Idea (simple, clara, vistosa): el terreno del sitio es casi plano, así que el
morph geométrico z crudo → HAG sería invisible. En su lugar, el clip muestra
lo que la normalización HABILITA: medir cada árbol desde el suelo.

  - Estado inicial: la nube coloreada por elevación cruda (mismo estilo que
    el clip 1), z = z_absoluto = HAG + DTM (el DTM por tesela es el real).
  - Barrido NW→SE (mismo del clip 4/6): el suelo pasa a gris neutro, los
    árboles quedan con la rampa de elevación y la geometría se asienta en HAG.
  - Tras el barrido: 4 varillas doradas crecen desde el suelo (z=0) hasta la
    copa de 4 árboles elegidos, y aparece la cota "XX,X m" sobre cada copa.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_normalizacion.py --test
  uv run python ../herramientas/scripts/demo_render_normalizacion.py
"""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import laspy
import numpy as np
import pyvista as pv
import rasterio

import sys  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo_render_nube import FFMPEG, smoothstep  # noqa: E402

BG = "#0b0f14"
NEUTRAL = (74, 82, 90)          # suelo normalizado: gris azulado tenue
ROD = (64, 230, 255)            # varillas de medición: cian neón (retro HUD)
FONT_FILE = str(Path(__file__).resolve().parent.parent / "fonts" / "VT323-Regular.ttf")
SWEEP_IN = 45                   # arranque del barrido
SWEEP_OUT = 120                 # fin del barrido
SWEEP_BAND = 0.35               # ancho de la banda de transición (clave 0..2)
N_TREES = 8                     # árboles medidos
ROD_START = 105                 # frame de arranque de la 1ª varilla
ROD_STAGGER = 6                 # desfase entre varillas
ROD_DUR = 25                    # frames en crecer la varilla
ROD_RADIUS = 0.55
TIP_RADIUS = 0.9                # marcador dorado en la copa
LABEL_OFFSET = 2.5              # metros sobre la copa
STOPS = np.array([[27, 58, 110], [35, 120, 120], [90, 170, 90],
                  [240, 176, 60], [255, 240, 210]])


def ramp(z: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """Misma rampa de elevación que el clip 1."""
    t = np.clip((z - lo) / (hi - lo), 0, 1)
    pos = t * (len(STOPS) - 1)
    i0 = np.clip(np.floor(pos).astype(int), 0, len(STOPS) - 2)
    frac = (pos - i0)[:, None]
    return (STOPS[i0] * (1 - frac) + STOPS[i0 + 1] * frac).astype(np.uint8)


def sample_dtm(dtm_path: str, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Muestrea el DTM por tesela en las coordenadas de los puntos."""
    with rasterio.open(dtm_path) as ds:
        a = ds.read(1).astype(np.float64)
        nodata = a <= -9000
        if nodata.any():
            a[nodata] = a[~nodata].mean()   # borde: ~0, el sitio es plano
        col = np.floor((x - ds.transform.c) / ds.transform.a).astype(int)
        row = np.floor((y - ds.transform.f) / ds.transform.e).astype(int)
    col = np.clip(col, 0, a.shape[1] - 1)
    row = np.clip(row, 0, a.shape[0] - 1)
    return a[row, col]


def pick_trees(las, n: int) -> list[dict]:
    """Elige n árboles altos y bien separados (muestreo voraz por distancia)."""
    tid = np.asarray(las.treeID)
    z = np.asarray(las.z, dtype=np.float64)
    x = np.asarray(las.x, dtype=np.float64)
    y = np.asarray(las.y, dtype=np.float64)
    trees = []
    for i in np.unique(tid[tid > 0]):
        m = tid == i
        h = float(z[m].max())
        if h < 10.0:
            continue
        trees.append({"id": int(i), "h": h,
                      "x": float(x[m].mean()), "y": float(y[m].mean()),
                      "n": int(m.sum())})
    # muestreo voraz: primero el más alto, después el más lejano de los ya elegidos
    trees.sort(key=lambda t: -t["h"])
    chosen = [trees[0]]
    while len(chosen) < n:
        rest = [t for t in trees if t not in chosen]
        if not rest:
            break
        best = max(rest, key=lambda t: min(
            np.hypot(t["x"] - c["x"], t["y"] - c["y"]) for c in chosen))
        chosen.append(best)
    return chosen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tile", default="data/04_features/segmented_tiles_dedup/IA_LIDAR_Data_001_tile_001_003.laz")
    ap.add_argument("--dtm", default="data/04_features/dtm/IA_LIDAR_Data_001_tile_001_003_dtm.tif")
    ap.add_argument("--out", default="../visuales/demo/clip_07_normalizacion.mp4")
    ap.add_argument("--frames", type=int, default=210)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--n-points", type=int, default=1_500_000)
    ap.add_argument("--azimuth-span", type=float, default=60.0)
    ap.add_argument("--el-start", type=float, default=22.0)
    ap.add_argument("--el-end", type=float, default=34.0)
    ap.add_argument("--point-size", type=float, default=2.0)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--test", action="store_true",
                    help="guarda 3 frames (antes/medio/final) sin encodear")
    args = ap.parse_args()

    # --- nube de la tesela (muestreo determinista, igual que clip 1) ---
    las = laspy.read(str(args.tile))
    n = len(las.points)
    rng = np.random.default_rng(0)
    idx = rng.choice(n, size=min(args.n_points, n), replace=False)
    x = np.asarray(las.x)[idx].astype(np.float64)
    y = np.asarray(las.y)[idx].astype(np.float64)
    z = np.asarray(las.z)[idx].astype(np.float64)      # HAG (ya normalizada)
    tid_all = np.asarray(las.treeID)[idx]
    print(f"puntos: {len(x):,}")

    # --- estado ANTES: z absoluto = HAG + DTM, coloreado por esa elevación ---
    dtm = sample_dtm(args.dtm, x, y)
    z_raw = z + dtm
    lo_b, hi_b = np.percentile(z_raw, 2), np.percentile(z_raw, 99)
    rgb_before = ramp(z_raw, lo_b, hi_b)

    # --- estado DESPUÉS: suelo gris neutro, copas con rampa sobre HAG ---
    lo_a, hi_a = np.percentile(z, 2), np.percentile(z, 99)
    rgb_after = ramp(z, lo_a, hi_a)
    rgb_after[z < 1.5] = NEUTRAL

    # --- 8 árboles medidos (altos y separados) ---
    trees = pick_trees(las, N_TREES)
    for t in trees:
        print(f"  árbol {t['id']}: h={t['h']:.1f} m  ({t['n']:,} pts)")

    # --- clave NW→SE del barrido ---
    tb = las.header
    x0, y0 = float(tb.mins[0]), float(tb.mins[1])
    x1, y1 = float(tb.maxs[0]), float(tb.maxs[1])
    pkey = ((x - x0) / (x1 - x0) + (y1 - y) / (y1 - y0))

    # --- PyVista: mismo orbit que el clip 1 ---
    pts = np.column_stack([x, y, z_raw]).astype(np.float32)
    mesh = pv.PolyData(pts)
    mesh.point_data["RGB"] = rgb_before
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

    # --- varillas doradas (cilindro unitario z 0..1, se escala en z) + punta ---
    rod_actors, tip_actors = [], []
    for t in trees:
        unit = pv.Cylinder(center=(0, 0, 0.5), direction=(0, 0, 1),
                           radius=ROD_RADIUS, height=1.0)
        actor = plotter.add_mesh(unit, color=ROD, smooth_shading=True,
                                 lighting=False)
        actor.scale = (1, 1, 0.001)
        actor.position = (t["x"], t["y"], 0.0)
        rod_actors.append(actor)
        tip = plotter.add_mesh(pv.Sphere(radius=TIP_RADIUS), color=ROD,
                               smooth_shading=True, lighting=False)
        tip.scale = (0.001, 0.001, 0.001)
        tip.position = (t["x"], t["y"], t["h"])
        tip_actors.append(tip)

    # --- cotas sobre cada copa (un actor por árbol para aparecer escalonado) ---
    label_actors = []
    for t in trees:
        actor = plotter.add_point_labels(
            [[t["x"], t["y"], t["h"] + LABEL_OFFSET]],
            [f"{t['h']:.1f} m".replace(".", ",")],
            font_size=30, bold=False, text_color=(255, 255, 255),
            font_file=FONT_FILE, shape="rounded_rect",
            shape_color=(11, 15, 20),
            fill_shape=True, shape_opacity=0.85, margin=8,
            show_points=False,
            always_visible=True, render_points_as_spheres=False,
            reset_camera=False, render=False,
        )
        actor.SetVisibility(0)
        label_actors.append(actor)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo_norm_"))

    def sweep_alpha(i):
        s = smoothstep(min(max((i - SWEEP_IN) / (SWEEP_OUT - SWEEP_IN), 0.0), 1.0))
        return s * 2.0 + SWEEP_BAND

    frames = args.frames
    save_test = {0, 175, frames - 1} if args.test else None
    try:
        for i in range(frames):
            t = smoothstep(i / max(frames - 1, 1))
            az = np.radians(az0 + args.azimuth_span * t)
            el = np.radians(args.el_start + (args.el_end - args.el_start) * t)
            cam.position = focal + radius * np.array([
                np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)
            ])

            # barrido: z absoluto → HAG y colores con banda suave NW→SE
            if SWEEP_IN <= i <= SWEEP_OUT + 10:
                a = np.clip((sweep_alpha(i) - pkey) / SWEEP_BAND, 0.0, 1.0)
                mesh.point_data["RGB"] = (
                    rgb_before * (1 - a[:, None]) + rgb_after * a[:, None]
                ).astype(np.uint8)
                z_now = z_raw * (1 - a) + z * a
                mesh.points = np.column_stack([x, y, z_now]).astype(np.float32)

            # varillas: crecen desde el suelo hasta la copa
            for k, actor in enumerate(rod_actors):
                start = ROD_START + ROD_STAGGER * k
                frac = smoothstep(min(max((i - start) / ROD_DUR, 0.0), 1.0))
                actor.scale = (1, 1, max(trees[k]["h"] * frac, 0.001))
                tip_actors[k].scale = (max(frac, 0.001),) * 3
                tip_actors[k].position = (
                    trees[k]["x"], trees[k]["y"], max(trees[k]["h"] * frac, 0.001))
                label_actors[k].SetVisibility(int(frac >= 1.0))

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
