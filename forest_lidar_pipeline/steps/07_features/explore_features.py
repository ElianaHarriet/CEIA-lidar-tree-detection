"""Exploratory feature analysis: correlation matrix, heatmap, and distributions.

Run on demand (not wired into DVC):
    uv run python steps/07_features/explore_features.py [--show]

Outputs:
    - data/06_reporting/features_correlation_matrix.csv
    - data/06_reporting/features_correlation_heatmap.png
    - data/06_reporting/features_distributions.png
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

REPO_ROOT = Path(__file__).resolve().parents[2]
PARQUET_PATH = REPO_ROOT / "data" / "04_features" / "tree_features.parquet"
OUT_DIR = REPO_ROOT / "data" / "06_reporting"

EXCLUDE_COLS = {"treeID", "qc_flag"}

# Order features by category for cleaner display
CAT_ORDER = [
    "height_m", "crown_area_m2", "n_points",
    "crown_volume_m3", "point_density_2d", "point_density_3d",
    "h_p10", "h_p25", "h_p50", "h_p75", "h_p90", "h_p95",
    "h_mean", "h_std", "h_cv", "h_skew", "h_kurt",
    "hw_ratio",
    "crown_elongation", "crown_asymmetry", "crown_eccentricity", "crown_solidity",
    "intensity_mean", "intensity_std", "intensity_cv",
    "return_penetration_ratio", "mean_return_number",
]


def load_features(path: Path) -> pd.DataFrame:
    return pd.read_parquet(path)


def compute_correlation_matrix(df: pd.DataFrame) -> pd.DataFrame:
    feat_cols = [c for c in CAT_ORDER if c in df.columns]
    return df[feat_cols].corr(method="pearson")


def plot_heatmap(corr: pd.DataFrame, output_path: Path) -> None:
    mask = np.triu(np.ones_like(corr, dtype=bool), k=1)
    fig, ax = plt.subplots(figsize=(14, 12))
    sns.heatmap(
        corr, mask=mask, annot=True, fmt=".2f", cmap="RdBu_r",
        vmin=-1, vmax=1, center=0, square=True,
        linewidths=0.5, cbar_kws={"shrink": 0.75},
        ax=ax,
    )
    ax.set_title("Feature Correlation Matrix (Pearson)", fontsize=14, pad=20)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Heatmap saved to {output_path}")


def plot_distributions(df: pd.DataFrame, output_path: Path) -> None:
    feat_cols = [c for c in CAT_ORDER if c in df.columns]
    n_cols = 5
    n_rows = int(np.ceil(len(feat_cols) / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(4 * n_cols, 3 * n_rows))
    axes = axes.flatten()
    for i, col in enumerate(feat_cols):
        data = df[col].dropna()
        axes[i].hist(data, bins=50, color="steelblue", edgecolor="white", alpha=0.8)
        axes[i].set_title(col, fontsize=9)
        axes[i].tick_params(axis="both", labelsize=7)
    for j in range(i + 1, len(axes)):
        axes[j].set_visible(False)
    fig.suptitle("Feature Distributions", fontsize=14, y=1.02)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"Distributions saved to {output_path}")


def print_top_correlations(corr: pd.DataFrame, top_n: int = 15) -> None:
    pairs = (
        corr.where(~np.eye(corr.shape[0], dtype=bool))
        .unstack()
        .dropna()
        .sort_values(ascending=False)
    )
    seen = set()
    print(f"\nTop {top_n} feature correlations (|r| > 0):")
    print(f"{'Feature A':<30} {'Feature B':<30} {'r':>8}")
    print("-" * 70)
    count = 0
    for (a, b), r in pairs.items():
        key = tuple(sorted([a, b]))
        if key in seen:
            continue
        seen.add(key)
        print(f"{a:<30} {b:<30} {r:>+8.4f}")
        count += 1
        if count >= top_n:
            break
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Explore tree features")
    parser.add_argument("--show", action="store_true", help="Display plots interactively")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Loading features from {PARQUET_PATH}...")
    df = load_features(PARQUET_PATH)
    print(f"Loaded {len(df)} trees, {len(df.columns)} columns")

    corr = compute_correlation_matrix(df)
    print(f"Correlation matrix: {corr.shape[0]} features")

    corr.to_csv(OUT_DIR / "features_correlation_matrix.csv")
    print(f"CSV saved to {OUT_DIR / 'features_correlation_matrix.csv'}")

    plot_heatmap(corr, OUT_DIR / "features_correlation_heatmap.png")
    plot_distributions(df, OUT_DIR / "features_distributions.png")

    print_top_correlations(corr)

    if args.show:
        plt.show()


if __name__ == "__main__":
    main()
