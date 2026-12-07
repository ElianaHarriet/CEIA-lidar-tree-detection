#!/usr/bin/env python3
"""Clip de la demo: el mapa del sitio se parte en las 54 teselas.

Muestra el CHM global del sitio, traza la grilla del tiling (tiling.py) y
luego "desarma" el rompecabezas: cada pieza se aleja del centro dejando
huecos con el color de fondo, para ver el paso de teselado.

  - tiling.py corta celdas de 100 m con 15 m de solape a cada lado: las
    teselas crudas se solapan 30 m entre vecinas. Cada pieza se recorta a
    SU celda (intersección celda ∩ bbox), así el rompecabezas no se solapa,
    los píxeles se reparten una sola vez y las líneas de grilla no se
    duplican.
  - Lo que no tiene pieza, no tiene dato: los huecos son fondo, no CHM.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_tiles_sitio.py --test
  uv run python ../herramientas/scripts/demo_render_tiles_sitio.py
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo_render_chm import BG_RGB, FFMPEG, TILE_BORDER, TILE_BORDER_W  # noqa: E402
from demo_render_chm_sitio import CHM_RES, build_site_chm  # noqa: E402
from demo_render_nube import smoothstep  # noqa: E402

GRID_IN = 35          # frames en trazar la grilla (1,2 s)
EXPLODE_IN = 35       # inicio del desarme
EXPLODE_OUT = 165     # fin del desarme
K_MAX = 0.35          # factor de expansión: hueco entre celdas ≈ 0,35 × 100 m
MARGIN = 150.0        # m de aire alrededor del sitio (cubre el desarme)
ZOOM_START = 1.04     # leve acercamiento inicial que se abre con el tiempo
CELL = 100.0          # celda de la grilla de tiling (tile_size)
OVERLAP = 15.0        # solape de tiling: tesela real = celda + 2 × 15 m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tiles-dir", default="data/04_features/normalized_tiles")
    ap.add_argument("--out", default="../visuales/demo/clip_03_teselado_sitio.mp4")
    ap.add_argument("--frames", type=int, default=210)
    ap.add_argument("--fps", type=int, default=30)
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

    # --- CHM global y recorte por celda de tiling ---
    print("construyendo CHM global ...")
    chm, (gx0, gy0, gx1, gy1) = build_site_chm(tiles, CHM_RES)
    tw, th = gx1 - gx0, gy1 - gy0
    cxs, cys = (gx0 + gx1) / 2, (gy0 + gy1) / 2

    # Origen de la grilla de tiling.py (tile_size=100, overlap=15): para una
    # tesela de 130 m, x0 = bx + col·100 − 15. La mediana sobre las teselas
    # completas da el origen exacto (coincide con los bounds de la nube cruda).
    idx = []
    for p, _ in tiles:
        m = re.search(r"tile_(\d+)_(\d+)", p.name)
        if not m:
            sys.exit(f"nombre de tesela inesperado: {p.name}")
        idx.append((int(m.group(1)), int(m.group(2))))
    span = CELL + 2 * OVERLAP
    full = [n for n, (_, b) in enumerate(tiles)
            if abs((b[2] - b[0]) - span) < 1 and abs((b[3] - b[1]) - span) < 1]
    bx = float(np.median([tiles[n][1][0] + OVERLAP - idx[n][0] * CELL
                          for n in full]))
    by = float(np.median([tiles[n][1][1] + OVERLAP - idx[n][1] * CELL
                          for n in full]))
    ncols = max(c for c, _ in idx) + 1
    nrows = max(r for _, r in idx) + 1
    gcx, gcy = bx + ncols * CELL / 2, by + nrows * CELL / 2
    print(f"grilla: bx={bx:.1f} by={by:.1f}  {ncols}x{nrows} celdas de "
          f"{CELL:.0f} m  (teselas completas: {len(full)})")

    # Pieza = intersección celda ∩ bbox de la tesela. La celda es el territorio
    # exclusivo de la tesela (el solape queda en la vecina), así que las piezas
    # no se solapan y la fase estática reconstruye el CHM sin costuras.
    crops, rects, centers = [], [], []
    for (col, row), (_, (x0, y0, x1, y1)) in zip(idx, tiles):
        wx0, wx1 = max(x0, bx + col * CELL), min(x1, bx + (col + 1) * CELL)
        wy0, wy1 = max(y0, by + row * CELL), min(y1, by + (row + 1) * CELL)
        if wx1 - wx0 < CHM_RES or wy1 - wy0 < CHM_RES:
            continue  # sin dato en su celda: el dato es de la tesela vecina
        px0 = int(round((wx0 - gx0) / CHM_RES))
        px1 = int(round((wx1 - gx0) / CHM_RES))
        py0 = int(round((gy1 - wy1) / CHM_RES))
        py1 = int(round((gy1 - wy0) / CHM_RES))
        if px1 - px0 < 1 or py1 - py0 < 1:
            continue
        crops.append(Image.fromarray(chm[py0:py1, px0:px1]))
        rects.append((wx0, wy0, wx1, wy1))
        centers.append((bx + (col + 0.5) * CELL, by + (row + 0.5) * CELL))
    centers = np.asarray(centers)
    print(f"piezas: {len(crops)} de {len(tiles)} teselas")

    # --- encuadre: sitio + aire para el desarme, 16:9 ---
    # Extensión máxima del desarme: la celda del borde se aleja del centro
    # (mitad de grilla − media celda) × K_MAX y aún conserva su media celda.
    ex_hw = (ncols * CELL / 2 - CELL / 2) * (1 + K_MAX) + CELL / 2
    ex_hh = (nrows * CELL / 2 - CELL / 2) * (1 + K_MAX) + CELL / 2
    need_w = 2 * (max(ex_hw + abs(gcx - cxs), tw / 2) + MARGIN)
    need_h = 2 * (max(ex_hh + abs(gcy - cys), th / 2) + MARGIN)
    w_base = max(need_w, need_h * args.width / args.height)
    h_base = w_base * args.height / args.width
    print(f"encuadre: {w_base:.0f} x {h_base:.0f} m")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="demo_tiles_"))
    try:
        for i in range(args.frames):
            t = i / max(args.frames - 1, 1)
            z = ZOOM_START - (ZOOM_START - 1.0) * t
            w = w_base / z
            hh = w * args.height / args.width
            x_left = cxs - w / 2
            y_top = cys + hh / 2

            def sx(wx):
                return (wx - x_left) / w * args.width

            def sy(wy):
                return (y_top - wy) / hh * args.height

            # desarme: expansión uniforme de la grilla — cada pieza se aleja
            # del centro en proporción a su celda, así el hueco entre vecinas
            # es el mismo en todo el mapa (0,35 × 100 m ≈ 35 m)
            if i <= EXPLODE_IN:
                k = 0.0
            else:
                # clamp: sin él, t>1 retrae el desarme (smoothstep baja)
                t_ex = min(1.0, (i - EXPLODE_IN) / (EXPLODE_OUT - EXPLODE_IN))
                k = K_MAX * smoothstep(t_ex)
            disp = (centers - (gcx, gcy)) * k

            img = Image.new("RGB", (args.width, args.height), BG_RGB)
            for n, crop in enumerate(crops):
                x0, y0, x1, y1 = rects[n]
                ox, oy = disp[n]
                box = (int(round(sx(x0 + ox))), int(round(sy(y1 + oy))),
                       int(round(sx(x1 + ox))), int(round(sy(y0 + oy))))
                bw, bh = box[2] - box[0], box[3] - box[1]
                if bw < 1 or bh < 1:
                    continue
                img.paste(crop.resize((bw, bh), Image.LANCZOS), (box[0], box[1]))

            # grilla de tiling (se traza al inicio, después viaja con cada pieza)
            a = int(255 * smoothstep(min(i / GRID_IN, 1.0)))
            if a > 0:
                ov = Image.new("RGBA", (args.width * 2, args.height * 2),
                               (0, 0, 0, 0))
                dr = ImageDraw.Draw(ov)
                col = (TILE_BORDER[0], TILE_BORDER[1], TILE_BORDER[2], a)
                for n, (x0, y0, x1, y1) in enumerate(rects):
                    ox, oy = disp[n]
                    dr.rectangle([sx(x0 + ox) * 2, sy(y1 + oy) * 2,
                                  sx(x1 + ox) * 2, sy(y0 + oy) * 2],
                                 outline=col, width=TILE_BORDER_W)
                img = Image.alpha_composite(img.convert("RGBA"),
                                            ov.resize((args.width, args.height),
                                                      Image.LANCZOS)).convert("RGB")

            if args.test:
                if i in (0, GRID_IN + 10, 100, args.frames - 1):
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
