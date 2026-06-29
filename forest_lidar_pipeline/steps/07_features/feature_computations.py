from __future__ import annotations

import math

import numpy as np
from scipy.stats import kurtosis, skew


def compute_crown_volume_voxel(
    x: np.ndarray,
    y: np.ndarray,
    hag: np.ndarray,
    voxel_size: float = 0.5,
) -> float:
    if len(x) == 0:
        return 0.0
    x_min, y_min, z_min = float(np.min(x)), float(np.min(y)), float(np.min(hag))
    ix = ((np.asarray(x) - x_min) / voxel_size).astype(np.int64)
    iy = ((np.asarray(y) - y_min) / voxel_size).astype(np.int64)
    iz = ((np.asarray(hag) - z_min) / voxel_size).astype(np.int64)
    occupied = np.unique(np.column_stack([ix, iy, iz]), axis=0)
    return float(len(occupied) * (voxel_size**3))


def compute_height_percentiles(
    hag: np.ndarray,
    percentiles: list[float] | None = None,
) -> dict[str, float]:
    if percentiles is None:
        percentiles = [10, 25, 50, 75, 90, 95]
    if len(hag) == 0:
        return {f"h_p{p}": float("nan") for p in percentiles}
    vals = np.percentile(np.asarray(hag), percentiles, method="linear")
    return {f"h_p{p}": float(v) for p, v in zip(percentiles, vals)}


def compute_vertical_stats(hag: np.ndarray) -> dict[str, float]:
    if len(hag) == 0:
        return {"h_mean": float("nan"), "h_std": float("nan"),
                "h_skew": float("nan"), "h_kurt": float("nan"), "h_cv": float("nan")}
    h = np.asarray(hag, dtype=np.float64)
    mu = float(np.mean(h))
    s = float(np.std(h, ddof=0))
    ptp = float(np.ptp(h))
    if ptp == 0:
        sk = float("nan")
        ku = float("nan")
    else:
        sk = float(skew(h, bias=False)) if len(h) >= 3 else float("nan")
        ku = float(kurtosis(h, bias=False)) if len(h) >= 4 else float("nan")
    cv = s / mu if mu > 0 else float("nan")
    return {"h_mean": mu, "h_std": s, "h_skew": sk, "h_kurt": ku, "h_cv": cv}


def compute_hw_ratio(height_m: float, crown_area_m2: float) -> float:
    if crown_area_m2 <= 0 or height_m <= 0:
        return float("nan")
    return float(height_m / np.sqrt(crown_area_m2))


def compute_elongation(x: np.ndarray, y: np.ndarray) -> float:
    if len(x) < 3:
        return float("nan")
    coords = np.column_stack([np.asarray(x), np.asarray(y)])
    coords_centered = coords - np.mean(coords, axis=0)
    cov = np.cov(coords_centered, rowvar=False)
    if cov.size == 0 or np.allclose(cov, 0):
        return 1.0
    eigvals = np.linalg.eigvalsh(cov)
    eigvals = eigvals[eigvals > 0]
    if len(eigvals) < 2:
        return 1.0
    major, minor = float(eigvals[1]), float(eigvals[0])
    if minor <= 0:
        return 1.0
    return float(np.sqrt(major / minor))


def compute_solidity(x: np.ndarray, y: np.ndarray, crown_area_m2: float) -> float:
    if len(x) < 3 or crown_area_m2 <= 0:
        return float("nan")
    from shapely.geometry import MultiPoint
    coords = np.column_stack([np.asarray(x), np.asarray(y)])
    hull_area = float(MultiPoint(coords).convex_hull.area)
    if hull_area <= 0:
        return float("nan")
    return float(crown_area_m2 / hull_area)


def compute_intensity_stats(intensity: np.ndarray) -> dict[str, float]:
    if len(intensity) == 0:
        return {"intensity_mean": float("nan"), "intensity_std": float("nan"),
                "intensity_cv": float("nan")}
    i = np.asarray(intensity, dtype=np.float64)
    mu = float(np.mean(i))
    s = float(np.std(i, ddof=0))
    cv = s / mu if mu > 0 else float("nan")
    return {"intensity_mean": mu, "intensity_std": s, "intensity_cv": cv}


def compute_return_stats(
    return_num: np.ndarray,
    num_returns: np.ndarray,
) -> dict[str, float]:
    if len(return_num) == 0:
        return {"return_penetration_ratio": float("nan"),
                "mean_return_number": float("nan")}
    rn = np.asarray(return_num, dtype=np.float64)
    nr = np.asarray(num_returns, dtype=np.float64)
    penetration = float(np.mean(rn / nr)) if np.all(nr > 0) else float("nan")
    mean_rn = float(np.mean(rn))
    return {"return_penetration_ratio": penetration, "mean_return_number": mean_rn}


def compute_crown_asymmetry(x: np.ndarray, y: np.ndarray) -> float:
    if len(x) < 3:
        return float("nan")
    sx = float(skew(x, bias=False)) if len(x) >= 3 else 0.0
    sy = float(skew(y, bias=False)) if len(y) >= 3 else 0.0
    if math.isnan(sx):
        sx = 0.0
    if math.isnan(sy):
        sy = 0.0
    return float(np.sqrt(sx**2 + sy**2))


def compute_crown_eccentricity(
    x: np.ndarray,
    y: np.ndarray,
    hag: np.ndarray,
    crown_area_m2: float,
) -> float:
    if len(x) < 3 or crown_area_m2 <= 0:
        return float("nan")
    cx = float(np.mean(x))
    cy = float(np.mean(y))
    apex_idx = int(np.argmax(hag))
    ax = float(x[apex_idx])
    ay = float(y[apex_idx])
    dist = float(np.sqrt((ax - cx) ** 2 + (ay - cy) ** 2))
    equiv_r = float(np.sqrt(crown_area_m2 / math.pi))
    if equiv_r <= 0:
        return float("nan")
    return float(dist / equiv_r)


def compute_rgb_stats(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
    scale_8bit: bool = True,
    percentiles: list[float] | None = None,
) -> dict[str, float]:
    if percentiles is None:
        percentiles = [10, 25, 50, 75, 90, 95]
    result: dict[str, float] = {}
    if len(red) == 0:
        _fill_rgb_nan(result, percentiles)
        return result
    r = np.asarray(red, dtype=np.float64)
    g = np.asarray(green, dtype=np.float64)
    b = np.asarray(blue, dtype=np.float64)
    if scale_8bit:
        r = r / 256.0
        g = g / 256.0
        b = b / 256.0
    for ch_name, ch in [("r", r), ("g", g), ("b", b)]:
        result[f"mean_{ch_name}"] = float(np.mean(ch))
        result[f"std_{ch_name}"] = float(np.std(ch, ddof=0))
        result[f"median_{ch_name}"] = float(np.median(ch))
        for p in percentiles:
            result[f"p{p}_{ch_name}"] = float(np.percentile(ch, p, method="linear"))
    r_sum = r.sum()
    g_sum = g.sum()
    b_sum = b.sum()
    eps = 1e-12
    result["ratio_rg"] = float(r_sum / g_sum) if g_sum > eps else float("nan")
    result["ratio_rb"] = float(r_sum / b_sum) if b_sum > eps else float("nan")
    result["ratio_gb"] = float(g_sum / b_sum) if b_sum > eps else float("nan")
    return result


def _fill_rgb_nan(result: dict[str, float], percentiles: list[float]) -> None:
    for ch in ("r", "g", "b"):
        result[f"mean_{ch}"] = float("nan")
        result[f"std_{ch}"] = float("nan")
        result[f"median_{ch}"] = float("nan")
        for p in percentiles:
            result[f"p{p}_{ch}"] = float("nan")
    for ratio in ("ratio_rg", "ratio_rb", "ratio_gb"):
        result[ratio] = float("nan")
