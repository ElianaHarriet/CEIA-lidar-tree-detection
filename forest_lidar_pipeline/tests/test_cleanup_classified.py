"""
Tests for cleanup_classified.py — deletes classified LAZ tiles after downstream stages.
"""

import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))
from steps.cleanup_classified import load_cleanup_param, main


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def params_enabled(tmp_path) -> Path:
    """params.yaml with cleanup_intermediate = true."""
    p = tmp_path / "params.yaml"
    p.write_text(yaml.dump({"pipeline": {"cleanup_intermediate": True}}))
    return p


@pytest.fixture
def params_disabled(tmp_path) -> Path:
    """params.yaml with cleanup_intermediate = false."""
    p = tmp_path / "params.yaml"
    p.write_text(yaml.dump({"pipeline": {"cleanup_intermediate": False}}))
    return p


@pytest.fixture
def classified_dir_with_tiles(tmp_path) -> Path:
    """data/04_features/classified_tiles/ con 3 archivos .laz falsos."""
    d = tmp_path / "data" / "04_features" / "classified_tiles"
    d.mkdir(parents=True)
    for i in range(3):
        (d / f"tile_{i:03d}.laz").write_bytes(b"fake_laz_content")
    return d


# ---------------------------------------------------------------------------
# Tests: load_cleanup_param
# ---------------------------------------------------------------------------

class TestLoadCleanupParam:
    def test_returns_true_when_enabled(self, params_enabled):
        assert load_cleanup_param(params_enabled) is True

    def test_returns_false_when_disabled(self, params_disabled):
        assert load_cleanup_param(params_disabled) is False

    def test_returns_false_when_file_missing(self, tmp_path):
        assert load_cleanup_param(tmp_path / "nonexistent.yaml") is False

    def test_returns_false_when_key_absent(self, tmp_path):
        p = tmp_path / "params.yaml"
        p.write_text(yaml.dump({"other_section": {}}))
        assert load_cleanup_param(p) is False

    def test_returns_false_when_pipeline_key_absent(self, tmp_path):
        p = tmp_path / "params.yaml"
        p.write_text(yaml.dump({"pipeline": {}}))
        assert load_cleanup_param(p) is False


# ---------------------------------------------------------------------------
# Tests: main()
# ---------------------------------------------------------------------------

class TestCleanupClassifiedMain:
    def test_deletes_laz_tiles_when_enabled(
        self, classified_dir_with_tiles, params_enabled, tmp_path, monkeypatch
    ):
        monkeypatch.chdir(tmp_path)
        # params.yaml already at tmp_path/params.yaml via fixture
        main()

        remaining = list(classified_dir_with_tiles.glob("*.laz"))
        assert remaining == []

    def test_skips_deletion_when_disabled(
        self, classified_dir_with_tiles, params_disabled, tmp_path, monkeypatch
    ):
        monkeypatch.chdir(tmp_path)
        main()

        remaining = list(classified_dir_with_tiles.glob("*.laz"))
        assert len(remaining) == 3

    def test_report_written_when_enabled(
        self, classified_dir_with_tiles, params_enabled, tmp_path, monkeypatch
    ):
        monkeypatch.chdir(tmp_path)
        main()

        report_path = tmp_path / "data" / "06_reporting" / "cleanup_classified_report.json"
        assert report_path.exists()
        report = json.loads(report_path.read_text())
        assert report["cleanup_intermediate"] is True
        assert report["deleted_tiles"] == 3

    def test_report_written_when_disabled(
        self, classified_dir_with_tiles, params_disabled, tmp_path, monkeypatch
    ):
        monkeypatch.chdir(tmp_path)
        main()

        report_path = tmp_path / "data" / "06_reporting" / "cleanup_classified_report.json"
        assert report_path.exists()
        report = json.loads(report_path.read_text())
        assert report["cleanup_intermediate"] is False
        assert report["deleted_tiles"] == 0

    def test_report_written_even_when_no_classified_dir(
        self, params_enabled, tmp_path, monkeypatch
    ):
        """Cuando classified_tiles/ no existe, no falla y el report indica 0 borrados."""
        monkeypatch.chdir(tmp_path)
        main()

        report_path = tmp_path / "data" / "06_reporting" / "cleanup_classified_report.json"
        assert report_path.exists()
        report = json.loads(report_path.read_text())
        assert report["deleted_tiles"] == 0

    def test_non_laz_files_not_deleted(
        self, classified_dir_with_tiles, params_enabled, tmp_path, monkeypatch
    ):
        """Solo se borran .laz, otros archivos quedan intactos."""
        other = classified_dir_with_tiles / "metadata.txt"
        other.write_text("keep me")
        monkeypatch.chdir(tmp_path)
        main()

        assert other.exists()
