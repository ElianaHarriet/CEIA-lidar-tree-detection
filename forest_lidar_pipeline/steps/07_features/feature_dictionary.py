from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


FEATURE_DEFINITIONS: dict[str, dict[str, Any]] = {
    "treeID": {
        "description": "Unique tree identifier from segmentation",
        "unit": "integer",
        "range": [1, None],
        "source": "segmentation",
    },
    "height_m": {
        "description": "Maximum height above ground (apex)",
        "unit": "meters",
        "range": [0.0, 60.0],
        "source": "segmentation",
    },
    "crown_area_m2": {
        "description": "2D convex hull area of crown projection",
        "unit": "m²",
        "range": [1.0, 1000.0],
        "source": "segmentation",
    },
    "n_points": {
        "description": "Total number of LiDAR points assigned to this tree",
        "unit": "integer",
        "range": [1, None],
        "source": "segmentation",
    },
    "crown_volume_m3": {
        "description": "3D crown volume via voxelization of occupied space",
        "unit": "m³",
        "range": [0.0, 10000.0],
        "params": {"voxel_size_m": 0.5},
        "source": "feature_extraction",
    },
    "point_density_2d": {
        "description": "Number of LiDAR points per square meter of crown area",
        "unit": "pts/m²",
        "range": [0.0, 1000.0],
        "formula": "n_points / crown_area_m2",
        "source": "feature_extraction",
    },
    "point_density_3d": {
        "description": "Number of LiDAR points per cubic meter of crown volume",
        "unit": "pts/m³",
        "range": [0.0, 100.0],
        "formula": "n_points / crown_volume_m3",
        "source": "feature_extraction",
    },
    "h_p10": {
        "description": "10th percentile of HeightAboveGround distribution",
        "unit": "meters",
        "range": [0.0, 60.0],
        "source": "feature_extraction",
    },
    "h_p25": {
        "description": "25th percentile of HeightAboveGround distribution",
        "unit": "meters",
        "range": [0.0, 60.0],
        "source": "feature_extraction",
    },
    "h_p50": {
        "description": "50th percentile (median) of HeightAboveGround distribution",
        "unit": "meters",
        "range": [0.0, 60.0],
        "source": "feature_extraction",
    },
    "h_p75": {
        "description": "75th percentile of HeightAboveGround distribution",
        "unit": "meters",
        "range": [0.0, 60.0],
        "source": "feature_extraction",
    },
    "h_p90": {
        "description": "90th percentile of HeightAboveGround distribution",
        "unit": "meters",
        "range": [0.0, 60.0],
        "source": "feature_extraction",
    },
    "h_p95": {
        "description": "95th percentile of HeightAboveGround distribution",
        "unit": "meters",
        "range": [0.0, 60.0],
        "source": "feature_extraction",
    },
    "h_mean": {
        "description": "Mean height above ground",
        "unit": "meters",
        "range": [0.0, 60.0],
        "source": "feature_extraction",
    },
    "h_std": {
        "description": "Standard deviation of height above ground",
        "unit": "meters",
        "range": [0.0, 30.0],
        "source": "feature_extraction",
    },
    "h_skew": {
        "description": "Skewness of height above ground distribution",
        "unit": "dimensionless",
        "range": [-5.0, 5.0],
        "source": "feature_extraction",
    },
    "h_kurt": {
        "description": "Kurtosis of height above ground distribution",
        "unit": "dimensionless",
        "range": [-5.0, 20.0],
        "source": "feature_extraction",
    },
    "h_cv": {
        "description": "Coefficient of variation of height above ground",
        "unit": "dimensionless",
        "range": [0.0, 5.0],
        "source": "feature_extraction",
    },
    "hw_ratio": {
        "description": "Height-to-width ratio (height / sqrt(crown_area)) — slenderness",
        "unit": "dimensionless",
        "range": [0.0, 15.0],
        "source": "feature_extraction",
    },
    "crown_elongation": {
        "description": "PCA major-to-minor axis ratio of crown XY projection",
        "unit": "dimensionless",
        "range": [1.0, 10.0],
        "source": "feature_extraction",
    },
    "crown_solidity": {
        "description": "Crown area divided by convex hull area — compactness measure",
        "unit": "dimensionless",
        "range": [0.1, 1.0],
        "source": "feature_extraction",
    },
    "crown_asymmetry": {
        "description": "Magnitude of 3rd standardized moment (skew) in XY plane — horizontal asymmetry proxy for competition and lateral light",
        "unit": "dimensionless",
        "range": [0.0, 5.0],
        "source": "feature_extraction",
    },
    "crown_eccentricity": {
        "description": "Normalized distance from centroid to apex divided by equivalent radius — apex offset / leaning proxy",
        "unit": "dimensionless",
        "range": [0.0, 3.0],
        "source": "feature_extraction",
    },
    "intensity_mean": {
        "description": "Mean LiDAR return intensity within crown",
        "unit": "DN",
        "range": [0.0, 65535.0],
        "source": "feature_extraction",
    },
    "intensity_std": {
        "description": "Standard deviation of LiDAR return intensity",
        "unit": "DN",
        "range": [0.0, 32000.0],
        "source": "feature_extraction",
    },
    "intensity_cv": {
        "description": "Coefficient of variation of LiDAR return intensity",
        "unit": "dimensionless",
        "range": [0.0, 5.0],
        "source": "feature_extraction",
    },
    "return_penetration_ratio": {
        "description": "Mean return_number / number_of_returns — canopy penetration proxy",
        "unit": "dimensionless",
        "range": [0.0, 1.0],
        "source": "feature_extraction",
    },
    "mean_return_number": {
        "description": "Mean return number across all points in crown",
        "unit": "dimensionless",
        "range": [1.0, 10.0],
        "source": "feature_extraction",
    },
    "qc_flag": {
        "description": "Quality control flag: empty string if OK, else reason code",
        "unit": "string",
        "range": None,
        "source": "feature_extraction",
    },
}


def write_dictionary(output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "project": "forest-lidar-classification",
        "stage": "HU5 — Feature extraction",
        "description": "Structural features per tree extracted from segmented LiDAR point clouds",
        "parameters": {
            "voxel_size_m": 0.5,
            "height_percentiles": [10, 25, 50, 75, 90, 95],
            "min_points_per_tree": 20,
        },
        "features": FEATURE_DEFINITIONS,
    }
    with output_path.open("w", encoding="utf-8") as f:
        yaml.dump(doc, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
