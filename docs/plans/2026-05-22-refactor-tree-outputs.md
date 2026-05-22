# Refactor Tree Outputs & Inspect Tree Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix the duplicate function bug, split oversized files under 250 lines, extract constants, and unify params loading.

**Architecture:** Extract `generate_tree_outputs.py` (455 lines) into 3 focused modules: data collection, border deduplication, and report utilities. Split `inspect_tree.py` (778 lines) by extracting the segmented-tree mode into its own script. Unify params loading into a single read.

**Tech Stack:** Python 3.11+, laspy, geopandas, scipy, numpy, shapely, pytest

---

## Task 1: Remove duplicate function definition (BUG)

**Files:**
- Modify: `forest_lidar_pipeline/steps/05_segmentation/generate_tree_outputs.py:62-70`

**Step 1: Run existing tests to confirm green baseline**

```bash
cd forest_lidar_pipeline
uv run pytest tests/test_segmentation/test_generate_tree_outputs.py -v
```

Expected: All tests PASS.

**Step 2: Delete the duplicate `_load_dedup_apex_dist` (lines 62-70)**

Remove the exact duplicate at lines 62-70. Keep only the first definition (lines 51-59).

**Step 3: Run tests to verify nothing broke**

```bash
uv run pytest tests/test_segmentation/test_generate_tree_outputs.py -v
```

Expected: All tests PASS.

**Step 4: Commit**

```bash
git add steps/05_segmentation/generate_tree_outputs.py
git commit -m "fix: remove duplicate _load_dedup_apex_dist definition"
```

---

## Task 2: Extract report utility functions into `report_utils.py`

**Files:**
- Create: `forest_lidar_pipeline/steps/05_segmentation/report_utils.py`
- Modify: `forest_lidar_pipeline/steps/05_segmentation/generate_tree_outputs.py`
- Modify: `forest_lidar_pipeline/tests/test_segmentation/test_generate_tree_outputs.py`

**Step 1: Write a failing test for the new module import**

In `tests/test_segmentation/test_generate_tree_outputs.py`, update the import block to also import from `report_utils`:

```python
_report_mod = importlib.import_module("steps.05_segmentation.report_utils")
_compute_stats = _report_mod._compute_stats
```

Run: `uv run pytest tests/test_segmentation/test_generate_tree_outputs.py::TestComputeStats -v`
Expected: FAIL (module not found)

**Step 2: Create `report_utils.py` with extracted functions**

Move these functions from `generate_tree_outputs.py` to the new file:
- `_compute_stats`
- `_compute_height_classes`
- `_compute_point_count_classes`
- `_relative_or_str`

The new file should import only `numpy` and `pathlib.Path`.

**Step 3: Update `generate_tree_outputs.py` to import from `report_utils`**

Replace the moved functions with:

```python
from steps.05_segmentation.report_utils import (
    _compute_stats,
    _compute_height_classes,
    _compute_point_count_classes,
    _relative_or_str,
)
```

**Step 4: Update test imports to point at new module**

In `test_generate_tree_outputs.py`:
```python
_report_mod = importlib.import_module("steps.05_segmentation.report_utils")
_compute_stats = _report_mod._compute_stats
```

**Step 5: Run all tests**

```bash
uv run pytest tests/test_segmentation/test_generate_tree_outputs.py -v
```

Expected: All PASS.

**Step 6: Commit**

```bash
git add steps/05_segmentation/report_utils.py steps/05_segmentation/generate_tree_outputs.py tests/test_segmentation/test_generate_tree_outputs.py
git commit -m "refactor: extract report utility functions into report_utils.py"
```

---

## Task 3: Extract border deduplication into `border_dedup.py`

**Files:**
- Create: `forest_lidar_pipeline/steps/05_segmentation/border_dedup.py`
- Modify: `forest_lidar_pipeline/steps/05_segmentation/generate_tree_outputs.py`
- Modify: `forest_lidar_pipeline/tests/test_segmentation/test_generate_tree_outputs.py`

**Step 1: Create `border_dedup.py` with extracted functions**

Move from `generate_tree_outputs.py`:
- `_load_tile_bounds`
- `_deduplicate_border_crowns`

Dependencies: `laspy`, `numpy`, `geopandas`, `scipy.spatial.cKDTree`, `pathlib.Path`.

**Step 2: Update `generate_tree_outputs.py` to import from `border_dedup`**

```python
from steps.05_segmentation.border_dedup import (
    _load_tile_bounds,
    _deduplicate_border_crowns,
)
```

**Step 3: Update test imports**

```python
_dedup_mod = importlib.import_module("steps.05_segmentation.border_dedup")
_load_tile_bounds = _dedup_mod._load_tile_bounds
_deduplicate_border_crowns = _dedup_mod._deduplicate_border_crowns
```

**Step 4: Run all tests**

```bash
uv run pytest tests/test_segmentation/test_generate_tree_outputs.py -v
uv run pytest tests/test_segmentation/test_clean_border_tiles.py -v
```

Expected: All PASS.

**Step 5: Commit**

```bash
git add steps/05_segmentation/border_dedup.py steps/05_segmentation/generate_tree_outputs.py tests/test_segmentation/test_generate_tree_outputs.py
git commit -m "refactor: extract border deduplication into border_dedup.py"
```

---

## Task 4: Unify params loading (single YAML read)

**Files:**
- Modify: `forest_lidar_pipeline/steps/05_segmentation/generate_tree_outputs.py`

**Step 1: Replace `_load_crs` + `_load_dedup_apex_dist` with a single `_load_params`**

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class TreeOutputParams:
    crs: str
    dedup_apex_dist_m: float

def _load_params(params_file: Path = PARAMS_FILE) -> TreeOutputParams:
    if not params_file.exists():
        return TreeOutputParams(crs=DEFAULT_CRS, dedup_apex_dist_m=10.0)
    with params_file.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return TreeOutputParams(
        crs=data.get("ingest", {}).get("crs_target", DEFAULT_CRS),
        dedup_apex_dist_m=float(data.get("segmentation", {}).get("dedup_apex_dist_m", 10.0)),
    )
```

**Step 2: Update `main()` to use the new function**

```python
params = _load_params()
final_crs = crs or params.crs
apex_dist_m = params.dedup_apex_dist_m
```

**Step 3: Run tests**

```bash
uv run pytest tests/test_segmentation/test_generate_tree_outputs.py -v
```

Expected: All PASS.

**Step 4: Commit**

```bash
git add steps/05_segmentation/generate_tree_outputs.py
git commit -m "refactor: unify params loading into single _load_params with dataclass"
```

---

## Task 5: Extract chunk-size constant

**Files:**
- Modify: `forest_lidar_pipeline/steps/05_segmentation/generate_tree_outputs.py`

**Step 1: Add constant at module level**

```python
LAZ_CHUNK_SIZE = 100_000
```

Replace the literal `100_000` in `_collect_tree_data` with `LAZ_CHUNK_SIZE`.

**Step 2: Run tests**

```bash
uv run pytest tests/test_segmentation/test_generate_tree_outputs.py -v
```

Expected: All PASS.

**Step 3: Commit**

```bash
git add steps/05_segmentation/generate_tree_outputs.py
git commit -m "refactor: extract LAZ_CHUNK_SIZE constant"
```

---

## Task 6: Optimize `_clean_tile` — pre-convert dropped_ids to array

**Files:**
- Modify: `forest_lidar_pipeline/steps/05_segmentation/clean_border_tiles.py`

**Step 1: Change `_clean_tile` signature to accept a numpy array**

```python
def _clean_tile(src: Path, dst: Path, dropped_ids_array: np.ndarray) -> int:
    ...
    mask = np.isin(tree_ids, dropped_ids_array)
    ...
```

**Step 2: In `main()`, convert once before the loop**

```python
dropped_ids_array = np.array(sorted(dropped_ids), dtype=np.int64)
...
n = _clean_tile(tile, dst, dropped_ids_array)
```

**Step 3: Update tests to pass array instead of set to `_clean_tile`**

In `test_clean_border_tiles.py`, change calls like:
```python
_clean_tile(src, dst, {2})
```
to:
```python
_clean_tile(src, dst, np.array([2], dtype=np.int64))
```

**Step 4: Run tests**

```bash
uv run pytest tests/test_segmentation/test_clean_border_tiles.py -v
```

Expected: All PASS.

**Step 5: Commit**

```bash
git add steps/05_segmentation/clean_border_tiles.py tests/test_segmentation/test_clean_border_tiles.py
git commit -m "perf: pre-convert dropped_ids to numpy array before tile loop"
```

---

## Task 7: Split `inspect_tree.py` — extract segmented-tree mode

**Files:**
- Create: `forest_lidar_pipeline/scripts/python/inspect_segmented_tree.py`
- Modify: `forest_lidar_pipeline/scripts/python/inspect_tree.py`
- Modify: `forest_lidar_pipeline/scripts/python/batch_inspect_trees.py`

**Step 1: Create `inspect_segmented_tree.py`**

Move from `inspect_tree.py` (lines 474-706):
- `_load_segmented_tree_attrs`
- `_load_segmented_tree_points`
- `_export_segmented_tree_figure`
- `inspect_segmented_tree`

Also move related constants:
- `SEGMENTED_TILES_DIR`
- `TREES_GPKG`
- `SEG_FIGURES_DIR`

Add a `LAZ_CHUNK_SIZE = 100_000` constant to replace the literal.

Add a standalone CLI at the bottom:
```python
if __name__ == "__main__":
    # argparse for --tree-id, --no-fig, --figure-path
```

**Step 2: Update `inspect_tree.py`**

Remove the segmented-tree functions (lines 470-706). In `main()`, replace the `--tree-id` branch with:

```python
from scripts.python.inspect_segmented_tree import inspect_segmented_tree
```

This brings `inspect_tree.py` down to ~320 lines (the reference-tree mode + CLI). Still over 250 but much closer — the remaining reference-tree logic is cohesive and further splitting would hurt readability.

**Step 3: Update `batch_inspect_trees.py` import**

```python
from scripts.python.inspect_segmented_tree import inspect_segmented_tree
```

**Step 4: Run batch script with --help to verify import works**

```bash
uv run python scripts/python/batch_inspect_trees.py --help
uv run python scripts/python/inspect_tree.py --help
uv run python scripts/python/inspect_segmented_tree.py --help
```

Expected: All print help without errors.

**Step 5: Commit**

```bash
git add scripts/python/inspect_segmented_tree.py scripts/python/inspect_tree.py scripts/python/batch_inspect_trees.py
git commit -m "refactor: extract segmented-tree inspection into dedicated module"
```

---

## Task 8: Verify final line counts and run full test suite

**Step 1: Count lines in all modified files**

```bash
wc -l steps/05_segmentation/generate_tree_outputs.py
wc -l steps/05_segmentation/border_dedup.py
wc -l steps/05_segmentation/report_utils.py
wc -l steps/05_segmentation/clean_border_tiles.py
wc -l scripts/python/inspect_tree.py
wc -l scripts/python/inspect_segmented_tree.py
```

Expected targets:
- `generate_tree_outputs.py`: ~200 lines (was 455)
- `border_dedup.py`: ~85 lines
- `report_utils.py`: ~80 lines
- `clean_border_tiles.py`: ~107 lines (minor change)
- `inspect_tree.py`: ~320 lines (reference mode only)
- `inspect_segmented_tree.py`: ~250 lines

**Step 2: Run full segmentation test suite**

```bash
uv run pytest tests/test_segmentation/ -v
```

Expected: All PASS.

**Step 3: Run DVC repro dry-run to verify pipeline definitions still valid**

```bash
uv run dvc repro --dry generate_tree_outputs
uv run dvc repro --dry clean_border_tiles
```

Expected: Both show the correct commands without errors.

---

## Summary of expected outcomes

| Issue | Fix | Task |
|-------|-----|------|
| Duplicate function (BUG) | Delete duplicate | Task 1 |
| `generate_tree_outputs.py` > 250 lines | Split into 3 modules | Tasks 2-5 |
| Params read twice | Unified `_load_params` with dataclass | Task 4 |
| Magic number `100_000` | `LAZ_CHUNK_SIZE` constant | Task 5 |
| `list(dropped_ids)` in loop | Pre-convert to numpy array | Task 6 |
| `inspect_tree.py` > 250 lines | Extract segmented mode | Task 7 |
