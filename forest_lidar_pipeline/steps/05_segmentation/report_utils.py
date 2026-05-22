"""Utility functions for building per-tree output reports."""

from __future__ import annotations

from pathlib import Path

import numpy as np

HEIGHT_THRESHOLDS = (5.0, 10.0, 15.0, 20.0)
POINT_COUNT_THRESHOLDS = (1, 5, 6, 20, 21, 50)


def _compute_stats(values: np.ndarray) -> dict[str, float]:
    """Return descriptive stats rounded to 3 decimals."""
    if values.size == 0:
        return {
            "count": 0,
            "min": 0.0,
            "max": 0.0,
            "mean": 0.0,
            "median": 0.0,
            "std": 0.0,
            "sum": 0.0,
            "p05": 0.0,
            "p25": 0.0,
            "p75": 0.0,
            "p95": 0.0,
        }

    return {
        "count": int(values.size),
        "min": round(float(np.min(values)), 3),
        "max": round(float(np.max(values)), 3),
        "mean": round(float(np.mean(values)), 3),
        "median": round(float(np.median(values)), 3),
        "std": round(float(np.std(values)), 3),
        "sum": round(float(np.sum(values)), 3),
        "p05": round(float(np.percentile(values, 5)), 3),
        "p25": round(float(np.percentile(values, 25)), 3),
        "p75": round(float(np.percentile(values, 75)), 3),
        "p95": round(float(np.percentile(values, 95)), 3),
    }


def _compute_height_classes(heights: np.ndarray) -> dict[str, int]:
    """Return tree counts by height classes in meters."""
    if heights.size == 0:
        return {"lt_5m": 0, "5_to_10m": 0, "10_to_15m": 0, "15_to_20m": 0, "gte_20m": 0}

    return {
        "lt_5m": int(np.sum(heights < 5.0)),
        "5_to_10m": int(np.sum((heights >= 5.0) & (heights < 10.0))),
        "10_to_15m": int(np.sum((heights >= 10.0) & (heights < 15.0))),
        "15_to_20m": int(np.sum((heights >= 15.0) & (heights < 20.0))),
        "gte_20m": int(np.sum(heights >= 20.0)),
    }


def _compute_point_count_classes(point_counts: np.ndarray) -> dict[str, int]:
    """Return tree counts by point-density classes."""
    if point_counts.size == 0:
        return {"1_to_5": 0, "6_to_20": 0, "21_to_50": 0, "gt_50": 0}

    return {
        "1_to_5": int(np.sum((point_counts >= 1) & (point_counts <= 5))),
        "6_to_20": int(np.sum((point_counts >= 6) & (point_counts <= 20))),
        "21_to_50": int(np.sum((point_counts >= 21) & (point_counts <= 50))),
        "gt_50": int(np.sum(point_counts > 50)),
    }


def _relative_or_str(path: Path, base: Path) -> str:
    """Return path relative to base if possible, otherwise absolute string."""
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)
