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


def compute_vegetation_indices(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
) -> dict[str, float]:
    if len(red) == 0:
        return {k: float("nan") for k in ("gli", "vari", "exg", "exgr", "ndi", "tgi", "rgbvi", "veg")}
    r = np.asarray(red, dtype=np.float64) / 256.0
    g = np.asarray(green, dtype=np.float64) / 256.0
    b = np.asarray(blue, dtype=np.float64) / 256.0
    eps = 1e-12

    gli = float(np.mean((2 * g - r - b) / (2 * g + r + b + eps)))
    denom_vari = g + r - b
    vari = float(np.mean(np.where(np.abs(denom_vari) > eps, (g - r) / denom_vari, 0.0)))
    exg = float(np.mean(2 * g - r - b))
    exgr = float(np.mean((2 * g - r - b) - (1.4 * r - g)))
    denom_ndi = g + r
    ndi = float(np.mean(np.where(np.abs(denom_ndi) > eps, (g - r) / denom_ndi, 0.0)))
    tgi = float(np.mean(-0.5 * ((r - b) * (r - g) - (r - b) * (g - b))))
    denom_rgbvi = g**2 + r * b
    rgbvi = float(np.mean(np.where(np.abs(denom_rgbvi) > eps, (g**2 - r * b) / denom_rgbvi, 0.0)))
    denom_veg = r**0.667 * b**0.333
    veg = float(np.mean(np.where(np.abs(denom_veg) > eps, g / denom_veg, 0.0)))

    return {"gli": gli, "vari": vari, "exg": exg, "exgr": exgr,
            "ndi": ndi, "tgi": tgi, "rgbvi": rgbvi, "veg": veg}


def compute_normalized_rgb(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
) -> dict[str, float]:
    if len(red) == 0:
        return {k: float("nan") for k in ("r_norm", "g_norm", "b_norm",
                                           "brightness", "saturation_mean", "saturation_std")}
    r = np.asarray(red, dtype=np.float64) / 256.0
    g = np.asarray(green, dtype=np.float64) / 256.0
    b = np.asarray(blue, dtype=np.float64) / 256.0
    total = r + g + b
    eps = 1e-12
    r_norm = float(np.mean(r / (total + eps)))
    g_norm = float(np.mean(g / (total + eps)))
    b_norm = float(np.mean(b / (total + eps)))
    brightness = float(np.mean(total / 3.0))
    sat = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    saturation_mean = float(np.mean(sat))
    saturation_std = float(np.std(sat, ddof=0))
    return {"r_norm": r_norm, "g_norm": g_norm, "b_norm": b_norm,
            "brightness": brightness,
            "saturation_mean": saturation_mean, "saturation_std": saturation_std}


def compute_spectral_texture(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
) -> dict[str, float]:
    result: dict[str, float] = {}
    if len(red) == 0:
        for k in ("skew_r", "skew_g", "skew_b", "kurt_r", "kurt_g", "kurt_b",
                  "range_r", "range_g", "range_b",
                  "corr_rg", "corr_rb", "corr_gb"):
            result[k] = float("nan")
        return result
    r = np.asarray(red, dtype=np.float64) / 256.0
    g = np.asarray(green, dtype=np.float64) / 256.0
    b = np.asarray(blue, dtype=np.float64) / 256.0

    for ch_name, ch in [("r", r), ("g", g), ("b", b)]:
        result[f"range_{ch_name}"] = float(np.max(ch) - np.min(ch))
        result[f"skew_{ch_name}"] = float(skew(ch, bias=False)) if len(ch) >= 3 else float("nan")
        result[f"kurt_{ch_name}"] = float(kurtosis(ch, bias=False)) if len(ch) >= 4 else float("nan")

    corr = np.corrcoef(np.column_stack([r, g, b]), rowvar=False)
    if corr.shape == (3, 3):
        result["corr_rg"] = float(corr[0, 1])
        result["corr_rb"] = float(corr[0, 2])
        result["corr_gb"] = float(corr[1, 2])
    else:
        result["corr_rg"] = float("nan")
        result["corr_rb"] = float("nan")
        result["corr_gb"] = float("nan")
    return result


def compute_apex_rgb(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
    hag: np.ndarray,
    scale_8bit: bool = True,
) -> dict[str, float]:
    if len(red) == 0:
        return {"apex_r": float("nan"), "apex_g": float("nan"), "apex_b": float("nan")}
    r = np.asarray(red, dtype=np.float64)
    g = np.asarray(green, dtype=np.float64)
    b = np.asarray(blue, dtype=np.float64)
    h = np.asarray(hag, dtype=np.float64)
    if scale_8bit:
        r = r / 256.0
        g = g / 256.0
        b = b / 256.0
    apex_idx = int(np.argmax(h))
    return {"apex_r": float(r[apex_idx]), "apex_g": float(g[apex_idx]), "apex_b": float(b[apex_idx])}


def compute_vertical_rgb(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
    hag: np.ndarray,
    scale_8bit: bool = True,
) -> dict[str, float]:
    result: dict[str, float] = {}
    if len(red) == 0:
        for k in ("upper_r", "upper_g", "upper_b", "lower_r", "lower_g", "lower_b",
                  "gradient_r", "gradient_g", "gradient_b"):
            result[k] = float("nan")
        return result
    r = np.asarray(red, dtype=np.float64)
    g = np.asarray(green, dtype=np.float64)
    b = np.asarray(blue, dtype=np.float64)
    h = np.asarray(hag, dtype=np.float64)
    if scale_8bit:
        r = r / 256.0
        g = g / 256.0
        b = b / 256.0
    median_h = float(np.median(h))
    upper_mask = h >= median_h
    lower_mask = h < median_h
    has_upper = np.any(upper_mask)
    has_lower = np.any(lower_mask)
    for ch_name, ch in [("r", r), ("g", g), ("b", b)]:
        upper_mean = float(np.mean(ch[upper_mask])) if has_upper else float("nan")
        lower_mean = float(np.mean(ch[lower_mask])) if has_lower else float("nan")
        if not has_upper:
            upper_mean = lower_mean
        if not has_lower:
            lower_mean = upper_mean
        result[f"upper_{ch_name}"] = upper_mean
        result[f"lower_{ch_name}"] = lower_mean
        result[f"gradient_{ch_name}"] = upper_mean - lower_mean if not (math.isnan(upper_mean) or math.isnan(lower_mean)) else float("nan")
    return result


def compute_sunlit_shaded(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
    brightness_threshold: float = 0.5,
) -> dict[str, float]:
    result: dict[str, float] = {}
    if len(red) == 0:
        for k in ("sunlit_fraction", "sunlit_r_mean", "sunlit_g_mean", "sunlit_b_mean",
                  "shaded_r_mean", "shaded_g_mean", "shaded_b_mean"):
            result[k] = float("nan")
        return result
    r = np.asarray(red, dtype=np.float64) / 256.0
    g = np.asarray(green, dtype=np.float64) / 256.0
    b = np.asarray(blue, dtype=np.float64) / 256.0
    brightness = (r + g + b) / 3.0 / 255.0
    sunlit_mask = brightness >= brightness_threshold
    shaded_mask = brightness < brightness_threshold
    n_total = len(brightness)
    n_sunlit = int(np.sum(sunlit_mask))
    result["sunlit_fraction"] = float(n_sunlit / n_total) if n_total > 0 else float("nan")

    for ch_name, ch, in [("r", r), ("g", g), ("b", b)]:
        result[f"sunlit_{ch_name}_mean"] = float(np.mean(ch[sunlit_mask])) if n_sunlit > 0 else float("nan")
        result[f"shaded_{ch_name}_mean"] = float(np.mean(ch[shaded_mask])) if n_sunlit < n_total else float("nan")
    return result


def compute_spectral_correlations(
    red: np.ndarray,
    green: np.ndarray,
    blue: np.ndarray,
    hag: np.ndarray,
    intensity: np.ndarray,
) -> dict[str, float]:
    result: dict[str, float] = {}
    if len(red) < 3:
        for k in ("corr_hag_r", "corr_hag_g", "corr_hag_b",
                  "corr_intensity_r", "corr_intensity_g", "corr_intensity_b"):
            result[k] = float("nan")
        return result
    r = np.asarray(red, dtype=np.float64)
    g = np.asarray(green, dtype=np.float64)
    b = np.asarray(blue, dtype=np.float64)
    h = np.asarray(hag, dtype=np.float64)
    i = np.asarray(intensity, dtype=np.float64)

    for ch_name, ch in [("r", r), ("g", g), ("b", b)]:
        corr_h = float(np.corrcoef(ch, h)[0, 1]) if np.std(ch) > 0 and np.std(h) > 0 else float("nan")
        corr_i = float(np.corrcoef(ch, i)[0, 1]) if np.std(ch) > 0 and np.std(i) > 0 else float("nan")
        result[f"corr_hag_{ch_name}"] = corr_h
        result[f"corr_intensity_{ch_name}"] = corr_i
    return result


def compute_crown_base(
    classification: np.ndarray,
    hag: np.ndarray,
) -> dict[str, float]:
    if len(classification) == 0:
        return {"crown_base_height": float("nan"), "ground_fraction_under_crown": float("nan")}
    cls = np.asarray(classification, dtype=np.uint8)
    h = np.asarray(hag, dtype=np.float64)
    veg_mask = cls != 2
    ground_mask = cls == 2
    ground_fraction = float(np.sum(ground_mask) / len(cls))
    veg_hag = h[veg_mask]
    crown_base = float(np.min(veg_hag)) if len(veg_hag) > 0 else float("nan")
    return {"crown_base_height": crown_base, "ground_fraction_under_crown": ground_fraction}


def compute_scan_features(
    scan_angle: np.ndarray,
    intensity: np.ndarray,
) -> dict[str, float]:
    if len(scan_angle) == 0:
        return {"intensity_corrected_mean": float("nan")}
    sa = np.asarray(scan_angle, dtype=np.float64)
    i = np.asarray(intensity, dtype=np.float64)
    max_angle = float(np.max(np.abs(sa))) if len(sa) > 0 and np.max(np.abs(sa)) > 0 else 1.0
    corr_factor = 1.0 / np.cos(np.deg2rad(np.abs(sa)) + 1e-12)
    corrected = i * corr_factor / np.mean(corr_factor)
    return {"intensity_corrected_mean": float(np.mean(corrected))}


def _fill_rgb_nan(result: dict[str, float], percentiles: list[float]) -> None:
    for ch in ("r", "g", "b"):
        result[f"mean_{ch}"] = float("nan")
        result[f"std_{ch}"] = float("nan")
        result[f"median_{ch}"] = float("nan")
        for p in percentiles:
            result[f"p{p}_{ch}"] = float("nan")
    for ratio in ("ratio_rg", "ratio_rb", "ratio_gb"):
        result[ratio] = float("nan")
