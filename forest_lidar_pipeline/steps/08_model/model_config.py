"""Configuracion de los modelos base, leida de params.yaml.

Es la UNICA definicion de los hiperparametros: la usan train_baselines,
evaluate_holdout y evaluate_train_all. Antes cada etapa leia una parte
distinta de params.yaml (train.baselines para unas, train.final_eval para
otras) y el comando de la etapa no coincidia con el artefacto que producia:
una corrida limpia daba un numero distinto del que estaba registrado.

La tabla vive en params.yaml, bajo train.baselines:

    baselines:
      random_state: 42
      por_defecto: {n_estimators: 100, max_depth: 10, ...}
      grupo:
        rf:   {n_estimators: 275, max_depth: 16, ...}
        xgb:  {n_estimators: 325, max_depth: 6, ...}
      especie:
        rf:   {n_estimators: 425, max_depth: 14, ...}

Para cambiar el comportamiento de un modelo se edita esa tabla y se vuelve a
correr el pipeline. No hay numeros escondidos en etapas congeladas.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

# Config que se usa cuando la tabla no define un modelo o nivel concreto.
DEFAULT = {
    "n_estimators": 100,
    "max_depth": 10,
    "min_samples_leaf": 2,
    "class_weight": "balanced",
    "learning_rate": 0.1,
}

# Modelos que aceptan learning_rate.
CON_LEARNING_RATE = ("xgb", "lgbm")

NIVELES = ("grupo", "especie", "familia")


def leer_train(path: str | Path = "params.yaml") -> dict[str, Any]:
    """Devuelve la seccion train completa de params.yaml."""
    import yaml

    with open(path) as fh:
        cfg = yaml.safe_load(fh) or {}
    return cfg.get("train", {}) or {}


def leer_params(path: str | Path = "params.yaml") -> dict[str, Any]:
    """Devuelve la seccion train.baselines de params.yaml."""
    train_cfg = leer_train(path)
    baselines = dict(train_cfg.get("baselines", {}) or {})
    # el nivel taxonomico es un default de la CLI, no un parametro del modelo
    baselines["_taxonomy_level"] = (
        train_cfg.get("taxonomy", {}) or {}).get("level", "grupo")
    return baselines


def config_de_modelo(
    params: dict[str, Any],
    nivel: str,
    modelo: str,
    **overrides: Any,
) -> dict[str, Any]:
    """Configuracion efectiva de un modelo en un nivel.

    Se resuelve en este orden: lo que pida el override, la tabla del nivel y
    el modelo, el default por defecto de la tabla, y por ultimo DEFAULT.
    """
    cfg = dict(DEFAULT)
    por_defecto = params.get("por_defecto") or {}
    cfg.update(por_defecto)
    por_nivel = params.get(nivel) or {}
    if isinstance(por_nivel, dict):
        cfg.update(por_nivel.get(modelo) or {})
    semilla = params.get("random_state")
    if semilla is not None:
        cfg["random_state"] = semilla
    for clave, valor in overrides.items():
        if valor is not None:
            cfg[clave] = valor
    # los modelos que no usan learning_rate no lo necesitan
    if modelo not in CON_LEARNING_RATE:
        cfg.pop("learning_rate", None)
    return cfg
