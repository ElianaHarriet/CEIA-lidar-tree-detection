from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score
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
            "cv_scores": [],
            "per_class_f1": [],
            "classes": [],
        }

    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=random_state)
    macro_f1_scores: list[float] = []
    accuracy_scores: list[float] = []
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
        per_class_f1 = f1_score(y_val, y_pred, labels=classes, average=None, zero_division=0)
        per_class_f1_scores.append(per_class_f1)

    per_class_f1_arr = np.array(per_class_f1_scores)
    per_class_f1_mean = per_class_f1_arr.mean(axis=0).tolist()

    return {
        "macro_f1": float(np.mean(macro_f1_scores)),
        "macro_f1_std": float(np.std(macro_f1_scores)),
        "accuracy": float(np.mean(accuracy_scores)),
        "accuracy_std": float(np.std(accuracy_scores)),
        "cv_scores": macro_f1_scores,
        "per_class_f1": per_class_f1_mean,
        "classes": classes,
    }


def extract_feature_importances(
    model: RandomForestClassifier,
    feature_names: pd.Index,
) -> pd.Series:
    importances = model.feature_importances_
    series = pd.Series(importances, index=feature_names)
    return series.sort_values(ascending=False)
