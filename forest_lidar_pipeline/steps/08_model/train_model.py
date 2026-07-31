from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold


def train_rf(
    X: pd.DataFrame,
    y: pd.Series,
    n_estimators: int = 100,
    max_depth: int | None = None,
    min_samples_leaf: int = 1,
    class_weight: str | dict | None = "balanced_subsample",
    random_state: int = 42,
    **kwargs: Any,
) -> RandomForestClassifier:
    if len(y) < 2 or len(set(y)) < 2:
        raise ValueError("y must have at least 2 samples with at least 2 classes")

    model = RandomForestClassifier(
        n_estimators=n_estimators,
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        class_weight=class_weight,
        random_state=random_state,
        **kwargs,
    )
    model.fit(X, y)
    return model


def evaluate_cv(
    X: pd.DataFrame,
    y: pd.Series,
    n_splits: int = 5,
    n_estimators: int = 100,
    random_state: int = 42,
    class_weight: str | dict | None = "balanced_subsample",
    max_depth: int | None = None,
    min_samples_leaf: int = 1,
) -> dict[str, Any]:
    class_counts = y.value_counts()
    rare_classes = class_counts[class_counts < n_splits].index
    if len(rare_classes) > 0:
        mask = y.isin(rare_classes)
        X = X[~mask]
        y = y[~mask]
        y = y.reset_index(drop=True)
        X = X.reset_index(drop=True)

    if len(y) < 2 or len(y.unique()) < 2:
        return {
            "macro_f1": 0.0,
            "macro_f1_std": 0.0,
            "accuracy": 0.0,
            "accuracy_std": 0.0,
            "balanced_accuracy": 0.0,
            "balanced_accuracy_std": 0.0,
            "cv_scores": [],
            "per_class_f1": [],
            "classes": [],
        }

    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    macro_f1_scores: list[float] = []
    accuracy_scores: list[float] = []
    balanced_accuracy_scores: list[float] = []
    per_class_f1_scores: list[list[float]] = []
    classes = sorted(y.unique())

    for train_idx, val_idx in skf.split(X, y):
        X_train, X_val = X.iloc[train_idx], X.iloc[val_idx]
        y_train, y_val = y.iloc[train_idx], y.iloc[val_idx]

        model = train_rf(X_train, y_train, n_estimators=n_estimators, random_state=random_state,
                         class_weight=class_weight, max_depth=max_depth,
                         min_samples_leaf=min_samples_leaf)
        y_pred = model.predict(X_val)

        macro_f1_scores.append(f1_score(y_val, y_pred, average="macro", zero_division=0))
        accuracy_scores.append(accuracy_score(y_val, y_pred))
        balanced_accuracy_scores.append(balanced_accuracy_score(y_val, y_pred))
        per_class_f1 = f1_score(y_val, y_pred, labels=classes, average=None, zero_division=0)
        per_class_f1_scores.append(per_class_f1)

    per_class_f1_arr = np.array(per_class_f1_scores)
    per_class_f1_mean = per_class_f1_arr.mean(axis=0).tolist()

    return {
        "macro_f1": float(np.mean(macro_f1_scores)),
        "macro_f1_std": float(np.std(macro_f1_scores)),
        "accuracy": float(np.mean(accuracy_scores)),
        "accuracy_std": float(np.std(accuracy_scores)),
        "balanced_accuracy": float(np.mean(balanced_accuracy_scores)),
        "balanced_accuracy_std": float(np.std(balanced_accuracy_scores)),
        "cv_scores": macro_f1_scores,
        "per_class_f1": per_class_f1_mean,
        "classes": classes,
    }


def evaluate_spatial_cv(
    X: pd.DataFrame,
    y: pd.Series,
    fold_path: str | Path,
    model_type: str = "rf",
    n_estimators: int = 100,
    random_state: int = 42,
    class_weight: str | dict | None = "balanced_subsample",
    max_depth: int | None = None,
    min_samples_leaf: int = 1,
    learning_rate: float = 0.1,
) -> dict[str, Any]:
    fold_df = pd.read_csv(fold_path)
    if "fold_id" in X.columns:
        y_aligned = y.reset_index(drop=True)
        X_clean = X.drop(columns=["treeID", "fold_id"]).reset_index(drop=True)
        fold_ids_clean = X["fold_id"].reset_index(drop=True)
    else:
        merged = X.merge(fold_df[["treeID", "fold_id"]], on="treeID", how="inner")
        if len(merged) == 0:
            return {"macro_f1": 0.0, "macro_f1_std": 0.0, "accuracy": 0.0, "accuracy_std": 0.0, "balanced_accuracy": 0.0, "balanced_accuracy_std": 0.0, "per_class_f1": [], "classes": [], "confusion_matrix": [], "fold_results": []}
        y_index_by_treeid = dict(zip(X["treeID"], y.index))
        aligned_indices = [y_index_by_treeid[tid] for tid in merged["treeID"]]
        y_aligned = y.loc[aligned_indices].reset_index(drop=True)
        X_clean = merged.drop(columns=["treeID", "fold_id"]).reset_index(drop=True)
        fold_ids_clean = merged["fold_id"].reset_index(drop=True)

    class_counts = y_aligned.value_counts()
    rare_classes = class_counts[class_counts < fold_df["fold_id"].nunique()].index
    if len(rare_classes) > 0:
        mask = ~y_aligned.isin(rare_classes)
        X_clean = X_clean[mask].reset_index(drop=True)
        y_aligned = y_aligned[mask].reset_index(drop=True)
        fold_ids_clean = fold_ids_clean[mask].reset_index(drop=True)

    if len(y_aligned) < 2 or y_aligned.nunique() < 2:
        return {"macro_f1": 0.0, "macro_f1_std": 0.0, "accuracy": 0.0, "accuracy_std": 0.0, "balanced_accuracy": 0.0, "balanced_accuracy_std": 0.0, "per_class_f1": [], "classes": [], "confusion_matrix": [], "fold_results": []}

    classes = sorted(y_aligned.unique())

    cw = class_weight
    if model_type in ("xgb", "lgbm") and cw == "balanced_subsample":
        cw = "balanced"

    unique_folds = sorted(fold_ids_clean.unique())
    macro_f1_scores: list[float] = []
    accuracy_scores: list[float] = []
    balanced_accuracy_scores: list[float] = []
    per_class_f1_scores: list[list[float]] = []
    conf_mat = np.zeros((len(classes), len(classes)), dtype=int)

    if model_type == "rf":
        train_fn = train_rf
        model_kwargs = {
            "n_estimators": n_estimators,
            "random_state": random_state,
            "class_weight": cw,
            "max_depth": max_depth,
            "min_samples_leaf": min_samples_leaf,
        }
    elif model_type == "xgb":
        train_fn = train_xgb
        model_kwargs = {
            "n_estimators": n_estimators,
            "random_state": random_state,
            "class_weight": cw,
            "max_depth": max_depth,
            "learning_rate": learning_rate,
        }
    elif model_type == "lgbm":
        train_fn = train_lgbm
        model_kwargs = {
            "n_estimators": n_estimators,
            "random_state": random_state,
            "class_weight": cw,
            "max_depth": max_depth,
            "learning_rate": learning_rate,
        }
    else:
        raise ValueError(f"Unsupported model_type: {model_type}")

    for val_fold in unique_folds:
        train_mask = fold_ids_clean != val_fold
        val_mask = fold_ids_clean == val_fold
        X_train, X_val = X_clean[train_mask], X_clean[val_mask]
        y_train, y_val = y_aligned[train_mask], y_aligned[val_mask]

        model = train_fn(X_train, y_train, **model_kwargs)
        y_pred = model.predict(X_val)

        macro_f1_scores.append(f1_score(y_val, y_pred, average="macro", zero_division=0))
        accuracy_scores.append(accuracy_score(y_val, y_pred))
        balanced_accuracy_scores.append(balanced_accuracy_score(y_val, y_pred))
        per_class_f1 = f1_score(y_val, y_pred, labels=classes, average=None, zero_division=0)
        per_class_f1_scores.append(per_class_f1)
        conf_mat += confusion_matrix(y_val, y_pred, labels=classes)

    per_class_f1_arr = np.array(per_class_f1_scores)
    per_class_f1_mean = per_class_f1_arr.mean(axis=0).tolist()

    return {
        "macro_f1": float(np.mean(macro_f1_scores)),
        "macro_f1_std": float(np.std(macro_f1_scores)),
        "accuracy": float(np.mean(accuracy_scores)),
        "accuracy_std": float(np.std(accuracy_scores)),
        "balanced_accuracy": float(np.mean(balanced_accuracy_scores)),
        "balanced_accuracy_std": float(np.std(balanced_accuracy_scores)),
        "per_class_f1": per_class_f1_mean,
        "classes": classes,
        "confusion_matrix": conf_mat.tolist(),
        "fold_results": [
            {
                "fold_id": int(unique_folds[i]),
                "macro_f1": macro_f1_scores[i],
                "accuracy": accuracy_scores[i],
                "balanced_accuracy": balanced_accuracy_scores[i],
                "per_class_f1": per_class_f1_scores[i].tolist(),
            }
            for i in range(len(unique_folds))
        ],
    }


def train_xgb(
    X: pd.DataFrame,
    y: pd.Series,
    n_estimators: int = 100,
    max_depth: int | None = 6,
    learning_rate: float = 0.1,
    random_state: int = 42,
    class_weight: str | dict | None = "balanced",
    **kwargs: Any,
) -> Any:
    if len(y) < 2 or len(set(y)) < 2:
        raise ValueError("y must have at least 2 samples with at least 2 classes")

    try:
        import xgboost as xgb
    except ImportError:
        raise ImportError("xgboost is required. Install it with: pip install xgboost")

    from sklearn.preprocessing import LabelEncoder

    le = LabelEncoder()
    y_enc = le.fit_transform(y)
    classes = le.classes_

    model = xgb.XGBClassifier(
        n_estimators=n_estimators,
        max_depth=max_depth,
        learning_rate=learning_rate,
        random_state=random_state,
        **kwargs,
    )
    model.fit(X, y_enc)

    return _XGBWrapper(model, classes)


class _XGBWrapper:
    def __init__(self, model: Any, classes: np.ndarray) -> None:
        self.model = model
        self._classes = classes
        self.n_estimators = model.n_estimators
        self.max_depth = model.max_depth

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        pred_enc = self.model.predict(X)
        return self._classes[pred_enc.astype(int)]

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        return self.model.predict_proba(X)

    @property
    def classes_(self) -> np.ndarray:
        return self._classes

    @property
    def feature_importances_(self) -> np.ndarray:
        return self.model.feature_importances_


def train_lgbm(
    X: pd.DataFrame,
    y: pd.Series,
    n_estimators: int = 100,
    max_depth: int | None = -1,
    learning_rate: float = 0.1,
    random_state: int = 42,
    class_weight: str | dict | None = "balanced",
    **kwargs: Any,
) -> Any:
    if len(y) < 2 or len(set(y)) < 2:
        raise ValueError("y must have at least 2 samples with at least 2 classes")

    try:
        import lightgbm as lgbm
    except ImportError:
        raise ImportError("lightgbm is required. Install it with: pip install lightgbm")

    model = lgbm.LGBMClassifier(
        n_estimators=n_estimators,
        max_depth=max_depth,
        learning_rate=learning_rate,
        random_state=random_state,
        class_weight=class_weight,
        verbose=-1,
        **kwargs,
    )
    model.fit(X, y)
    return model


def train_on_all(
    X: pd.DataFrame,
    y: pd.Series,
    model_type: str = "rf",
    n_estimators: int = 100,
    random_state: int = 42,
    **kwargs: Any,
) -> Any:
    n_classes = y.nunique()
    if n_classes < 2:
        raise ValueError(
            f"train_on_all requires at least 2 classes, got {n_classes} "
            f"(labels: {sorted(set(y))}). Check labeled data."
        )
    if len(y) < n_classes:
        raise ValueError(
            f"train_on_all requires at least as many samples as classes, "
            f"got {len(y)} samples for {n_classes} classes"
        )
    if model_type == "rf":
        return train_rf(X, y, n_estimators=n_estimators, random_state=random_state, **kwargs)
    elif model_type == "xgb":
        return train_xgb(X, y, n_estimators=n_estimators, random_state=random_state, **kwargs)
    elif model_type == "lgbm":
        return train_lgbm(X, y, n_estimators=n_estimators, random_state=random_state, **kwargs)
    else:
        raise ValueError(f"Unsupported model_type: {model_type}")


def extract_feature_importances(
    model: Any,
    feature_names: pd.Index,
) -> pd.Series:
    importances = model.feature_importances_
    series = pd.Series(importances, index=feature_names)
    return series.sort_values(ascending=False)
