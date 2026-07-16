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
