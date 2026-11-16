"""Ajuste de hiperparametros de los modelos base.

Es una HERRAMIENTA, no una etapa del pipeline. Propone valores para la tabla
train.baselines de params.yaml y no deja ningun artefacto que el pipeline
consuma: asi el pipeline no depende de resultados congelados y se puede
borrar y rehacer sin heredar nada.

    make tune
    uv run python steps/08_model/tune_baselines.py \
        --feature-path data/04_features/tree_features_with_rgb.parquet \
        --fold-path data/06_reporting/fold_assignments.csv \
        --output-dir data/06_reporting/tuning_results --n-trials 50 --seed 42

Los valores que salen se copian a params.yaml, a mano, y se revisan. El
ajuste es determinista: con la misma semilla y los mismos datos, vuelve a
proponer los mismos valores.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

import optuna
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from model_config import leer_train  # noqa: E402
from train_baselines import SUPPORTED_MODELS  # noqa: E402
from train_model import evaluate_spatial_cv  # noqa: E402

logger = logging.getLogger(__name__)

optuna.logging.set_verbosity(optuna.logging.WARNING)


def prepare_data(
    feature_path: str | Path,
    fold_path: str | Path,
    taxonomy_level: str | None = None,
) -> tuple[pd.DataFrame, pd.Series]:
    """Load features, merge labels/folds, and return (X, y) for spatial CV."""
    features = pd.read_parquet(feature_path)
    fold_df = pd.read_csv(fold_path)
    if taxonomy_level is None:
        try:
            import yaml as _yaml
            with open("params.yaml") as _f:
                _cfg = _yaml.safe_load(_f) or {}
            taxonomy_level = _cfg.get("train", {}).get("taxonomy", {}).get("level", "grupo")
        except Exception:
            taxonomy_level = "grupo"
    # resolve column like train_baselines
    from train_baselines import _resolve_target_col  # lazy import

    target_col = _resolve_target_col(fold_df, taxonomy_level)
    cols_to_merge = ["treeID", "fold_id", target_col]
    for c in ["Especie", "Familia", "Grupo"]:
        if c not in cols_to_merge and c in fold_df.columns:
            cols_to_merge.append(c)
    merged = features.merge(fold_df[cols_to_merge], on="treeID", how="inner")
    merged = merged.dropna(subset=[target_col])
    merged = merged[merged[target_col].astype(str).str.strip() != ""].reset_index(drop=True)

    exclude_cols = {"treeID"}
    feature_cols = [
        c for c in features.select_dtypes(include=["number"]).columns if c not in exclude_cols
    ]
    object_cols = [c for c in features.columns if c not in exclude_cols and c not in feature_cols]
    if object_cols:
        logger.warning("Excluding non-numeric columns from features: %s", object_cols)

    X = merged[["treeID", "fold_id"] + feature_cols].copy()
    y = merged[target_col].astype(str)
    X[feature_cols] = X[feature_cols].fillna(0)
    return X, y


def suggest_params(trial: optuna.Trial, model_type: str) -> dict[str, Any]:
    """Sample a hyperparameter configuration for a model type."""
    if model_type == "rf":
        return {
            "n_estimators": trial.suggest_int(name="n_estimators", low=50, high=600, step=25),
            "max_depth": trial.suggest_int(name="max_depth", low=3, high=40),
            "min_samples_leaf": trial.suggest_int(name="min_samples_leaf", low=1, high=15),
            "class_weight": trial.suggest_categorical(
                "class_weight", ["balanced", "balanced_subsample"]
            ),
        }
    if model_type == "xgb":
        return {
            "n_estimators": trial.suggest_int(name="n_estimators", low=50, high=400, step=25),
            "max_depth": trial.suggest_int(name="max_depth", low=2, high=15),
            "learning_rate": trial.suggest_float("learning_rate", 1e-3, 0.5, log=True),
            "class_weight": trial.suggest_categorical(
                "class_weight", ["balanced", "balanced_subsample", None]
            ),
        }
    if model_type == "lgbm":
        return {
            "n_estimators": trial.suggest_int(name="n_estimators", low=50, high=400, step=25),
            "max_depth": trial.suggest_int(name="max_depth", low=2, high=15),
            "learning_rate": trial.suggest_float("learning_rate", 1e-3, 0.5, log=True),
            "class_weight": trial.suggest_categorical(
                "class_weight", ["balanced", "balanced_subsample", None]
            ),
        }
    raise ValueError(f"Unsupported model_type: {model_type}")


def objective_factory(
    X: pd.DataFrame,
    y: pd.Series,
    fold_path: str | Path,
    model_type: str,
    random_state: int,
) -> Any:
    def objective(trial: optuna.Trial) -> float:
        config = suggest_params(trial, model_type)
        metrics = evaluate_spatial_cv(
            X, y, str(fold_path),
            model_type=model_type,
            random_state=random_state,
            n_estimators=config["n_estimators"],
            max_depth=config.get("max_depth"),
            min_samples_leaf=config.get("min_samples_leaf", 1),
            learning_rate=config.get("learning_rate", 0.1),
            class_weight=config["class_weight"],
        )
        return metrics["macro_f1"]
    return objective


def tune_baselines(
    feature_path: str | Path,
    fold_path: str | Path,
    output_dir: str | Path,
    models: list[str] | None = None,
    n_trials: int = 50,
    timeout: float | None = None,
    seed: int = 42,
    n_jobs: int = 1,
    taxonomy_level: str | None = None,
) -> dict[str, Any]:
    if models is None:
        models = SUPPORTED_MODELS
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    X, y = prepare_data(feature_path, fold_path, taxonomy_level=taxonomy_level)
    from train_baselines import _resolve_target_col
    _fold_df = pd.read_csv(fold_path)
    _target_col = _resolve_target_col(_fold_df, taxonomy_level or "grupo")
    logger.info("Tuning on %d labeled samples (%d classes)", len(y), y.nunique())

    summary: dict[str, Any] = {
        "config": {"n_trials": n_trials, "timeout": timeout, "seed": seed, "taxonomy_level": taxonomy_level or "grupo", "target_col": _target_col},
        "models": {},
    }

    for model_type in models:
        sampler = optuna.samplers.TPESampler(seed=seed)
        study = optuna.create_study(direction="maximize", sampler=sampler)
        objective = objective_factory(X, y, fold_path, model_type, seed)
        study.optimize(objective, n_trials=n_trials, timeout=timeout, n_jobs=n_jobs)

        best = study.best_trial
        best_params = best.params
        logger.info(
            "%s best macro-F1: %.4f (trial %d)",
            model_type, best.value, best.number,
        )

        summary["models"][model_type] = {
            "best_macro_f1": float(best.value),
            "best_params": best_params,
        }

        trials_df = study.trials_dataframe()
        trials_df.to_csv(output_dir / f"{model_type}_trials.csv", index=False)

    with open(output_dir / "summary.json", "w") as f:
        json.dump(summary, f, indent=2)
    logger.info("Saved tuning summary to %s", output_dir / "summary.json")
    return summary


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(
        description="Optuna hyperparameter search for RF/XGB/LGBM baselines (spatial CV)"
    )
    parser.add_argument("--feature-path", required=True)
    parser.add_argument("--fold-path", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--models", nargs="+", default=SUPPORTED_MODELS, choices=SUPPORTED_MODELS)
    parser.add_argument("--n-trials", type=int, default=None)
    parser.add_argument("--timeout", type=str, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--n-jobs", type=int, default=1)
    parser.add_argument("--taxonomy-level", default=None, choices=["grupo", "familia", "especie"], help="Taxonomy level (HU7=grupo, HU8=especie)")
    parser.add_argument("--params", default="params.yaml")
    args = parser.parse_args(argv)

    params = leer_train(args.params).get("tune", {})
    n_trials = args.n_trials or params.get("n_trials", 50)
    seed = args.seed or params.get("random_state", 42)
    timeout = args.timeout
    if timeout is None or str(timeout).lower() in ("none", "null"):
        timeout = params.get("timeout")
    if timeout is None or str(timeout).lower() in ("none", "null"):
        timeout = None
    else:
        timeout = float(timeout)

    # resolve taxonomy_level from CLI or params.yaml
    taxonomy_level = args.taxonomy_level
    if taxonomy_level is None:
        try:
            import yaml as _yaml
            with open(args.params) as _f:
                _cfg = _yaml.safe_load(_f) or {}
            taxonomy_level = _cfg.get("train", {}).get("taxonomy", {}).get("level", "grupo")
        except Exception:
            taxonomy_level = "grupo"

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
    )
    logger.info("Tuning taxonomy_level=%s", taxonomy_level)
    tune_baselines(
        feature_path=args.feature_path,
        fold_path=args.fold_path,
        output_dir=args.output_dir,
        models=args.models,
        n_trials=n_trials,
        timeout=timeout,
        seed=seed,
        n_jobs=args.n_jobs,
        taxonomy_level=taxonomy_level,
    )


if __name__ == "__main__":
    main()