from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

logger = logging.getLogger(__name__)

DEFAULT_TAXONOMY_PATH = Path(__file__).parent.parent.parent / "config" / "taxonomy.yaml"


def load_taxonomy_map(
    taxonomy_path: str | Path | None = None, key: str = "species_to_family"
) -> dict[str, str]:
    path = Path(taxonomy_path) if taxonomy_path else DEFAULT_TAXONOMY_PATH
    if not path.exists():
        logger.warning("Taxonomy file not found at %s — returning empty map", path)
        return {}
    with open(path) as f:
        cfg = yaml.safe_load(f) or {}
    mapping = cfg.get(key, {}) or {}
    return {str(k).strip(): str(v).strip() for k, v in mapping.items()}


def load_species_to_family(taxonomy_path: str | Path | None = None) -> dict[str, str]:
    return load_taxonomy_map(taxonomy_path, key="species_to_family")


def load_species_to_group(taxonomy_path: str | Path | None = None) -> dict[str, str]:
    return load_taxonomy_map(taxonomy_path, key="species_to_group")


def map_species_to_family(
    species: str | None,
    mapping: dict[str, str] | None = None,
    taxonomy_path: str | Path | None = None,
) -> str | None:
    if species is None or (isinstance(species, float) and pd.isna(species)):
        return None
    s = str(species).strip()
    if not s:
        return None
    if mapping is None:
        mapping = load_species_to_family(taxonomy_path)
    return mapping.get(s)


def map_species_to_group(
    species: str | None,
    mapping: dict[str, str] | None = None,
    taxonomy_path: str | Path | None = None,
) -> str | None:
    if species is None or (isinstance(species, float) and pd.isna(species)):
        return None
    s = str(species).strip()
    if not s:
        return None
    if mapping is None:
        mapping = load_species_to_group(taxonomy_path)
    return mapping.get(s)


def add_family_column(
    df: pd.DataFrame,
    species_col: str = "Especie",
    family_col: str = "Familia",
    taxonomy_path: str | Path | None = None,
    mapping: dict[str, str] | None = None,
    strict: bool = False,
) -> pd.DataFrame:
    if mapping is None:
        mapping = load_species_to_family(taxonomy_path)
    if species_col not in df.columns:
        raise KeyError(f"Column '{species_col}' not found in DataFrame")
    df = df.copy()
    df[family_col] = df[species_col].apply(lambda x: map_species_to_family(x, mapping))
    missing = df[df[family_col].isna() & df[species_col].notna()][species_col].unique()
    if len(missing) > 0:
        msg = f"Species without family mapping: {list(missing)}"
        if strict:
            raise ValueError(msg)
        logger.warning(msg)
    return df


def add_group_column(
    df: pd.DataFrame,
    species_col: str = "Especie",
    group_col: str = "Grupo",
    taxonomy_path: str | Path | None = None,
    mapping: dict[str, str] | None = None,
    strict: bool = False,
) -> pd.DataFrame:
    if mapping is None:
        mapping = load_species_to_group(taxonomy_path)
    if species_col not in df.columns:
        raise KeyError(f"Column '{species_col}' not found in DataFrame")
    df = df.copy()
    df[group_col] = df[species_col].apply(lambda x: map_species_to_group(x, mapping))
    missing = df[df[group_col].isna() & df[species_col].notna()][species_col].unique()
    if len(missing) > 0:
        msg = f"Species without group mapping: {list(missing)}"
        if strict:
            raise ValueError(msg)
        logger.warning(msg)
    return df


def validate_taxonomy_coverage(
    species_list: list[str],
    mapping: dict[str, str] | None = None,
    taxonomy_path: str | Path | None = None,
    key: str = "species_to_family",
) -> dict[str, Any]:
    if mapping is None:
        mapping = load_taxonomy_map(taxonomy_path, key=key)
    missing = [s for s in species_list if s not in mapping]
    return {
        "total_species": len(species_list),
        "mapped": len(species_list) - len(missing),
        "missing": missing,
        "coverage_pct": round(100 * (len(species_list) - len(missing)) / len(species_list), 2) if species_list else 0,
    }


# Orden canónico de los grupos ecológicos. El orden alfabético pondría
# "Codominante" antes que "Dominante" (C < D) y desplazaría el índice de cada
# clase en reportes, matrices y SHAP; este orden mantiene a Dominante primero.
GRUPO_ORDEN = ("Dominante", "Codominante")


def ordenar_clases(labels: Any) -> list[Any]:
    """Ordena etiquetas dejando los grupos ecológicos en su orden canónico.

    Conserva el tipo original de cada etiqueta (los tests y el nivel de especie
    usan enteros y códigos de cuatro letras) y solo reordena.
    """
    valores = list(dict.fromkeys(labels))
    conocidos = [v for g in GRUPO_ORDEN for v in valores if str(v) == g]
    resto = sorted((v for v in valores if str(v) not in GRUPO_ORDEN), key=str)
    return conocidos + resto
