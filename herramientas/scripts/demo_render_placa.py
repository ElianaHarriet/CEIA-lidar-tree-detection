#!/usr/bin/env python3
"""Clip 3 de la demo: placa minimalista del flujo (131M → etapas DVC → 2.442).

Salida: PNG 1920x1080.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_placa.py
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties, fontManager

for f in ("/System/Library/Fonts/Supplemental/Arial.ttf",
          "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
    if Path(f).exists():
        fontManager.addfont(f)

BG = "#0b0f14"
TEXT = "#f5f6f8"
MUTED = "#8b949e"
C_BLUE = "#58a6ff"    # datos de entrada
C_ORANGE = "#f0883e"  # pipeline
C_GREEN = "#56d364"   # producto
BOLD = FontProperties(fname="/System/Library/Fonts/Supplemental/Arial Bold.ttf")
REG = FontProperties(fname="/System/Library/Fonts/Supplemental/Arial.ttf")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="../visuales/demo/placa_flujo.png")
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(19.2, 10.8), dpi=100)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    ax.text(50, 88, "E L   D E T R Á S   D E   E S C E N A", ha="center",
            va="center", fontproperties=BOLD, fontsize=26, color=MUTED)
    ax.plot([38, 62], [82, 82], color="#30363d", lw=2)

    bloques = [
        ("131 M", 76, "puntos en la nube\nde entrada", C_BLUE),
        ("más de 50", 56, "etapas DVC\nreproducibles", C_ORANGE),
        ("2.442", 76, "árboles segmentados\nF1 de 0,82", C_GREEN),
    ]
    xs = [16, 50, 84]
    nums = []
    for (num, size, pie, color), x in zip(bloques, xs):
        t = ax.text(x, 57, num, ha="center", va="center",
                    fontproperties=BOLD, fontsize=size, color=color)
        nums.append(t)
        ax.text(x, 39, pie, ha="center", va="center",
                fontproperties=REG, fontsize=26, color=TEXT, linespacing=1.5)

    # flechas en el centro exacto entre números (tras medir cajas)
    fig.canvas.draw()
    inv = ax.transData.inverted()
    for i in (0, 1):
        r1 = nums[i].get_window_extent()
        r2 = nums[i + 1].get_window_extent()
        mid = inv.transform(((r1.x1 + r2.x0) / 2, (r1.y0 + r1.y1) / 2))
        ax.text(mid[0], 57, "→", ha="center", va="center",
                fontproperties=REG, fontsize=44, color="#484f58")

    ax.text(50, 10, "CEIA FIUBA / INTA Yuto  ·  pipeline LiDAR reproducible con DVC",
            ha="center", va="center", fontproperties=REG, fontsize=20, color=MUTED)

    fig.savefig(out, facecolor=BG, bbox_inches=None)
    print(f"listo: {out}")


if __name__ == "__main__":
    main()
