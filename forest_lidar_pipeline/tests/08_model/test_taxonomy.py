import importlib.util
from pathlib import Path
import pandas as pd
import pytest

spec = importlib.util.spec_from_file_location("taxonomy", Path(__file__).parent.parent.parent / "steps" / "08_model" / "taxonomy.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
load_taxonomy_map = mod.load_taxonomy_map
map_species_to_family = mod.map_species_to_family
add_family_column = mod.add_family_column


def test_load_taxonomy_map_default():
    m = load_taxonomy_map()
    assert m["ASQU"] == "Apocynaceae"
    assert m["ANCO"] == "Fabaceae"
    assert m["SCLO"] == "Anacardiaceae"
    assert m["HAIM"] == "Bignoniaceae"
    assert m["CAPA"] == "Fabaceae"  # guayacán, comparte familia con ANCO
    assert len(m) == 5


def test_map_species_to_family():
    m = {"ASQU": "Apocynaceae"}
    assert map_species_to_family("ASQU", m) == "Apocynaceae"
    assert map_species_to_family("UNKNOWN", m) is None
    assert map_species_to_family(None, m) is None


def test_add_family_column():
    df = pd.DataFrame({"Especie": ["ASQU", "ANCO", "SCLO", "HAIM", "CAPA"]})
    out = add_family_column(df)
    assert "Familia" in out.columns
    assert out.loc[0, "Familia"] == "Apocynaceae"
    assert out.loc[1, "Familia"] == "Fabaceae"


def test_add_group_column():
    df = pd.DataFrame({"Especie": ["HAIM", "SCLO", "ASQU", "ANCO", "CAPA"]})
    out = mod.add_group_column(df)
    assert "Grupo" in out.columns
    assert out.loc[0, "Grupo"] == "Dominante"
    assert out.loc[1, "Grupo"] == "Dominante"
    assert out.loc[2, "Grupo"] == "Codominante"
    assert out.loc[4, "Grupo"] == "Codominante"


def test_species_to_group_mapping():
    m = mod.load_species_to_group()
    assert m["HAIM"] == "Dominante"
    assert m["SCLO"] == "Dominante"
    assert m["ASQU"] == "Codominante"


def test_add_family_warns_on_missing(caplog):
    df = pd.DataFrame({"Especie": ["ASQU", "UNKNOWN"]})
    out = add_family_column(df)
    assert pd.isna(out.loc[1, "Familia"])


def test_add_family_strict_raises():
    df = pd.DataFrame({"Especie": ["UNKNOWN"]})
    with pytest.raises(ValueError, match="without family"):
        add_family_column(df, strict=True)


def test_ordenar_clases_prioriza_dominante():
    # El orden alfabético pondría Codominante primero (C < D); el canónico no.
    assert mod.ordenar_clases({"Codominante", "Dominante"}) == ["Dominante", "Codominante"]
    assert mod.ordenar_clases(["Codominante", "Dominante"]) == ["Dominante", "Codominante"]


def test_ordenar_clases_conserva_tipo():
    # El nivel de especie y los tests usan enteros: no se convierten a texto.
    assert mod.ordenar_clases([2, 0, 1]) == [0, 1, 2]
    assert mod.ordenar_clases(["SCLO", "CAPA", "ASQU"]) == ["ASQU", "CAPA", "SCLO"]
