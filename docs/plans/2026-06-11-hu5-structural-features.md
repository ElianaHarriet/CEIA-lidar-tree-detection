# HU5 Structural Features per Tree Implementation Plan

> **Documento archivado - plan de trabajo de junio de 2026. Conservado por historial.**
>
> Plan histórico de extracción de variables estructurales por árbol (HU5). No forma parte de la entrega; se conserva por trazabilidad.

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Extract structural features per tree (height, crown area/volume, point density, geometric descriptors) from segmented LAZ tiles and export as CSV/Parquet with variable dictionary and quality controls.

**Architecture:** Extend the existing tree data collection pipeline to compute 3D structural features during LAZ iteration, add a feature schema for validation, create a new DVC stage after border deduplication that exports per-tree features to CSV with quality report. All new code follows existing patterns in `steps/05_segmentation/`.

**Tech Stack:** Python 3.11+, laspy, numpy, scipy.spatial (ConvexHull), shapely, geopandas, pandas, pyyaml, pytest

---

### Task 1: Create Feature Schema Module

**Files:**
- Create: `steps/05_segmentation/feature_schema.py`
- Test: `tests/test_segmentation/test_feature_schema.py`

**Step 1: Write the failing test**

```python
# tests/test_segmentation/test_feature_schema.py
"""Tests for steps/05_segmentation/feature_schema.py"""

from __future__ import annotations
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
_mod = importlib.import_module("steps.05_segmentation.feature_schema")
FEATURE_SCHEMA = _mod.FEATURE_SCHEMA
FeatureSpec = _mod.FeatureSpec
validate_feature_completeness = _mod.validate_feature_completeness


class TestFeatureSchema:
    def test_schema_is_dict(self):
        assert isinstance(FEATURE_SCHEMA, dict)
        assert len(FEATURE_SCHEMA) > 0

    def test_required_features_present(self):
        required = [
            "treeID", "height_m", "crown_area_m2", "crown_volume_m3",
            "point_density_2d_pts_per_m2", "point_density_3d_pts_per_m3",
            "crown_diameter_major_m", "crown_diameter_minor_m",
            "circularity", "elongation_ratio", "fractal_dimension",
            "crown_base_height_m", "crown_depth_m"
        ]
        for feat in required:
            assert feat in FEATURE_SCHEMA, f"Missing required feature: {feat}"

    def test_each_feature_has_spec(self):
        for name, spec in FEATURE_SCHEMA.items():
            assert isinstance(spec, FeatureSpec)
            assert spec.unit
            assert spec.description
            assert spec.expected_min is not None
            assert spec.expected_max is not None

    def test_validate_feature_completeness_pass(self):
        complete_data = {name: 1.0 for name in FEATURE_SCHEMA}
        result = validate_feature_completeness(complete_data, threshold=0.02)
        assert result["passed"] is True
        assert result["missing_count"] == 0
        assert result["missing_pct"] == 0.0

    def test_validate_feature_completeness_fail(self):
        incomplete_data = {"treeID": 1, "height_m": 10.0}
        result = validate_feature_completeness(incomplete_data, threshold=0.02)
        assert result["passed"] is False
        assert result["missing_count"] > 0
        assert result["missing_pct"] > 0.02
```

**Step 2: Run test to verify it fails**

Run: `pytest tests/test_segmentation/test_feature_schema.py -v`
Expected: FAIL with "No module named 'steps.05_segmentation.feature_schema'"

**Step 3: Write minimal implementation**

```python
# steps/05_segmentation/feature_schema.py
"""Feature schema definitions for HU5 structural features per tree."""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any


@dataclass(frozen=True)
class FeatureSpec:
    """Specification for a single structural feature."""
    name: str
    unit: str
    description: str
    expected_min: float
    expected_max: float
    required: bool = True


FEATURE_SCHEMA: Dict[str, FeatureSpec] = {
    "treeID": FeatureSpec(
        name="treeID",
        unit="integer",
        description="Unique global tree identifier",
        expected_min=1,
        expected_max=999999,
    ),
    "height_m": FeatureSpec(
        name="height_m",
        unit="meters",
        description="Tree height (max HeightAboveGround)",
        expected_min=0.5,
        expected_max=60.0,
    ),
    "crown_area_m2": FeatureSpec(
        name="crown_area_m2",
        unit="square_meters",
        description="Crown projected area (2D convex hull)",
        expected_min=0.0,
        expected_max=500.0,
    ),
    "crown_volume_m3": FeatureSpec(
        name="crown_volume_m3",
        unit="cubic_meters",
        description="Crown 3D volume (3D convex hull of all points)",
        expected_min=0.0,
        expected_max=5000.0,
    ),
    "point_density_2d_pts_per_m2": FeatureSpec(
        name="point_density_2d_pts_per_m2",
        unit="points_per_square_meter",
        description="Point density in 2D (n_points / crown_area_m2)",
        expected_min=0.0,
        expected_max=5000.0,
    ),
    "point_density_3d_pts_per_m3": FeatureSpec(
        name="point_density_3d_pts_per_m3",
        unit="points_per_cubic_meter",
        description="Point density in 3D (n_points / crown_volume_m3)",
        expected_min=0.0,
        expected_max=500.0,
    ),
    "crown_diameter_major_m": FeatureSpec(
        name="crown_diameter_major_m",
        unit="meters",
        description="Major axis diameter of crown (max distance between hull points)",
        expected_min=0.0,
        expected_max=30.0,
    ),
    "crown_diameter_minor_m": FeatureSpec(
        name="crown_diameter_minor_m",
        unit="meters",
        description="Minor axis diameter of crown (min width orthogonal to major axis)",
        expected_min=0.0,
        expected_max=30.0,
    ),
    "circularity": FeatureSpec(
        name="circularity",
        unit="ratio",
        description="Crown circularity (4π*area/perimeter²), 1=perfect circle",
        expected_min=0.0,
        expected_max=1.0,
    ),
    "elongation_ratio": FeatureSpec(
        name="elongation_ratio",
        unit="ratio",
        description="Crown elongation (major_diameter / minor_diameter)",
        expected_min=1.0,
        expected_max=10.0,
    ),
    "fractal_dimension": FeatureSpec(
        name="fractal_dimension",
        unit="dimensionless",
        description="Crown boundary fractal dimension (box-counting)",
        expected_min=1.0,
        expected_max=2.0,
    ),
    "crown_base_height_m": FeatureSpec(
        name="crown_base_height_m",
        unit="meters",
        description="Height of crown base (min HeightAboveGround of crown points)",
        expected_min=0.0,
        expected_max=50.0,
    ),
    "crown_depth_m": FeatureSpec(
        name="crown_depth_m",
        unit="meters",
        description="Crown vertical depth (height_m - crown_base_height_m)",
        expected_min=0.0,
        expected_max=50.0,
    ),
    "n_points": FeatureSpec(
        name="n_points",
        unit="count",
        description="Number of points assigned to this tree",
        expected_min=1,
        expected_max=100000,
    ),
}


def validate_feature_completeness(
    features: Dict[str, Any],
    threshold: float = 0.02
) -> Dict[str, Any]:
    """Validate that feature completeness meets threshold.
    
    Args:
        features: Dict of feature_name -> value for a single tree
        threshold: Maximum allowed missing rate (default 2%)
    
    Returns:
        Dict with passed (bool), missing_count, missing_pct, missing_features
    """
    required_features = [name for name, spec in FEATURE_SCHEMA.items() if spec.required]
    missing = [name for name in required_features if name not in features or features[name] is None]
    missing_count = len(missing)
    missing_pct = missing_count / len(required_features) if required_features else 0.0
    
    return {
        "passed": missing_pct <= threshold,
        "missing_count": missing_count,
        "missing_pct": round(missing_pct, 4),
        "missing_features": missing,
        "threshold": threshold,
    }
```

**Step 4: Run test to verify it passes**

Run: `pytest tests/test_segmentation/test_feature_schema.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add steps/05_segmentation/feature_schema.py tests/test_segmentation/test_feature_schema.py
git commit -m "feat(hu5): add feature schema with 14 structural features and validation"
```