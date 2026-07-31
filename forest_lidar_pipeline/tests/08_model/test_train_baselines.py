from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))


@pytest.fixture
def synthetic_data(temp_dir):
    np.random.seed(42)
    n = 30
    tree_ids = list(range(n))
    fold_ids = [0] * 10 + [1] * 10 + [2] * 10
    species = ["SCLO"] * 10 + ["CAPA"] * 10 + ["ASQU"] * 10

    fold_path = Path(temp_dir) / "fold_assignments.csv"
    pd.DataFrame({
        "treeID": tree_ids,
        "fold_id": fold_ids,
        "Especie": species,
    }).to_csv(fold_path, index=False)

    feature_data = {f"f{i}": np.random.randn(n) for i in range(4)}
    feature_data["treeID"] = tree_ids
    feature_path = Path(temp_dir) / "features.parquet"
    pd.DataFrame(feature_data).to_parquet(feature_path, index=False)

    return str(feature_path), str(fold_path), str(temp_dir)


class TestTrainBaselinesCli:
    def test_saves_joblib_model(self, synthetic_data):
        import subprocess
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "rf",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        model_file = output_dir / "rf_model.joblib"
        assert model_file.exists()

    def test_metrics_json_contains_model_path(self, synthetic_data):
        import subprocess
        import json
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "rf",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        with open(output_dir / "rf_metrics.json") as f:
            data = json.load(f)
        assert "model_path" in data
        assert str(output_dir / "rf_model.joblib") == data["model_path"]

    def test_saved_model_can_predict(self, synthetic_data):
        import subprocess
        import joblib
        import numpy as np
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "rf",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"

        model = joblib.load(output_dir / "rf_model.joblib")
        sample = pd.DataFrame({f"f{i}": np.random.randn(1, 1).flatten() for i in range(4)})
        preds = model.predict(sample)
        assert len(preds) == 1

    def test_saves_xgb_model(self, synthetic_data):
        import subprocess
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "xgb",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        assert (output_dir / "xgb_model.joblib").exists()

    def test_saves_lgbm_model(self, synthetic_data):
        import subprocess
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "lgbm",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        assert (output_dir / "lgbm_model.joblib").exists()

    def test_runs_rf_model(self, synthetic_data):
        import subprocess
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "rf",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=30,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        assert output_dir.exists()

    def test_outputs_metrics_json_per_model(self, synthetic_data):
        import subprocess
        import json
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "rf", "xgb",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"

        rf_path = output_dir / "rf_metrics.json"
        xgb_path = output_dir / "xgb_metrics.json"
        assert rf_path.exists()
        assert xgb_path.exists()

        with open(rf_path) as f:
            rf_data = json.load(f)
        assert "mean_macro_f1" in rf_data
        assert rf_data["model_type"] == "rf"

    def test_outputs_summary_json(self, synthetic_data):
        import subprocess
        import json
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "rf", "lgbm",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"

        summary_path = output_dir / "summary.json"
        assert summary_path.exists()

        with open(summary_path) as f:
            summary = json.load(f)
        assert "models" in summary
        assert "best" in summary
        assert "rf" in summary["models"]

    def test_metrics_include_fold_results(self, synthetic_data):
        import json
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "rf",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"

        with open(output_dir / "rf_metrics.json") as f:
            data = json.load(f)
        assert "fold_results" in data
        assert isinstance(data["fold_results"], list)
        assert len(data["fold_results"]) == 3
        for fold in data["fold_results"]:
            assert "fold_id" in fold
            assert "macro_f1" in fold
            assert "accuracy" in fold
            assert "balanced_accuracy" in fold

    def test_log_file_created(self, synthetic_data):
        import json
        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "rf",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"
        log_path = output_dir / "training.log"
        assert log_path.exists()
        content = log_path.read_text()
        assert "Training rf with spatial CV" in content

    def test_metrics_json_contains_feature_importances(self, synthetic_data):
        import json

        feature_path, fold_path, tmp_dir = synthetic_data
        output_dir = Path(tmp_dir) / "baseline_results"
        cli = Path(__file__).parent.parent.parent / "steps" / "08_model" / "train_baselines.py"

        result = subprocess.run(
            [
                sys.executable, str(cli),
                "--feature-path", feature_path,
                "--fold-path", fold_path,
                "--output-dir", str(output_dir),
                "--models", "rf",
                "--seed", "42",
            ],
            capture_output=True, text=True,
            timeout=60,
        )
        assert result.returncode == 0, f"stderr: {result.stderr}"

        with open(output_dir / "rf_metrics.json") as f:
            data = json.load(f)
        assert "feature_importances" in data
        fi = data["feature_importances"]
        assert isinstance(fi, dict)
        assert len(fi) == 4
        assert all(isinstance(v, float) for v in fi.values())
        assert abs(sum(fi.values()) - 1.0) < 1e-6
