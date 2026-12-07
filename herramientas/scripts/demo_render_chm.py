#!/usr/bin/env python3
"""Clip 2 de la demo: la nube cenital se disuelve en el CHM con copas delimitadas.

Mejoras sobre la versión anterior (que hacía zoom sobre un PNG exportado):
  - CHM construido desde la nube normalizada real a 0,1 m → nítido al hacer zoom.
  - Copas (trees.gpkg) y apices dibujados como VECTORES en cada frame → siempre
    filos de 1,5 px, sin el borroso del reescalado.
  - La transición es cenital → cenital con la MISMA ventana: los puntos se
    "funden" en el mapa en lugar de cruzar una vista oblicua con un mapa.
  - Vuelo con revelado final: se arranca CERRADO (1,8x) sobre el cluster más
    denso de copas durante la disolución, se cruza en diagonal el terreno y
    la cámara se abre hasta 1,00x, de modo que el último frame queda con el
    mapa entero, centrado y simétrico.
  - La disolución nube→CHM dura 3,5 s de los 7 s (no medio segundo): los
    puntos se funden en el mapa lentamente, junto con el vuelo.
  - Las copas son convex hulls con costuras rectas compartidas (artefacto de
    teselas vecinas): las aristas largas se ondulan de forma determinística
    para que se lean como límites de copa naturales y no como cortes rectos.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_chm.py --test
  uv run python ../herramientas/scripts/demo_render_chm.py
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
from demo_render_nube import load_cloud, smoothstep  # noqa: E402

FFMPEG = "/opt/homebrew/bin/ffmpeg"
BG = "#0b0f14"
BG_RGB = (11, 15, 20)

CHM_RES = 0.1          # m por celda del CHM
CHM_PAD = 90.0         # m de margen alrededor de la tesela (lienzo)
TILE_MARGIN = 1.20     # factor: la tesela ocupa 1/1.20 del alto inicial
ZOOM_START = 1.80      # escala inicial del VUELO: se arranca cerrado sobre el
                       # cluster denso de copas y se abre hasta 1,00x (mapa entero)

# rampa de altura sobre fondo oscuro: tierra oscura → copas luminosas
RAMP_H = np.array([0.0, 1.5, 4.0, 7.0, 10.0, 13.0, 16.0, 20.0])
RAMP_RGB = np.array([
    [13, 22, 30], [18, 44, 55], [22, 74, 66], [34, 110, 78],
    [74, 152, 84], [134, 194, 82], [196, 226, 96], [240, 245, 150],
], dtype=np.float64)

CROWN_LINE = (245, 246, 248, 205)
CROWN_W = 3            # ancho en el lienzo 2x (queda 1,5 px finales)
APEX_DOT = (11, 15, 20, 235)
APEX_R = 6             # radio en el lienzo 2x (queda 3 px finales)
TILE_BORDER = (61, 69, 78, 255)
TILE_BORDER_W = 3


def _edge_seed(p, q) -> int:
    """Semilla determinística por arista (independiente del orden p→q)."""
    a = (round(float(p[0]) * 100), round(float(p[1]) * 100))
    b = (round(float(q[0]) * 100), round(float(q[1]) * 100))
    if a > b:
        a, b = b, a
    return ((a[0] * 73856093) ^ (a[1] * 19349663) ^
            (b[0] * 83492791) ^ (b[1] * 2654435761)) % (2**32)


def organic_ring(ring: np.ndarray, bounds) -> np.ndarray:
    """Ondula las aristas largas de un convex hull para que no se vean cortes rectos.

    - Aristas < 1 m o sobre el borde de la tesela: se dejan tal cual.
    - El desplazamiento se deriva solo de las coordenadas de la arista, de modo
      que dos copas que comparten la misma costura dibujan la MISMA onda
      (las costuras siguen pegadas entre sí, sin divergencias).
    - Los extremos de cada arista no se mueven: el polígono se cierra igual.
    """
    x0, y0, x1, y1 = bounds
    pts = ring[:-1] if np.allclose(ring[0], ring[-1]) else ring
    out = []
    n = len(pts)
    for i in range(n):
        p, q = pts[i], pts[(i + 1) % n]
        out.append(p)
        d = q - p
        length = float(np.hypot(d[0], d[1]))
        if length < 1.0:
            continue
        on_border = (
            (abs(p[0] - x0) < 0.05 and abs(q[0] - x0) < 0.05) or
            (abs(p[0] - x1) < 0.05 and abs(q[0] - x1) < 0.05) or
            (abs(p[1] - y0) < 0.05 and abs(q[1] - y0) < 0.05) or
            (abs(p[1] - y1) < 0.05 and abs(q[1] - y1) < 0.05)
        )
        if on_border:
            continue
        rng = np.random.default_rng(_edge_seed(p, q))
        n_seg = max(int(length / 0.8), 4)
        u = np.arange(1, n_seg) / n_seg
        nx, ny = -d[1] / length, d[0] / length
        amp = min(1.2, max(0.3, 0.15 + 0.045 * length))
        phase = float(rng.uniform(0.0, 2.0 * np.pi))
        freq = float(rng.uniform(1.2, 2.2))
        off = amp * np.sin(np.pi * u) * np.cos(2.0 * np.pi * freq * u + phase)
        for uu, oo in zip(u, off):
            out.append([p[0] + d[0] * uu + nx * oo,
                        p[1] + d[1] * uu + ny * oo])
    return np.asarray(out, dtype=np.float64)


def build_chm(cloud_path: Path, tile_bounds):
    """CHM 0,1 m desde la nube normalizada + sombreado. Devuelve uint8 (N,N,3)."""
    import laspy

    las = laspy.read(str(cloud_path))
    x0, y0, x1, y1 = tile_bounds
    n = int(round((x1 - x0) / CHM_RES))
    lx, ly = np.asarray(las.x), np.asarray(las.y)
    ix = np.clip(((lx - x0) / CHM_RES).astype(np.int64), 0, n - 1)
    iy = np.clip(((y1 - ly) / CHM_RES).astype(np.int64), 0, n - 1)  # fila 0 = norte
    z = np.clip(np.asarray(las.z, dtype=np.float64), 0.0, None)

    field = np.full(n * n, -1e9)
    np.maximum.at(field, iy * n + ix, z)
    field = field.reshape(n, n)
    field[field < -1e8] = 0.0
    field = gaussian_filter(field, sigma=3.0)

    # sombreado: luz desde el noroeste
    gy, gx = np.gradient(field)                 # gy: fila crece hacia el sur
    gx /= CHM_RES
    gy = -gy / CHM_RES                          # el mundo y crece al norte
    nz = np.ones_like(field)
    norm = np.sqrt(gx * gx + gy * gy + 1.0)
    lx, ly, lz = -0.45, 0.45, 0.75
    lnorm = np.sqrt(lx * lx + ly * ly + lz * lz)
    shade = np.clip(0.62 + 0.55 * ((-gx * lx + -gy * ly + nz * lz) /
                                   (norm * lnorm)), 0.45, 1.25)

    # interpolación por tramos sobre la rampa de alturas
    rgb = np.empty(field.shape + (3,))
    for c in range(3):
        rgb[..., c] = np.interp(field, RAMP_H, RAMP_RGB[:, c])
    rgb *= shade[..., None]
    return np.clip(rgb, 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tile", default="IA_LIDAR_Data_001_tile_001_003")
    ap.add_argument("--cloud", default=None, help="por defecto: nube normalizada de --tile")
    ap.add_argument("--gpkg", default="data/06_reporting/trees.gpkg")
    ap.add_argument("--out", default="../visuales/demo/clip_02_chm_transicion.mp4")
    ap.add_argument("--frames", type=int, default=210)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--dissolve", type=int, default=105,
                    help="frames de la disolución nube→CHM (105 = 3,5 s de 7 s)")
    ap.add_argument("--zoom", type=float, default=ZOOM_START,
                    help="escala inicial del vuelo (baja a 1,00x al final)")
    ap.add_argument("--n-points", type=int, default=1_500_000)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()

    cloud_path = Path(args.cloud or
                      f"data/04_features/normalized_tiles/{args.tile}.laz")
    ss = 2  # supersampling del lienzo vectorial

    # --- límites de la tesela desde la propia nube ---
    import laspy
    with laspy.open(str(cloud_path)) as fh:
        h = fh.header
        x0, y0 = float(h.mins[0]), float(h.mins[1])
        x1, y1 = float(h.maxs[0]), float(h.maxs[1])
    tile = shapely_box(x0, y0, x1, y1)
    tw, th = x1 - x0, y1 - y0
    print(f"tesela: {tw:.0f} x {th:.0f} m")

    # --- CHM ---
    print("construyendo CHM 0,1 m ...")
    chm = build_chm(cloud_path, (x0, y0, x1, y1))
    pad_px = int(CHM_PAD / CHM_RES)
    canvas = np.full((chm.shape[0] + 2 * pad_px, chm.shape[1] + 2 * pad_px, 3),
                     BG_RGB, dtype=np.uint8)
    canvas[pad_px:pad_px + chm.shape[0], pad_px:pad_px + chm.shape[1]] = chm
    canvas_img = Image.fromarray(canvas)
    cx0w, cy1w = x0 - CHM_PAD, y1 + CHM_PAD   # esquina sup-izq del lienzo (mundo)

    def world_to_canvas_px(wx, wy):
        return ((wx - cx0w) / CHM_RES, (cy1w - wy) / CHM_RES)

    # --- copas y apices reales, recortados a la tesela ---
    print("cargando copas ...")
    crowns = gpd.read_file(args.gpkg, layer="crowns")
    crowns = crowns[crowns.intersects(tile)].copy()
    crowns["geometry"] = crowns.geometry.intersection(tile)
    # el recorte al borde puede dejar copas tangentes como LineString/Point:
    # solo se dibujan polígonos reales
    crowns = crowns[crowns.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
    crowns = crowns[~crowns.geometry.is_empty]
    apices = gpd.read_file(args.gpkg, layer="apices")
    apices = apices[apices.within(tile)]
    def _largest_polygon(g):
        if g.geom_type == "MultiPolygon":
            return max(g.geoms, key=lambda p: p.area)
        return g

    crown_rings = [organic_ring(np.asarray(_largest_polygon(g).exterior.coords),
                                (x0, y0, x1, y1))
                   for g in crowns.geometry
                   if g is not None and not g.is_empty]
    apex_xy = np.asarray([[p.x, p.y] for p in apices.geometry])
    print(f"copas en vista: {len(crown_rings)}  apices: {len(apex_xy)}")

    # destino del zoom: cluster más denso de apices (restringido a la tesela)
    if len(apex_xy):
        d = np.linalg.norm(apex_xy[:, None] - apex_xy[None, :], axis=-1)
        cluster = apex_xy[np.argmax((d < 25.0).sum(axis=1))]
        dx = float(np.clip(cluster[0] - (x0 + tw / 2), -15.0, 15.0))
        dy = float(np.clip(cluster[1] - (y0 + th / 2), -15.0, 15.0))
    else:
        dx = dy = 0.0

    # --- ventana inicial y trayectoria del vuelo ---
    h0 = th * TILE_MARGIN
    w0 = h0 * args.width / args.height
    cxs, cys = (x0 + x1) / 2, (y0 + y1) / 2

    # eje diagonal del vuelo: del cluster denso al lado opuesto de la tesela
    mag = float(np.hypot(dx, dy))
    if mag < 8.0:
        ux, uy = 0.7071, -0.7071   # sin cluster claro: diagonal por defecto
    else:
        ux, uy = dx / mag, dy / mag
    SW = 30.0                       # m de avance en diagonal durante el vuelo
    # controles de la cúbica de Bézier (offsets en m sobre el centro):
    #   P(0) = cluster (arranque), P(1) = centro (mapa entero),
    #   el control final tira al lado opuesto → el encuadre cruza el terreno
    bx, by = dx - ux * SW, dy - uy * SW
    cxo, cyo = -ux * (SW + 15.0), -uy * (SW + 15.0)

    def window_at(t):
        s = smoothstep(t)
        # escala: se ARRANCA CERRADO en args.zoom (1,8x) y se abre hasta
        # 1,00x, de modo que el último frame queda con el mapa entero
        scale = 1.0 + (args.zoom - 1.0) * (1.0 - s)
        w = w0 / scale
        hh = w * args.height / args.width
        # vuelo: cúbica de Bézier del cluster al lado opuesto y vuelta al
        # centro — recorre el terreno en diagonal y aterriza centrado
        u = 1.0 - s
        px = u * u * u * dx + 3 * u * u * s * bx + 3 * u * s * s * cxo
        py = u * u * u * dy + 3 * u * u * s * by + 3 * u * s * s * cyo
        return cxs + px, cys + py, w, hh

    def draw_vectors(win, supersample=ss):
        """Copas + apices + marco en un overlay RGBA a resolución final."""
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
        # marco de la tesela
        dr.rectangle([ (x0 - x_left) / w * sw, (y_top - y1) / hh * sh,
                       (x1 - x_left) / w * sw, (y_top - y0) / hh * sh ],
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

    # --- nube cenital (misma ventana que el CHM durante la disolución) ---
    import pyvista as pv

    print("cargando nube ...")
    pts, rgb = load_cloud(cloud_path, args.n_points, "rgb")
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
        cam.position = (cx, cy, 500.0)
        cam.focal_point = (cx, cy, 0.0)
        cam.SetViewUp(0.0, 1.0, 0.0)
        cam.parallel_scale = hh / 2.0
        plotter.reset_camera_clipping_range()
        plotter.render()
        return Image.fromarray(plotter.screenshot()).convert("RGB")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo_chm_"))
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
