from __future__ import annotations

import argparse
import logging

import geopandas as gpd
import laspy
import numpy as np
import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)


def get_primary_tile(
    x: float, y: float, origin_x: float, origin_y: float, tile_size: float = 100.0
) -> tuple[int, int]:
    i = int(np.floor((x - origin_x) / tile_size))
    j = int(np.floor((y - origin_y) / tile_size))
    return i, j


def assign_fold(
    trees: list[dict], n_folds: int = 3, method: str = "y_contiguous"
) -> list[dict]:
    if method != "y_contiguous":
        raise ValueError(f"Unknown method: {method}")

    sorted_trees = sorted(trees, key=lambda t: t["y"])
    n = len(sorted_trees)
    fold_size = max(n // n_folds, 1)

    for idx, tree in enumerate(sorted_trees):
        fold = min(idx // fold_size, n_folds - 1)
        tree["fold_id"] = fold

    return sorted_trees
