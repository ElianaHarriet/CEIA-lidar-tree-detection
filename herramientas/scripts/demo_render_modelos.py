#!/usr/bin/env python3
"""Clip 4 de la demo: gráfico limpio de comparación de modelos.

Toma las métricas reales de consolidated_report.json (macro-F1, CV espacial
3-fold, media ± desvío). Salida: PNG 1920x1080.

Uso:
  cd forest_lidar_pipeline
  uv run python ../herramientas/scripts/demo_render_modelos.py
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.font_manager import FontProperties, fontManager

for f in ("/System/Library/Fonts/Supplemental/Arial.ttf",
          "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
    if Path(f).exists():
        fontManager.addfont(f)

BG = "#0b0f14"
TEXT = "#f5f6f8"
MUTED = "#8b949e"
GRID = "#21262d"
BOLD = FontProperties(fname="/System/Library/Fonts/Supplemental/Arial Bold.ttf")
REG = FontProperties(fname="/System/Library/Fonts/Supplemental/Arial.ttf")

# orden de la locución, etiquetas de video, colores
MODELOS = [
    ("baseline_rf", "Random\nForest", "#f0883e"),
    ("baseline_xgb", "XGBoost", "#58a6ff"),
    ("baseline_lgbm", "LightGBM", "#58a6ff"),
    ("pointnet", "PointNet++\n(Deep Learning)", "#bc8cff"),
]


def es(v: float) -> str:
    return f"{v:.3f}".replace(".", ",")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report",
                    default="data/06_reporting/consolidated_report/consolidated_report.json")
    ap.add_argument("--out", default="../visuales/demo/grafico_modelos.png")
    args = ap.parse_args()

    d = json.loads(Path(args.report).read_text())
    models = d["models_grupo"]

    labels, means, stds, colors = [], [], [], []
    for key, label, color in MODELOS:
        m = models[key]
        labels.append(label)
        means.append(m["macro_f1"])
        stds.append(m["macro_f1_std"])
        colors.append(color)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(19.2, 10.8), dpi=100)
    fig.patch.set_facecolor(BG)
    ax.set_facecolor(BG)

    x = np.arange(len(labels))
    ax.bar(x, means, width=0.52, color=colors, zorder=3, edgecolor="none")
    for xi, m, s, c in zip(x, means, stds, colors):
        ax.errorbar(xi, m, yerr=s, fmt="none", ecolor=c, elinewidth=3,
                    capsize=10, capthick=3, zorder=4)

    for xi, m, s, c in zip(x, means, stds, colors):
        ax.text(xi, m + s + 0.045, es(m), ha="center", va="bottom",
                fontproperties=BOLD, fontsize=34, color=c)
        ax.text(xi, m + s + 0.015, "  ± " + es(s), ha="center", va="bottom",
                fontproperties=REG, fontsize=19, color=MUTED)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontproperties=REG, fontsize=30, color=TEXT)
    ax.set_ylim(0, 0.95)
    ax.set_yticks(np.arange(0, 1.0, 0.2))
    ax.set_yticklabels([f"{v:.1f}".replace(".", ",") for v in np.arange(0, 1.0, 0.2)],
                       fontproperties=REG, fontsize=22, color=MUTED)
    ax.set_ylabel("macro-F1 (CV espacial 3-fold)", fontproperties=REG,
                  fontsize=24, color=MUTED, labelpad=18)
    ax.yaxis.grid(True, color=GRID, lw=1.5, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(axis="both", length=0)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.83, bottom=0.24)

    fig.text(0.07, 0.94, "¿Más complejidad = mejor resultado?",
             fontproperties=BOLD, fontsize=44, color=TEXT, ha="left")
    fig.text(0.07, 0.885,
             "38 árboles etiquetados en campo · grupos ecológicos · features 3D de copa",
             fontproperties=REG, fontsize=26, color=MUTED, ha="left")
    fig.text(0.5, 0.055,
             "Random Forest gana con menos complejidad sobre la estructura 3D de la copa  ·  "
             "PointNet++ entrenado en el clúster Mendieta (UNC)",
             fontproperties=REG, fontsize=21, color=MUTED, ha="center", va="center")

    fig.savefig(out, facecolor=BG)
    print(f"listo: {out}")


if __name__ == "__main__":
    main()
