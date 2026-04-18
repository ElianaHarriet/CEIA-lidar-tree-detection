# DSM (Digital Surface Model) Generation — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Generate per-tile DSM rasters (max-Z binning + TIN gap-fill) to complement the existing DTM, enabling CHM (Canopy Height Model) computation downstream.

**Architecture:** DSM uses all points (not just ground) and takes the maximum Z per grid cell at the same 2.0m resolution as DTM. Empty cells are filled via TIN interpolation on cell centroids that did have data. Output is per-tile GeoTIFF in the same CRS/format as DTM. Follows the identical module pattern of `generate_dtm.py` for consistency.

**Tech Stack:** laspy, numpy, rasterio, scipy (LinearNDInterpolator for gap-fill), yaml, pytest

**Key design decision — Max-Z binning vs TIN on all points:**
- DTM usa TIN sobre puntos de suelo → superficie suave del terreno
- DSM usa max-Z por celda → captura la envolvente superior real (copas, estructuras)
- Los gaps (celdas sin puntos) se rellenan con TIN sobre las celdas que sí tienen datos
- Este enfoque es estándar en forestería para obtener CHM = DSM − DTM

---

## Task 1: Extend `params.yaml` with DSM config

**Files:**
- Modify: `forest_lidar_pipeline/params.yaml`

**Step 1: Add DSM parameters to rasterization section**

Agregar después de `min_coverage_warning_pct`:

```yaml
# Node 04: Rasterization (DTM + DSM)
rasterization:
  resolution_m: 2.0
  interpolation_method: "tin"
  crs: "EPSG:5346"
  nodata_value: -9999.0
  min_ground_points_per_tile: 10
  min_coverage_warning_pct: 50.0
  dsm_gap_fill: true              # Fill empty DSM cells via TIN on neighboring valid cells
  dsm_min_points_per_tile: 10     # Warn if tile has fewer total points for DSM
```

**Step 2: Commit**

```bash
git add params.yaml
git commit -m "config: add DSM parameters to rasterization section"
```

---

## Task 2: Write failing tests for DSM generation

**Files:**
- Create: `forest_lidar_pipeline/tests/test_rasterization/test_generate_dsm.py`

**Step 1: Write the failing test file**

```python
"""Tests for generate_dsm.py stage."""

import importlib
import json
import sys
from pathlib import Path

import laspy
import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

_mod = importlib.import_module("steps.04_rasterization.generate_dsm")
load_params = _mod.load_params
generate_dsm_tile = _mod.generate_dsm_tile
build_report = _mod.build_report
main = _mod.main
STATUS_OK = _mod.STATUS_OK
STATUS_WARNING = _mod.STATUS_WARNING
STATUS_ERROR = _mod.STATUS_ERROR

_DEFAULT_PARAMS = {
    "resolution_m": 2.0,
    "crs": "EPSG:5346",
    "nodata_value": -9999.0,
    "dsm_gap_fill": True,
    "dsm_min_points_per_tile": 10,
    "min_coverage_warning_pct": 50.0,
}


def _write_laz(path: Path, n: int, z_values: list[float] | None = None):
    """Write a small LAZ file with N points and optional Z values."""
    header = laspy.LasHeader(point_format=6, version="1.4")
    header.scales = [0.01, 0.01, 0.01]
    header.offsets = [500000, 4500000, 0]

    rec = laspy.ScaleAwarePointRecord.zeros(n, header=header)
    if n > 0:
        rng = np.random.default_rng(42)
        rec.x = rng.uniform(500000, 500040, n)
        rec.y = rng.uniform(4500000, 4500040, n)
        rec.z = (
            np.array(z_values, dtype=np.float64)
            if z_values is not None
            else rng.uniform(0, 25, n)
        )
        rec.classification = np.zeros(n, dtype=np.uint8)

    path.parent.mkdir(parents=True, exist_ok=True)
    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(rec)


class TestLoadParams:
    def test_defaults_when_no_file(self, tmp_path):
        params = load_params(tmp_path / "missing.yaml")
        assert params["resolution_m"] == 2.0
        assert params["dsm_gap_fill"] is True
        assert params["dsm_min_points_per_tile"] == 10

    def test_reads_rasterization_section(self, tmp_path):
        cfg = {
            "rasterization": {
                "resolution_m": 5.0,
                "dsm_gap_fill": False,
                "dsm_min_points_per_tile": 20,
                "min_coverage_warning_pct": 30.0,
            },
        }
        params_file = tmp_path / "params.yaml"
        params_file.write_text(yaml.dump(cfg), encoding="utf-8")

        params = load_params(params_file)

        assert params["resolution_m"] == 5.0
        assert params["dsm_gap_fill"] is False
        assert params["dsm_min_points_per_tile"] == 20


class TestGenerateDsmTile:
    def test_empty_tile_returns_error(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dsm.tif"
        _write_laz(input_path, 0)

        result = generate_dsm_tile(input_path, output_path, _DEFAULT_PARAMS)

        assert result["status"] == STATUS_ERROR
        assert "empty_tile" in result["flags"]
        assert not output_path.exists()

    def test_sparse_tile_returns_warning(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dsm.tif"
        _write_laz(input_path, 3, z_values=[1.0, 2.0, 3.0])

        params = dict(_DEFAULT_PARAMS)
        params["dsm_min_points_per_tile"] = 10

        result = generate_dsm_tile(input_path, output_path, params)

        assert result["status"] == STATUS_WARNING
        assert "sparse_points" in result["flags"]

    def test_valid_tile_writes_dsm(self, tmp_path):
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dsm.tif"
        _write_laz(input_path, 200)

        params = dict(_DEFAULT_PARAMS)
        params["dsm_min_points_per_tile"] = 3
        params["min_coverage_warning_pct"] = 0.0

        result = generate_dsm_tile(input_path, output_path, params)

        assert result["status"] == STATUS_OK
        assert output_path.exists()
        assert result["dsm_min"] is not None
        assert result["dsm_max"] is not None
        assert result["dsm_max"] >= result["dsm_min"]

    def test_dsm_max_captures_highest_point(self, tmp_path):
        """DSM should capture max Z, not interpolate like DTM."""
        input_path = tmp_path / "in" / "tile.laz"
        output_path = tmp_path / "out" / "tile_dsm.tif"
        z_vals = [5.0] * 50 + [25.0] * 10 + [10.0] * 40
        _write_laz(input_path, 100, z_values=z_vals)

        params = dict(_DEFAULT_PARAMS)
        params["dsm_min_points_per_tile"] = 3
        params["min_coverage_warning_pct"] = 0.0

        result = generate_dsm_tile(input_path, output_path, params)

        assert result["dsm_max"] >= 24.0  # Should capture the 25m canopy points


class TestBuildReport:
    def test_error_in_any_tile_elevates_overall(self):
        tile_results = [
            {"file": "a.laz", "status": STATUS_OK, "flags": [], "n_points": 100,
             "dsm_min": 1.0, "dsm_max": 25.0, "coverage_pct": 100.0},
            {"file": "b.laz", "status": STATUS_ERROR, "flags": ["empty_tile"], "n_points": 0,
             "dsm_min": None, "dsm_max": None, "coverage_pct": 0.0},
        ]

        report = build_report(tile_results, _DEFAULT_PARAMS)
        assert report["status"]["overall"] == STATUS_ERROR
        assert report["status"]["tiles"]["error"] == 1


class TestMain:
    def test_main_exits_non_zero_on_error(self, tmp_path, monkeypatch):
        input_dir = tmp_path / "classified_tiles"
        output_dir = tmp_path / "dsm"
        report_path = tmp_path / "dsm_report.json"
        input_dir.mkdir(parents=True)

        _write_laz(input_dir / "tile_001.laz", 0)

        monkeypatch.setattr(_mod, "INPUT_DIR", input_dir)
        monkeypatch.setattr(_mod, "OUTPUT_DIR", output_dir)
        monkeypatch.setattr(_mod, "OUTPUT_REPORT", report_path)
        monkeypatch.setattr(_mod, "load_params", lambda *_: dict(_DEFAULT_PARAMS))

        with pytest.raises(SystemExit) as excinfo:
            main()

        assert excinfo.value.code == 1
        assert report_path.exists()
```

**Step 2: Run tests to verify they fail**

```bash
cd forest_lidar_pipeline
uv run pytest tests/test_rasterization/test_generate_dsm.py -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'steps.04_rasterization.generate_dsm'`

**Step 3: Commit failing tests**

```bash
git add tests/test_rasterization/test_generate_dsm.py
git commit -m "test(red): add failing tests for DSM generation"
```

---

## Task 3: Implement `generate_dsm.py`

**Files:**
- Create: `forest_lidar_pipeline/steps/04_rasterization/generate_dsm.py`

**Step 1: Implement the DSM module**

```python
"""Generate DSM rasters from classified LiDAR tiles using max-Z binning + TIN gap-fill."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import laspy
import numpy as np
import rasterio
import yaml
from rasterio.transform import from_origin
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import QhullError

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

INPUT_DIR = Path("data/04_features/classified_tiles")
OUTPUT_DIR = Path("data/04_features/dsm")
PARAMS_PATH = Path("params.yaml")
OUTPUT_REPORT = Path("data/06_reporting/dsm_report.json")

STATUS_OK = "OK"
STATUS_WARNING = "WARNING"
STATUS_ERROR = "ERROR"

_DEFAULTS = {
    "resolution_m": 2.0,
    "crs": "EPSG:5346",
    "nodata_value": -9999.0,
    "dsm_gap_fill": True,
    "dsm_min_points_per_tile": 10,
    "min_coverage_warning_pct": 50.0,
}


def load_params(params_path: Path = PARAMS_PATH) -> dict:
    if not params_path.exists():
        return dict(_DEFAULTS)

    with params_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    rast = raw.get("rasterization", {})

    return {
        "resolution_m": float(rast.get("resolution_m", _DEFAULTS["resolution_m"])),
        "crs": str(rast.get("crs", _DEFAULTS["crs"])),
        "nodata_value": float(rast.get("nodata_value", _DEFAULTS["nodata_value"])),
        "dsm_gap_fill": bool(rast.get("dsm_gap_fill", _DEFAULTS["dsm_gap_fill"])),
        "dsm_min_points_per_tile": int(
            rast.get("dsm_min_points_per_tile", _DEFAULTS["dsm_min_points_per_tile"])
        ),
        "min_coverage_warning_pct": float(
            rast.get("min_coverage_warning_pct", _DEFAULTS["min_coverage_warning_pct"])
        ),
    }


def _build_grid(x: np.ndarray, y: np.ndarray, resolution: float):
    """Build a regular grid from point extent. Returns (minx, maxy, width, height, transform)."""
    minx, maxx = float(np.min(x)), float(np.max(x))
    miny, maxy = float(np.min(y)), float(np.max(y))

    if np.isclose(maxx, minx):
        maxx = minx + resolution
    if np.isclose(maxy, miny):
        maxy = miny + resolution

    width = max(1, int(np.ceil((maxx - minx) / resolution)))
    height = max(1, int(np.ceil((maxy - miny) / resolution)))
    transform = from_origin(minx, maxy, resolution, resolution)

    return minx, maxy, width, height, transform


def _max_z_binning(
    x: np.ndarray, y: np.ndarray, z: np.ndarray,
    minx: float, maxy: float, width: int, height: int, resolution: float,
) -> np.ndarray:
    """Assign each point to a grid cell and keep the maximum Z per cell."""
    col = np.clip(((x - minx) / resolution).astype(int), 0, width - 1)
    row = np.clip(((maxy - y) / resolution).astype(int), 0, height - 1)

    grid = np.full((height, width), np.nan, dtype=np.float64)

    # np.maximum.at for unbuffered in-place max
    flat_idx = row * width + col
    grid_flat = grid.ravel()

    # Initialize cells that receive at least one point
    for i in range(len(z)):
        idx = flat_idx[i]
        if np.isnan(grid_flat[idx]) or z[i] > grid_flat[idx]:
            grid_flat[idx] = z[i]

    return grid


def _gap_fill_tin(grid: np.ndarray, minx: float, maxy: float, resolution: float) -> np.ndarray:
    """Fill NaN cells using TIN interpolation on valid cell centroids."""
    valid = np.isfinite(grid)
    if valid.all() or not np.any(valid):
        return grid

    rows_v, cols_v = np.where(valid)
    x_v = minx + (cols_v + 0.5) * resolution
    y_v = maxy - (rows_v + 0.5) * resolution
    z_v = grid[valid]

    rows_nan, cols_nan = np.where(~valid)
    if len(rows_nan) == 0:
        return grid

    x_nan = minx + (cols_nan + 0.5) * resolution
    y_nan = maxy - (rows_nan + 0.5) * resolution

    try:
        interp = LinearNDInterpolator(np.column_stack([x_v, y_v]), z_v, fill_value=np.nan)
        filled = interp(x_nan, y_nan)
        result = grid.copy()
        result[~valid] = filled
        return result
    except QhullError:
        return grid


def _write_geotiff(path: Path, grid: np.ndarray, transform, crs: str, nodata_value: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path, "w", driver="GTiff",
        height=grid.shape[0], width=grid.shape[1], count=1,
        dtype="float32", crs=crs, transform=transform,
        nodata=float(nodata_value), compress="deflate",
    ) as dst:
        dst.write(grid.astype(np.float32), 1)


def generate_dsm_tile(input_path: Path, output_path: Path, params: dict) -> dict:
    tile_result = {
        "file": input_path.name,
        "status": STATUS_OK,
        "flags": [],
        "n_points": 0,
        "dsm_min": None,
        "dsm_max": None,
        "coverage_pct": 0.0,
    }

    with laspy.open(input_path) as f:
        las = f.read()

    n_points = len(las.points)
    tile_result["n_points"] = int(n_points)

    if n_points == 0:
        tile_result["status"] = STATUS_ERROR
        tile_result["flags"].append("empty_tile")
        if output_path.exists():
            output_path.unlink()
        return tile_result

    if n_points < int(params["dsm_min_points_per_tile"]):
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("sparse_points")

    x = np.asarray(las.x, dtype=np.float64)
    y = np.asarray(las.y, dtype=np.float64)
    z = np.asarray(las.z, dtype=np.float64)

    # Need >= 2 unique X and Y for a grid
    if np.unique(x).size < 2 or np.unique(y).size < 2:
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("insufficient_geometry")
        if output_path.exists():
            output_path.unlink()
        return tile_result

    resolution = float(params["resolution_m"])
    minx, maxy, width, height, transform = _build_grid(x, y, resolution)

    grid = _max_z_binning(x, y, z, minx, maxy, width, height, resolution)

    if params.get("dsm_gap_fill", True):
        grid = _gap_fill_tin(grid, minx, maxy, resolution)

    valid_mask = np.isfinite(grid)
    if np.any(valid_mask):
        tile_result["dsm_min"] = float(np.nanmin(grid))
        tile_result["dsm_max"] = float(np.nanmax(grid))

    coverage_pct = float(np.sum(valid_mask) / valid_mask.size * 100.0)
    tile_result["coverage_pct"] = coverage_pct

    if tile_result["dsm_min"] is None:
        tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("no_valid_dsm_cells")
        if output_path.exists():
            output_path.unlink()
        return tile_result

    if coverage_pct < float(params["min_coverage_warning_pct"]):
        if tile_result["status"] == STATUS_OK:
            tile_result["status"] = STATUS_WARNING
        tile_result["flags"].append("low_raster_coverage")

    nodata_value = float(params["nodata_value"])
    out_grid = np.where(valid_mask, grid, nodata_value)

    try:
        _write_geotiff(output_path, out_grid, transform, str(params["crs"]), nodata_value)
    except Exception as exc:
        tile_result["status"] = STATUS_ERROR
        tile_result["flags"].append("write_failed")
        tile_result["flags"].append(str(exc))
        if output_path.exists():
            output_path.unlink()

    return tile_result


def build_report(tile_results: list[dict], params: dict) -> dict:
    n_ok = sum(1 for r in tile_results if r["status"] == STATUS_OK)
    n_warning = sum(1 for r in tile_results if r["status"] == STATUS_WARNING)
    n_error = sum(1 for r in tile_results if r["status"] == STATUS_ERROR)

    if n_error > 0:
        overall = STATUS_ERROR
    elif n_warning > 0:
        overall = STATUS_WARNING
    else:
        overall = STATUS_OK

    return {
        "status": {
            "overall": overall,
            "tiles": {
                "total": len(tile_results),
                "ok": n_ok,
                "warning": n_warning,
                "error": n_error,
            },
        },
        "summary": {
            "total_points": int(sum(r.get("n_points", 0) for r in tile_results)),
            "tiles_with_dsm": sum(1 for r in tile_results if r.get("dsm_min") is not None),
            "tiles_empty": sum(1 for r in tile_results if "empty_tile" in r.get("flags", [])),
            "tiles_sparse": sum(1 for r in tile_results if "sparse_points" in r.get("flags", [])),
            "resolution_m": float(params["resolution_m"]),
            "gap_fill": bool(params.get("dsm_gap_fill", True)),
            "min_coverage_warning_pct": float(params["min_coverage_warning_pct"]),
        },
        "per_tile": tile_results,
    }


def main() -> None:
    params = load_params()
    tile_paths = sorted(INPUT_DIR.glob("*.laz"))

    if not tile_paths:
        raise SystemExit("No input tiles found in data/04_features/classified_tiles/")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)

    results = []
    for input_path in tile_paths:
        output_name = f"{input_path.stem}_dsm.tif"
        output_path = OUTPUT_DIR / output_name
        results.append(generate_dsm_tile(input_path, output_path, params))

    report = build_report(results, params)

    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    logger.info("DSM generation finished. Overall=%s", report["status"]["overall"])
    if report["status"]["overall"] == STATUS_ERROR:
        sys.exit(1)


if __name__ == "__main__":
    main()
```

**Step 2: Run tests to verify they pass**

```bash
cd forest_lidar_pipeline
uv run pytest tests/test_rasterization/test_generate_dsm.py -v
```

Expected: ALL PASS (7 tests)

**Step 3: Run full suite to check no regressions**

```bash
uv run pytest -v
```

Expected: 146/146 PASS (139 existing + 7 new)

**Step 4: Commit**

```bash
git add steps/04_rasterization/generate_dsm.py tests/test_rasterization/test_generate_dsm.py
git commit -m "feat(hu2): add DSM generation with max-Z binning + TIN gap-fill"
```

---

## Task 4: Register DSM stage in DVC pipeline

**Files:**
- Modify: `forest_lidar_pipeline/dvc.yaml`

**Step 1: Add `generate_dsm` stage after `generate_dtm`**

```yaml
  generate_dsm:
    desc: "Step 9 (HU4): Generate per-tile DSM rasters from all points (max-Z binning)"
    cmd: uv run python steps/04_rasterization/generate_dsm.py
    deps:
      - data/04_features/classified_tiles/
      - steps/04_rasterization/generate_dsm.py
    params:
      - rasterization
    outs:
      - data/04_features/dsm/
      - data/06_reporting/dsm_report.json
```

**Step 2: Commit**

```bash
git add dvc.yaml params.yaml
git commit -m "config: register generate_dsm stage in DVC pipeline"
```

---

## Task 5: Run end-to-end validation

**Step 1: Run the new DSM stage only**

```bash
cd forest_lidar_pipeline
uv run dvc repro generate_dsm
```

Expected: Stage runs, produces `data/04_features/dsm/*.tif` and `data/06_reporting/dsm_report.json`

**Step 2: Verify DVC status**

```bash
uv run dvc status
```

Expected: "Data and pipelines are up to date"

**Step 3: Inspect DSM report**

```bash
python -c "
import json
r = json.load(open('data/06_reporting/dsm_report.json'))
print('Overall:', r['status']['overall'])
print('Tiles:', r['status']['tiles'])
print('Tiles with DSM:', r['summary']['tiles_with_dsm'])
"
```

Expected: All/most tiles OK, DSM values should span full Z range (0–25m approx)

**Step 4: Quick sanity check — DSM max should be >= DTM max for same tile**

```bash
python -c "
import json
dtm = json.load(open('data/06_reporting/dtm_report.json'))
dsm = json.load(open('data/06_reporting/dsm_report.json'))
for dt, ds in zip(dtm['per_tile'], dsm['per_tile']):
    if dt['dtm_max'] is not None and ds['dsm_max'] is not None:
        assert ds['dsm_max'] >= dt['dtm_max'], f'{dt[\"file\"]}: DSM max {ds[\"dsm_max\"]} < DTM max {dt[\"dtm_max\"]}'
print('✓ DSM >= DTM check passed for all tiles')
"
```

**Step 5: Run full test suite one last time**

```bash
uv run pytest -v
```

Expected: All 146 tests PASS

**Step 6: Commit DVC lock**

```bash
git add dvc.lock
git commit -m "chore: update dvc.lock after DSM stage execution"
```

---

## Task 6: Final commit + push

**Step 1: Review changes**

```bash
git log --oneline -5
git diff --stat origin/feat/hu3-height-normalization
```

**Step 2: Push**

```bash
git push origin feat/hu3-height-normalization
```

**Step 3: Update ClickUp ticket**

Post comment on `86adb56xv` with DSM implementation summary:
- Método: Max-Z binning + TIN gap-fill
- Resolución: 2.0m (misma que DTM)
- Resultados: tiles OK/WARNING/ERROR
- Commit hash

---

## Diferencias clave DTM vs DSM

| Aspecto | DTM (`generate_dtm.py`) | DSM (`generate_dsm.py`) |
|---|---|---|
| Puntos usados | Solo ground (clase 2) | Todos los puntos |
| Método raster | TIN interpolation | Max-Z binning + gap-fill |
| Representa | Superficie del terreno | Envolvente superior (copas + terreno) |
| Uso downstream | Base para normalización HAG | CHM = DSM − DTM |
