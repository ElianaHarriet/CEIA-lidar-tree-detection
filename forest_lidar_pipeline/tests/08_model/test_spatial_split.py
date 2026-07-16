from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_spec = importlib.util.spec_from_file_location(
    "spatial_split",
    Path(__file__).parent.parent.parent / "steps" / "08_model" / "spatial_split.py",
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)
get_primary_tile = mod.get_primary_tile


class TestGetTileIndex:
    def test_point_inside_first_tile(self):
        i, j = get_primary_tile(
            4444232.98, 7514369.82, 4444222.98, 7514359.82, tile_size=100
        )
        assert i == 0
        assert j == 0

    def test_point_at_tile_boundary(self):
        i, j = get_primary_tile(
            4444322.98, 7514359.82, 4444222.98, 7514359.82, tile_size=100
        )
        assert i == 1
        assert j == 0

    def test_point_from_labeled_data(self):
        i, j = get_primary_tile(
            4444613.89, 7514942.32, 4444222.98, 7514359.82, tile_size=100
        )
        assert i == 3
        assert j == 5
