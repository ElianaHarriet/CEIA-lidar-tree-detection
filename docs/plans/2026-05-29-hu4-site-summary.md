# HU4: Site Summary Table Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.
> **MANDATORY:** Use test-driven-development-tdd skill for ALL code changes. NO EXCEPTIONS.

**Goal:** Generate site-level summary table with tree count, density, and crown coverage statistics.

**Architecture:** Extend the existing pipeline by adding a new DVC stage that reads `trees.gpkg` and `tree_outputs_report.json`, calculates site area from LAZ tiles, computes coverage metrics, and outputs CSV table + JSON report.

**Tech Stack:** Python, geopandas, laspy, pyyaml, pytest

---

## Task 1: Calculate Site Area from Tiles

**Files:**
- Create: `forest_lidar_pipeline/steps/site_area_calculator.py`
- Test: `forest_lidar_pipeline/tests/04_features/test_site_area_calculator.py`

### Step 1: Write failing test for bbox calculation

```python
# tests/04_features/test_site_area_calculator.py
import pytest
from pathlib import Path
import laspy
import numpy as np

def test_calculate_area_from_single_tile_bbox(tmp_path):
    # Create mock LAZ with known bbox: 100x100m tile
    las = laspy.create(point_format=3, file_version="1.2")
    las.x = np.array([0, 100, 100, 0])
    las.y = np.array([0, 0, 100, 100])
    las.z = np.array([10, 10, 10, 10])
    
    tile_path = tmp_path / "tile_001.laz"
    las.write(tile_path)
    
    from steps.site_area_calculator import calculate_site_area_from_tiles
    
    result = calculate_site_area_from_tiles(tmp_path)
    
    assert result["area_m2"] == pytest.approx(10000.0, rel=0.01)
    assert result["area_ha"] == pytest.approx(1.0, rel=0.01)
    assert result["method"] == "from_tiles"
    assert result["n_tiles"] == 1
```

### Step 2: Run test to verify it fails

```bash
cd forest_lidar_pipeline
uv run pytest tests/04_features/test_site_area_calculator.py::test_calculate_area_from_single_tile_bbox -v
```

**Expected:** FAIL with "ModuleNotFoundError: No module named 'steps.site_area_calculator'"

### Step 3: Write minimal implementation

```python
# steps/site_area_calculator.py
from pathlib import Path
import laspy

def calculate_site_area_from_tiles(tiles_dir: Path) -> dict:
    laz_files = list(tiles_dir.glob("*.laz"))
    
    if not laz_files:
        raise ValueError(f"No LAZ files found in {tiles_dir}")
    
    min_x, max_x = float("inf"), float("-inf")
    min_y, max_y = float("inf"), float("-inf")
    
    for laz_path in laz_files:
        las = laspy.read(laz_path)
        header = las.header
        min_x = min(min_x, header.x_min)
        max_x = max(max_x, header.x_max)
        min_y = min(min_y, header.y_min)
        max_y = max(max_y, header.y_max)
    
    width = max_x - min_x
    height = max_y - min_y
    area_m2 = width * height
    area_ha = area_m2 / 10000.0
    
    return {
        "area_m2": float(area_m2),
        "area_ha": float(area_ha),
        "method": "from_tiles",
        "n_tiles": len(laz_files)
    }
```

### Step 4: Run test to verify it passes

```bash
uv run pytest tests/04_features/test_site_area_calculator.py::test_calculate_area_from_single_tile_bbox -v
```

**Expected:** PASS

### Step 5: Commit

```bash
git add tests/04_features/test_site_area_calculator.py steps/site_area_calculator.py
git commit -m "feat(hu4): add site area calculation from tiles bbox"
```

---

## Task 2: Add Fallback to GeoPackage Bbox

**Files:**
- Modify: `forest_lidar_pipeline/steps/site_area_calculator.py`
- Modify: `forest_lidar_pipeline/tests/04_features/test_site_area_calculator.py`

### Step 1: Write failing test for gpkg fallback

```python
# Add to test_site_area_calculator.py
import geopandas as gpd
from shapely.geometry import Point

def test_calculate_area_from_gpkg_when_no_tiles(tmp_path):
    # Create mock GeoPackage with known extent
    points = [Point(0, 0), Point(100, 0), Point(100, 100), Point(0, 100)]
    gdf = gpd.GeoDataFrame(geometry=points, crs="EPSG:5346")
    
    gpkg_path = tmp_path / "trees.gpkg"
    gdf.to_file(gpkg_path, layer="apices", driver="GPKG")
    
    from steps.site_area_calculator import calculate_site_area_from_gpkg
    
    result = calculate_site_area_from_gpkg(gpkg_path)
    
    assert result["area_m2"] == pytest.approx(10000.0, rel=0.01)
    assert result["method"] == "from_gpkg_bbox"
```

### Step 2: Run test to verify it fails

```bash
uv run pytest tests/04_features/test_site_area_calculator.py::test_calculate_area_from_gpkg_when_no_tiles -v
```

**Expected:** FAIL with "AttributeError: module has no attribute 'calculate_site_area_from_gpkg'"

### Step 3: Write minimal implementation

```python
# Add to site_area_calculator.py
import geopandas as gpd

def calculate_site_area_from_gpkg(gpkg_path: Path, layer: str = "apices") -> dict:
    gdf = gpd.read_file(gpkg_path, layer=layer)
    bounds = gdf.total_bounds  # [minx, miny, maxx, maxy]
    
    width = bounds[2] - bounds[0]
    height = bounds[3] - bounds[1]
    area_m2 = width * height
    area_ha = area_m2 / 10000.0
    
    return {
        "area_m2": float(area_m2),
        "area_ha": float(area_ha),
        "method": "from_gpkg_bbox",
        "n_trees": len(gdf)
    }
```

### Step 4: Run test to verify it passes

```bash
uv run pytest tests/04_features/test_site_area_calculator.py::test_calculate_area_from_gpkg_when_no_tiles -v
```

**Expected:** PASS

### Step 5: Commit

```bash
git add tests/04_features/test_site_area_calculator.py steps/site_area_calculator.py
git commit -m "feat(hu4): add gpkg bbox fallback for site area"
```

---

## Task 3: Calculate Crown Coverage Metrics

**Files:**
- Create: `forest_lidar_pipeline/steps/crown_coverage_calculator.py`
- Test: `forest_lidar_pipeline/tests/04_features/test_crown_coverage_calculator.py`

### Step 1: Write failing test for gross coverage

```python
# tests/04_features/test_crown_coverage_calculator.py
import geopandas as gpd
from shapely.geometry import Polygon

def test_calculate_gross_coverage():
    # Create 3 trees with known areas
    crowns = [
        Polygon([(0, 0), (10, 0), (10, 10), (0, 10)]),  # 100 m2
        Polygon([(20, 0), (30, 0), (30, 10), (20, 10)]),  # 100 m2
        Polygon([(40, 0), (50, 0), (50, 10), (40, 10)])   # 100 m2
    ]
    gdf = gpd.GeoDataFrame(geometry=crowns, crs="EPSG:5346")
    
    from steps.crown_coverage_calculator import calculate_crown_coverage
    
    site_area_m2 = 10000.0  # 1 ha
    result = calculate_crown_coverage(gdf, site_area_m2)
    
    assert result["crown_area_total_m2"] == 300.0
    assert result["coverage_pct_gross"] == pytest.approx(3.0, rel=0.01)
```

### Step 2: Run test to verify it fails

```bash
uv run pytest tests/04_features/test_crown_coverage_calculator.py::test_calculate_gross_coverage -v
```

**Expected:** FAIL with "ModuleNotFoundError"

### Step 3: Write minimal implementation

```python
# steps/crown_coverage_calculator.py
import geopandas as gpd

def calculate_crown_coverage(crowns_gdf: gpd.GeoDataFrame, site_area_m2: float) -> dict:
    crown_area_total = crowns_gdf.geometry.area.sum()
    coverage_pct_gross = (crown_area_total / site_area_m2) * 100.0
    
    return {
        "crown_area_total_m2": float(crown_area_total),
        "crown_area_total_ha": float(crown_area_total / 10000.0),
        "coverage_pct_gross": float(coverage_pct_gross)
    }
```

### Step 4: Run test to verify it passes

```bash
uv run pytest tests/04_features/test_crown_coverage_calculator.py::test_calculate_gross_coverage -v
```

**Expected:** PASS

### Step 5: Commit

```bash
git add tests/04_features/test_crown_coverage_calculator.py steps/crown_coverage_calculator.py
git commit -m "feat(hu4): add gross crown coverage calculation"
```

---

## Task 4: Add Net Coverage (Union)

**Files:**
- Modify: `forest_lidar_pipeline/steps/crown_coverage_calculator.py`
- Modify: `forest_lidar_pipeline/tests/04_features/test_crown_coverage_calculator.py`

### Step 1: Write failing test for net coverage with overlapping crowns

```python
# Add to test_crown_coverage_calculator.py
def test_calculate_net_coverage_with_overlap():
    # Create 2 overlapping squares
    crowns = [
        Polygon([(0, 0), (10, 0), (10, 10), (0, 10)]),  # 100 m2
        Polygon([(5, 0), (15, 0), (15, 10), (5, 10)])   # 100 m2, overlaps 50 m2
    ]
    gdf = gpd.GeoDataFrame(geometry=crowns, crs="EPSG:5346")
    
    from steps.crown_coverage_calculator import calculate_crown_coverage
    
    site_area_m2 = 10000.0
    result = calculate_crown_coverage(gdf, site_area_m2)
    
    # Gross = 200, Net = 150 (union)
    assert result["crown_area_total_m2"] == 200.0
    assert result["crown_area_union_m2"] == pytest.approx(150.0, rel=0.01)
    assert result["coverage_pct_net"] == pytest.approx(1.5, rel=0.01)
```

### Step 2: Run test to verify it fails

```bash
uv run pytest tests/04_features/test_crown_coverage_calculator.py::test_calculate_net_coverage_with_overlap -v
```

**Expected:** FAIL with "KeyError: 'crown_area_union_m2'"

### Step 3: Write minimal implementation

```python
# Update crown_coverage_calculator.py
def calculate_crown_coverage(crowns_gdf: gpd.GeoDataFrame, site_area_m2: float) -> dict:
    crown_area_total = crowns_gdf.geometry.area.sum()
    coverage_pct_gross = (crown_area_total / site_area_m2) * 100.0
    
    # Calculate net coverage (union removes overlaps)
    crown_union = crowns_gdf.geometry.unary_union
    crown_area_union = crown_union.area
    coverage_pct_net = (crown_area_union / site_area_m2) * 100.0
    
    return {
        "crown_area_total_m2": float(crown_area_total),
        "crown_area_total_ha": float(crown_area_total / 10000.0),
        "crown_area_union_m2": float(crown_area_union),
        "crown_area_union_ha": float(crown_area_union / 10000.0),
        "coverage_pct_gross": float(coverage_pct_gross),
        "coverage_pct_net": float(coverage_pct_net)
    }
```

### Step 4: Run test to verify it passes

```bash
uv run pytest tests/04_features/test_crown_coverage_calculator.py::test_calculate_net_coverage_with_overlap -v
```

**Expected:** PASS

### Step 5: Commit

```bash
git add tests/04_features/test_crown_coverage_calculator.py steps/crown_coverage_calculator.py
git commit -m "feat(hu4): add net crown coverage with overlap removal"
```

---

## Task 5: Main Script Integration

**Files:**
- Create: `forest_lidar_pipeline/steps/generate_site_summary.py`
- Test: `forest_lidar_pipeline/tests/04_features/test_generate_site_summary.py`

### Step 1: Write failing test for main script

```python
# tests/04_features/test_generate_site_summary.py
import json
import pandas as pd
from pathlib import Path

def test_generate_site_summary_basic(tmp_path):
    # Setup mock data
    tiles_dir = tmp_path / "tiles"
    tiles_dir.mkdir()
    
    # Create mock tile
    import laspy
    import numpy as np
    las = laspy.create(point_format=3, file_version="1.2")
    las.x = np.array([0, 100])
    las.y = np.array([0, 100])
    las.z = np.array([10, 10])
    (tiles_dir / "tile.laz").write_text("")  # placeholder
    las.write(tiles_dir / "tile.laz")
    
    # Create mock trees.gpkg
    import geopandas as gpd
    from shapely.geometry import Point, Polygon
    
    apices = gpd.GeoDataFrame({
        "treeID": [1, 2],
        "height_m": [15.0, 12.0],
        "geometry": [Point(10, 10), Point(50, 50)]
    }, crs="EPSG:5346")
    
    crowns = gpd.GeoDataFrame({
        "treeID": [1, 2],
        "area_m2": [100.0, 150.0],
        "geometry": [
            Polygon([(5, 5), (15, 5), (15, 15), (5, 15)]),
            Polygon([(45, 45), (55, 45), (55, 55), (45, 55)])
        ]
    }, crs="EPSG:5346")
    
    gpkg_path = tmp_path / "trees.gpkg"
    apices.to_file(gpkg_path, layer="apices", driver="GPKG")
    crowns.to_file(gpkg_path, layer="crowns", driver="GPKG", mode="a")
    
    # Create mock tree_outputs_report
    report = {"n_trees": 2, "height_stats": {"mean": 13.5}}
    report_path = tmp_path / "tree_outputs_report.json"
    report_path.write_text(json.dumps(report))
    
    # Output paths
    csv_out = tmp_path / "site_summary.csv"
    json_out = tmp_path / "site_summary_report.json"
    
    from steps.generate_site_summary import main
    
    main(
        tiles_dir=tiles_dir,
        gpkg_path=gpkg_path,
        tree_outputs_report_path=report_path,
        output_csv=csv_out,
        output_json=json_out,
        site_name="test_site"
    )
    
    # Verify CSV
    assert csv_out.exists()
    df = pd.read_csv(csv_out)
    assert df["n_individuos"].iloc[0] == 2
    
    # Verify JSON
    assert json_out.exists()
    with open(json_out) as f:
        result = json.load(f)
    assert result["trees"]["n_individuos"] == 2
```

### Step 2: Run test to verify it fails

```bash
uv run pytest tests/04_features/test_generate_site_summary.py::test_generate_site_summary_basic -v
```

**Expected:** FAIL with "ModuleNotFoundError"

### Step 3: Write minimal implementation

```python
# steps/generate_site_summary.py
from pathlib import Path
import json
import pandas as pd
import geopandas as gpd
import logging

from steps.site_area_calculator import calculate_site_area_from_tiles
from steps.crown_coverage_calculator import calculate_crown_coverage

logger = logging.getLogger(__name__)

def main(
    tiles_dir: Path,
    gpkg_path: Path,
    tree_outputs_report_path: Path,
    output_csv: Path,
    output_json: Path,
    site_name: str
):
    # Calculate site area
    site_area = calculate_site_area_from_tiles(tiles_dir)
    
    # Load trees
    apices_gdf = gpd.read_file(gpkg_path, layer="apices")
    crowns_gdf = gpd.read_file(gpkg_path, layer="crowns")
    
    n_individuos = len(apices_gdf)
    densidad_ind_ha = n_individuos / site_area["area_ha"]
    
    # Calculate coverage
    coverage = calculate_crown_coverage(crowns_gdf, site_area["area_m2"])
    
    # Build CSV
    csv_data = {
        "site": [site_name],
        "area_ha": [site_area["area_ha"]],
        "n_individuos": [n_individuos],
        "densidad_ind_ha": [round(densidad_ind_ha, 2)],
        "crown_area_gross_ha": [coverage["crown_area_total_ha"]],
        "crown_area_net_ha": [coverage["crown_area_union_ha"]],
        "coverage_pct_net": [round(coverage["coverage_pct_net"], 1)]
    }
    df = pd.DataFrame(csv_data)
    df.to_csv(output_csv, index=False)
    
    # Build JSON report
    report = {
        "status": "OK",
        "site": {
            "name": site_name,
            "area_ha": site_area["area_ha"],
            "calculation_method": site_area["method"]
        },
        "trees": {
            "n_individuos": n_individuos,
            "densidad_ind_ha": round(densidad_ind_ha, 2)
        },
        "coverage": coverage
    }
    
    with open(output_json, "w") as f:
        json.dump(report, f, indent=2)
    
    logger.info(f"Generated site summary: {n_individuos} trees, {densidad_ind_ha:.1f} ind/ha")
```

### Step 4: Run test to verify it passes

```bash
uv run pytest tests/04_features/test_generate_site_summary.py::test_generate_site_summary_basic -v
```

**Expected:** PASS

### Step 5: Commit

```bash
git add tests/04_features/test_generate_site_summary.py steps/generate_site_summary.py
git commit -m "feat(hu4): integrate site summary generation"
```

---

## Task 6: Add Consistency Checks

**Files:**
- Modify: `forest_lidar_pipeline/steps/generate_site_summary.py`
- Modify: `forest_lidar_pipeline/tests/04_features/test_generate_site_summary.py`

### Step 1: Write failing test for consistency validation

```python
# Add to test_generate_site_summary.py
def test_consistency_check_detects_mismatch(tmp_path):
    # Create scenario where tree_outputs_report has different count
    # ... setup similar to test_generate_site_summary_basic ...
    
    # Report says 3 trees, but gpkg has 2
    report = {"n_trees": 3}
    report_path = tmp_path / "tree_outputs_report.json"
    report_path.write_text(json.dumps(report))
    
    # ... rest of setup ...
    
    from steps.generate_site_summary import main
    
    main(...)  # same as before
    
    with open(json_out) as f:
        result = json.load(f)
    
    assert result["status"] == "WARNING"
    assert result["quality_checks"]["consistency_hu3_vs_hu4"]["match"] is False
    assert result["quality_checks"]["consistency_hu3_vs_hu4"]["diff_pct"] > 0
```

### Step 2: Run test to verify it fails

```bash
uv run pytest tests/04_features/test_generate_site_summary.py::test_consistency_check_detects_mismatch -v
```

**Expected:** FAIL with "KeyError: 'quality_checks'"

### Step 3: Write implementation

```python
# Update generate_site_summary.py
def main(...):
    # ... existing code ...
    
    # Load tree_outputs_report for consistency check
    with open(tree_outputs_report_path) as f:
        tree_outputs_report = json.load(f)
    
    n_trees_report = tree_outputs_report.get("n_trees", 0)
    match = n_trees_report == n_individuos
    diff_pct = abs(n_trees_report - n_individuos) / n_trees_report * 100 if n_trees_report > 0 else 0
    
    status = "OK" if match else "WARNING"
    
    # Build JSON report with quality checks
    report = {
        "status": status,
        "site": {...},
        "trees": {...},
        "coverage": coverage,
        "quality_checks": {
            "consistency_hu3_vs_hu4": {
                "n_trees_tree_outputs_report": n_trees_report,
                "n_trees_apices_layer": len(apices_gdf),
                "n_trees_crowns_layer": len(crowns_gdf),
                "match": match,
                "diff_pct": round(diff_pct, 2)
            }
        }
    }
    # ... rest of function ...
```

### Step 4: Run test to verify it passes

```bash
uv run pytest tests/04_features/test_generate_site_summary.py::test_consistency_check_detects_mismatch -v
```

**Expected:** PASS

### Step 5: Commit

```bash
git add tests/04_features/test_generate_site_summary.py steps/generate_site_summary.py
git commit -m "feat(hu4): add consistency checks for tree counts"
```

---

## Task 7: Add DVC Stage

**Files:**
- Modify: `forest_lidar_pipeline/dvc.yaml`
- Modify: `forest_lidar_pipeline/params.yaml`

### Step 1: Add params to params.yaml

```yaml
# Add to params.yaml
site_summary:
  site_name: "IA_LIDAR_Data_001"
  expected_min_density_ind_ha: 20.0
  expected_min_coverage_pct: 70.0
```

### Step 2: Add stage to dvc.yaml

```yaml
# Add after clean_border_tiles stage in dvc.yaml
  generate_site_summary:
    desc: "Step 16 (HU4): Generate site-level summary table (count, density, coverage)"
    cmd: uv run python steps/generate_site_summary.py
    deps:
      - data/06_reporting/tree_outputs_report.json
      - data/06_reporting/trees.gpkg
      - data/04_features/segmented_tiles/
      - steps/generate_site_summary.py
      - steps/site_area_calculator.py
      - steps/crown_coverage_calculator.py
    params:
      - ingest.crs_target
      - site_summary
    outs:
      - data/06_reporting/site_summary_table.csv
      - data/06_reporting/site_summary_report.json:
          cache: false
```

### Step 3: Update main() to read from params.yaml

```python
# Update generate_site_summary.py
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
PARAMS_FILE = REPO_ROOT / "params.yaml"

def _load_params():
    with open(PARAMS_FILE) as f:
        return yaml.safe_load(f)

def main(...):
    params = _load_params()
    site_name = params.get("site_summary", {}).get("site_name", "unknown_site")
    # ... rest of function using site_name ...
```

### Step 4: Test DVC stage runs

```bash
cd forest_lidar_pipeline
uv run dvc repro generate_site_summary
```

**Expected:** Stage runs successfully, outputs created

### Step 5: Commit

```bash
git add dvc.yaml params.yaml steps/generate_site_summary.py
git commit -m "feat(hu4): integrate site summary into DVC pipeline"
```

---

## Task 8: Update Documentation

**Files:**
- Modify: `forest_lidar_pipeline/README.md`
- Create: `forest_lidar_pipeline/docs/04_features/site_summary.md`

### Step 1: Add to README.md pipeline overview

```markdown
# Add to README.md after Step 15
|| 16 | Generate Site Summary | Tabla de conteo/densidad por sitio | OK |
```

### Step 2: Create methodology doc

Create `docs/04_features/site_summary.md` documenting:
- How site area is calculated (from tiles bbox)
- Difference between gross and net coverage
- Consistency checks performed
- Example output

### Step 3: Commit

```bash
git add README.md docs/04_features/site_summary.md
git commit -m "docs(hu4): document site summary generation"
```

---

## Final Verification Checklist

- [ ] All tests pass: `uv run pytest tests/04_features/ -v`
- [ ] DVC stage runs: `uv run dvc repro generate_site_summary`
- [ ] CSV output exists: `data/06_reporting/site_summary_table.csv`
- [ ] JSON report exists: `data/06_reporting/site_summary_report.json`
- [ ] Consistency checks validate tree counts (± 1%)
- [ ] Coverage metrics include both gross and net
- [ ] Documentation updated
- [ ] All commits follow conventional format

---

## Notes

- Area calculation prioritizes tiles bbox over gpkg bbox for accuracy
- Net coverage accounts for crown overlap using unary_union
- Consistency checks flag mismatches > 1% as WARNING
- Script is idempotent and reproducible via DVC
