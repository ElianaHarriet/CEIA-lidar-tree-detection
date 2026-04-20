# HU3 Auto-Deteccion De Baseline De Normalizacion Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implementar deteccion automatica de nubes ya normalizadas para evitar re-normalizar tiles cuando la altura ya esta en baseline local.

**Architecture:** Se extiende `normalize_heights.py` con una heuristica explicita y auditable para decidir si un tile parece ya normalizado. La decision se aplica por tile antes de ejecutar PDAL `filters.hag_nn`, con flags y metricas en reporte para trazabilidad. La implementacion se cubre con TDD en `tests/test_normalization/test_normalize_heights.py` y parametros nuevos en `params.yaml`.

**Tech Stack:** Python 3.11+, laspy, numpy, pyyaml, pytest, DVC stage `normalize_heights`.

---

### Task 1: Definir contrato de configuracion para autodeteccion

**Files:**
- Modify: `forest_lidar_pipeline/steps/03_normalization/normalize_heights.py`
- Modify: `forest_lidar_pipeline/params.yaml`
- Test: `forest_lidar_pipeline/tests/test_normalization/test_normalize_heights.py`

**Step 1: Write the failing test**

```python
def test_load_params_reads_autodetect_fields(tmp_path):
    cfg = {
        "preprocess": {
            "auto_detect_normalized_baseline": True,
            "autodetect_abs_hag_p95_max": 1.5,
            "autodetect_z_std_max": 2.0,
        },
        "classification": {"ground_class": 2},
    }
    params_file = tmp_path / "params.yaml"
    params_file.write_text(yaml.dump(cfg))

    params = load_params(params_file)

    assert params["auto_detect_normalized_baseline"] is True
    assert params["autodetect_abs_hag_p95_max"] == 1.5
    assert params["autodetect_z_std_max"] == 2.0
```

**Step 2: Run test to verify it fails**

Run: `cd forest_lidar_pipeline && uv run pytest tests/test_normalization/test_normalize_heights.py::test_load_params_reads_autodetect_fields -v`
Expected: FAIL por claves inexistentes en `load_params`.

**Step 3: Write minimal implementation**

```python
_DEFAULTS.update({
    "auto_detect_normalized_baseline": True,
    "autodetect_abs_hag_p95_max": 1.5,
    "autodetect_z_std_max": 2.0,
})

# in load_params return dict
"auto_detect_normalized_baseline": bool(
    preprocess.get("auto_detect_normalized_baseline", _DEFAULTS["auto_detect_normalized_baseline"])
),
"autodetect_abs_hag_p95_max": float(
    preprocess.get("autodetect_abs_hag_p95_max", _DEFAULTS["autodetect_abs_hag_p95_max"])
),
"autodetect_z_std_max": float(
    preprocess.get("autodetect_z_std_max", _DEFAULTS["autodetect_z_std_max"])
),
```

Agregar en `params.yaml`:

```yaml
preprocess:
  auto_detect_normalized_baseline: true
  autodetect_abs_hag_p95_max: 1.5
  autodetect_z_std_max: 2.0
```

**Step 4: Run test to verify it passes**

Run: `cd forest_lidar_pipeline && uv run pytest tests/test_normalization/test_normalize_heights.py::test_load_params_reads_autodetect_fields -v`
Expected: PASS.

**Step 5: Commit**

`git add forest_lidar_pipeline/tests/test_normalization/test_normalize_heights.py forest_lidar_pipeline/steps/03_normalization/normalize_heights.py forest_lidar_pipeline/params.yaml`
`git commit -m "feat(hu3): add autodetect baseline params contract"`

---

### Task 2: Implementar heuristica auditable de deteccion de baseline

**Files:**
- Modify: `forest_lidar_pipeline/steps/03_normalization/normalize_heights.py`
- Test: `forest_lidar_pipeline/tests/test_normalization/test_normalize_heights.py`

**Step 1: Write the failing test**

```python
def test_detects_tile_as_already_normalized():
    z = np.array([-0.2, 0.1, 0.4, 1.1, 1.4, 0.0], dtype=np.float64)
    params = {
        "autodetect_abs_hag_p95_max": 1.5,
        "autodetect_z_std_max": 2.0,
    }
    detected, metrics = _detect_already_normalized(z, params)

    assert detected is True
    assert metrics["abs_p95"] <= 1.5
```

```python
def test_detects_tile_as_not_normalized_when_dispersion_is_high():
    z = np.array([0.0, 2.0, 7.0, 14.0, 20.0], dtype=np.float64)
    params = {
        "autodetect_abs_hag_p95_max": 1.5,
        "autodetect_z_std_max": 2.0,
    }
    detected, metrics = _detect_already_normalized(z, params)

    assert detected is False
    assert metrics["z_std"] > 2.0
```

**Step 2: Run test to verify it fails**

Run: `cd forest_lidar_pipeline && uv run pytest tests/test_normalization/test_normalize_heights.py -k "detects_tile_as" -v`
Expected: FAIL porque `_detect_already_normalized` no existe.

**Step 3: Write minimal implementation**

```python
def _detect_already_normalized(z_values: np.ndarray, params: dict) -> tuple[bool, dict]:
    z = np.asarray(z_values, dtype=np.float64)
    if z.size == 0:
        return False, {"abs_p95": None, "z_std": None}

    abs_p95 = float(np.nanpercentile(np.abs(z), 95))
    z_std = float(np.nanstd(z))

    detected = (
        abs_p95 <= float(params["autodetect_abs_hag_p95_max"])
        and z_std <= float(params["autodetect_z_std_max"])
    )
    return detected, {"abs_p95": abs_p95, "z_std": z_std}
```

**Step 4: Run test to verify it passes**

Run: `cd forest_lidar_pipeline && uv run pytest tests/test_normalization/test_normalize_heights.py -k "detects_tile_as" -v`
Expected: PASS.

**Step 5: Commit**

`git add forest_lidar_pipeline/tests/test_normalization/test_normalize_heights.py forest_lidar_pipeline/steps/03_normalization/normalize_heights.py`
`git commit -m "feat(hu3): add baseline autodetection heuristic"`

---

### Task 3: Integrar autodeteccion en flujo por tile con flags

**Files:**
- Modify: `forest_lidar_pipeline/steps/03_normalization/normalize_heights.py`
- Test: `forest_lidar_pipeline/tests/test_normalization/test_normalize_heights.py`

**Step 1: Write the failing test**

```python
def test_normalize_tile_skips_pdal_when_autodetect_says_already_normalized(tmp_path, monkeypatch):
    input_path = tmp_path / "in" / "tile.laz"
    output_path = tmp_path / "out" / "tile.laz"
    input_path.parent.mkdir(parents=True)
    _write_laz(input_path, [2, 2, 2, 0, 0, 0], z_values=[0.0, 0.3, 0.8, 0.1, 0.6, 1.1])

    called = {"pdal": False}

    def _fake_run(*args, **kwargs):
        called["pdal"] = True

    monkeypatch.setattr(_mod, "_run_pdal_hag", _fake_run)

    params = dict(_DEFAULT_PARAMS)
    params.update({
        "auto_detect_normalized_baseline": True,
        "autodetect_abs_hag_p95_max": 1.5,
        "autodetect_z_std_max": 2.0,
    })

    result = normalize_tile(input_path, output_path, params)

    assert result["status"] == STATUS_OK
    assert "already_normalized_autodetected" in result["flags"]
    assert called["pdal"] is False
    assert output_path.exists()
```

**Step 2: Run test to verify it fails**

Run: `cd forest_lidar_pipeline && uv run pytest tests/test_normalization/test_normalize_heights.py::test_normalize_tile_skips_pdal_when_autodetect_says_already_normalized -v`
Expected: FAIL por flag ausente o PDAL ejecutado.

**Step 3: Write minimal implementation**

En `normalize_tile`:

```python
if bool(params.get("auto_detect_normalized_baseline", False)):
    detected, metrics = _detect_already_normalized(np.asarray(las.z, dtype=np.float64), params)
    tile_result["autodetect_abs_p95"] = metrics["abs_p95"]
    tile_result["autodetect_z_std"] = metrics["z_std"]
    if detected:
        tile_result["flags"].append("already_normalized_autodetected")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(input_path, output_path)
        return tile_result
```

**Step 4: Run test to verify it passes**

Run: `cd forest_lidar_pipeline && uv run pytest tests/test_normalization/test_normalize_heights.py::test_normalize_tile_skips_pdal_when_autodetect_says_already_normalized -v`
Expected: PASS.

**Step 5: Commit**

`git add forest_lidar_pipeline/tests/test_normalization/test_normalize_heights.py forest_lidar_pipeline/steps/03_normalization/normalize_heights.py`
`git commit -m "feat(hu3): skip HAG when tile appears already normalized"`

---

### Task 4: Reflejar decision en reporte y cobertura de regresion

**Files:**
- Modify: `forest_lidar_pipeline/steps/03_normalization/normalize_heights.py`
- Test: `forest_lidar_pipeline/tests/test_normalization/test_normalize_heights.py`

**Step 1: Write the failing test**

```python
def test_build_report_counts_autodetected_tiles():
    tile_results = [
        {
            "file": "tile_a.laz",
            "status": STATUS_OK,
            "flags": ["already_normalized_autodetected"],
            "n_points": 42,
            "hag_min": None,
            "hag_max": None,
        }
    ]
    report = build_report(tile_results, _DEFAULT_PARAMS)

    assert report["summary"]["tiles_autodetected_normalized"] == 1
```

**Step 2: Run test to verify it fails**

Run: `cd forest_lidar_pipeline && uv run pytest tests/test_normalization/test_normalize_heights.py::test_build_report_counts_autodetected_tiles -v`
Expected: FAIL por key faltante en summary.

**Step 3: Write minimal implementation**

```python
"tiles_autodetected_normalized": sum(
    1 for r in tile_results if "already_normalized_autodetected" in r.get("flags", [])
),
```

Agregar test de no regresion:

```python
def test_hag_outlier_warning_only_applies_when_hag_exists():
    tile_results = [{
        "file": "tile_auto.laz",
        "status": STATUS_OK,
        "flags": ["already_normalized_autodetected"],
        "n_points": 10,
        "hag_min": None,
        "hag_max": None,
    }]
    report = build_report(tile_results, _DEFAULT_PARAMS)
    assert report["status"]["overall"] == STATUS_OK
```

**Step 4: Run test to verify it passes**

Run: `cd forest_lidar_pipeline && uv run pytest tests/test_normalization/test_normalize_heights.py -k "autodetected or hag_outlier_warning_only" -v`
Expected: PASS.

**Step 5: Commit**

`git add forest_lidar_pipeline/tests/test_normalization/test_normalize_heights.py forest_lidar_pipeline/steps/03_normalization/normalize_heights.py`
`git commit -m "test(hu3): report autodetected-normalized coverage"`

---

### Task 5: Validacion end-to-end del stage y documentacion de parametros

**Files:**
- Modify: `docs/03_preprocessing/metodologia.md`
- Modify: `docs/README.md` (solo si cambia descripcion HU3)
- Modify: `forest_lidar_pipeline/README.md` (si existe seccion de params HU3)

**Step 1: Write the failing test/check**

Definir verificacion manual reproducible (golden check) sobre JSON de salida:

```bash
cd forest_lidar_pipeline
uv run dvc repro normalize_heights
python - <<'PY'
import json
r=json.load(open('data/06_reporting/normalization_report.json'))
assert 'tiles_autodetected_normalized' in r['summary']
print('OK')
PY
```

**Step 2: Run check to verify it fails (before docs update)**

Run el bloque anterior tras integrar codigo y antes de actualizar metodologia.
Expected: `OK` en reporte y docs aun sin nueva seccion (gap de documentacion).

**Step 3: Write minimal implementation (docs)**

Actualizar metodologia con:
- Objetivo de autodeteccion
- Parametros nuevos (`auto_detect_normalized_baseline`, umbrales)
- Flags de auditoria (`already_normalized_autodetected`)

**Step 4: Run full validation**

Run:
- `cd forest_lidar_pipeline && uv run pytest tests/test_normalization/test_normalize_heights.py -q`
- `cd forest_lidar_pipeline && uv run dvc repro normalize_heights`
- `cd forest_lidar_pipeline && uv run dvc status`

Expected:
- tests PASS
- stage ejecuta sin ERROR
- `Data and pipelines are up to date` tras repro

**Step 5: Commit**

`git add docs/03_preprocessing/metodologia.md docs/README.md forest_lidar_pipeline/README.md`
`git commit -m "docs(hu3): document baseline autodetection and audit flags"`

---

## Definition Of Done

- `normalize_heights` detecta por tile cuando la nube ya esta en baseline local y evita re-normalizacion.
- La decision queda trazada por flags por tile y agregado en `summary`.
- Parametros nuevos documentados en `params.yaml` y metodologia.
- Tests unitarios de HU3 en verde y stage DVC reproducible.

## Riesgos y guardrails

- Falso positivo de autodeteccion en tiles con topografia realmente plana.
Mitigacion: umbrales configurables + flag auditable por tile.

- Ambiguedad entre Z absoluto y HAG real en datasets mixtos.
Mitigacion: permitir desactivar `auto_detect_normalized_baseline`.

- Regresion en comportamiento actual cuando autodeteccion esta apagada.
Mitigacion: tests explicitos de compatibilidad backward.

## Referencias

- Ticket: https://app.clickup.com/t/86agz5a9x
- Stage DVC: `forest_lidar_pipeline/dvc.yaml` -> `normalize_heights`
- Modulo principal: `forest_lidar_pipeline/steps/03_normalization/normalize_heights.py`
- Suite de tests: `forest_lidar_pipeline/tests/test_normalization/test_normalize_heights.py`
