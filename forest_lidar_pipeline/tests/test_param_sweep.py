"""Tests for param_sweep_segmentation helpers."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "python"))

sweep = importlib.import_module("param_sweep_segmentation")
_f_beta = sweep._f_beta
_build_focused_grid = sweep._build_focused_grid
GRID = sweep.GRID


# ── _f_beta ──────────────────────────────────────────────────────────────────

class TestFBeta:
    def test_perfect_precision_and_recall(self):
        assert _f_beta(1.0, 1.0) == pytest.approx(1.0)

    def test_zero_precision(self):
        assert _f_beta(0.0, 1.0) == pytest.approx(0.0)

    def test_zero_recall(self):
        assert _f_beta(1.0, 0.0) == pytest.approx(0.0)

    def test_both_zero(self):
        assert _f_beta(0.0, 0.0) == pytest.approx(0.0)

    def test_weights_precision_over_recall(self):
        # High precision, low recall should outscore high recall, low precision
        high_prec = _f_beta(precision=0.9, recall=0.4)
        high_recall = _f_beta(precision=0.4, recall=0.9)
        assert high_prec > high_recall

    def test_formula_manual(self):
        # F_0.5 = 1.25 * p * r / (0.25 * p + r)
        p, r = 0.8, 0.6
        expected = 1.25 * p * r / (0.25 * p + r)
        assert _f_beta(p, r) == pytest.approx(expected)


# ── _build_focused_grid ──────────────────────────────────────────────────────

class TestBuildFocusedGrid:
    """_build_focused_grid returns one-hot neighbors of the best combo."""

    BEST = {
        "hmin": 3.0,
        "window_size_a": 2.5,
        "window_size_b": 0.75,
        "chm_smooth_sigma": 2.0,
        "apex_nms_dist": 2.0,
        "min_crown_area_m2": 0.0,
        "watershed_compactness": 0.0,
    }

    def test_returns_list_of_dicts(self):
        result = _build_focused_grid(self.BEST, GRID)
        assert isinstance(result, list)
        assert all(isinstance(c, dict) for c in result)

    def test_all_keys_present(self):
        result = _build_focused_grid(self.BEST, GRID)
        for combo in result:
            assert set(combo.keys()) == set(GRID.keys())

    def test_each_neighbor_differs_by_exactly_one_param(self):
        result = _build_focused_grid(self.BEST, GRID)
        for combo in result:
            diffs = sum(1 for k in GRID if combo[k] != self.BEST[k])
            assert diffs == 1, f"Expected 1 diff, got {diffs}: {combo}"

    def test_no_duplicate_combos(self):
        result = _build_focused_grid(self.BEST, GRID)
        tuples = [tuple(sorted(c.items())) for c in result]
        assert len(tuples) == len(set(tuples))

    def test_best_itself_not_included(self):
        result = _build_focused_grid(self.BEST, GRID)
        assert self.BEST not in result

    def test_count_matches_expected(self):
        # For each param, all other values in that param's list (excluding best value)
        expected = sum(len(vals) - 1 for vals in GRID.values())
        result = _build_focused_grid(self.BEST, GRID)
        assert len(result) == expected

    def test_best_at_boundary_no_out_of_range(self):
        # When best value is at the start of a list, still only valid grid values
        best_boundary = dict(self.BEST)
        best_boundary["hmin"] = 2.0  # first element
        result = _build_focused_grid(best_boundary, GRID)
        for combo in result:
            assert combo["hmin"] in GRID["hmin"]
