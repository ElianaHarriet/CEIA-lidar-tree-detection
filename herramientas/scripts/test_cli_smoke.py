#!/usr/bin/env python3
"""Smoke tests de los 5 CLI (uv run --with pandas --with geopandas --with pytest pytest herramientas/scripts/test_cli_smoke.py -q).

Los tests funcionales se omiten si faltan los datos del pipeline.
"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "herramientas" / "scripts"
DATA = ROOT / "forest_lidar_pipeline" / "data" / "06_reporting"

CLI = ["inspect_tree.py", "filter_trees.py", "site_summary.py", "compare_models.py", "export_subset.py", "render_productos.py"]
needs_data = pytest.mark.skipif(
    not (DATA / "species_predictions.gpkg").exists(),
    reason="sin datos del pipeline (correr dvc repro primero)",
)


@pytest.mark.parametrize("script", CLI)
def test_help_ok(script):
    r = subprocess.run([sys.executable, str(SCRIPTS / script), "--help"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "usage:" in r.stdout.lower()


@needs_data
def test_inspect_tree_grupo():
    r = subprocess.run([sys.executable, str(SCRIPTS / "inspect_tree.py"),
                        "--tree-id", "3", "--format", "json"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    assert '"treeID": 3' in r.stdout


@needs_data
def test_compare_models_grupo():
    r = subprocess.run([sys.executable, str(SCRIPTS / "compare_models.py"),
                        "--level", "grupo", "--metric", "macro_f1"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    assert "baseline_rf" in r.stdout and "mejor:" in r.stdout


@needs_data
def test_filter_trees_table(tmp_path):
    out = tmp_path / "marca.csv"
    r = subprocess.run([sys.executable, str(SCRIPTS / "filter_trees.py"),
                        "--grupo", "Dominante", "--min-prob", "0.7",
                        "--output", str(out)],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    assert out.exists() and out.stat().st_size > 0


@needs_data
def test_site_summary_csv(tmp_path):
    out = tmp_path / "resumen.csv"
    r = subprocess.run([sys.executable, str(SCRIPTS / "site_summary.py"),
                        "--output", str(out)],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stderr
    assert out.exists() and out.stat().st_size > 0
