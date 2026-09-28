#!/usr/bin/env python3
"""Tests de las herramientas CLI de herramientas/.

    cd forest_lidar_pipeline && uv run pytest ../herramientas -q

Tambien se pueden correr desde la raiz del repo:

    uv run --with pytest python -m pytest herramientas -q

Los tests funcionales se omiten si faltan los datos del pipeline. Los de
argumentos, de formato de salida y de errores de usuario corren siempre: no
necesitan datos ni geopandas.
"""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "herramientas" / "scripts"
REPORTING = ROOT / "forest_lidar_pipeline" / "data" / "06_reporting"
FEATURES = ROOT / "forest_lidar_pipeline" / "data" / "04_features"

CLI = ["inspect_tree.py", "filter_trees.py", "site_summary.py",
       "compare_models.py", "export_subset.py", "render_productos.py"]

needs_data = pytest.mark.skipif(
    not (REPORTING / "species_predictions.gpkg").exists(),
    reason="sin datos del pipeline (correr dvc repro primero)",
)
needs_geo = pytest.mark.skipif(
    importlib.util.find_spec("geopandas") is None,
    reason="sin geopandas (uv run --with geopandas ...)",
)
needs_pandas_stack = pytest.mark.skipif(
    importlib.util.find_spec("geopandas") is None
    or importlib.util.find_spec("pyarrow") is None,
    reason="sin geopandas/pyarrow (uv run --with geopandas --with pyarrow ...)",
)
needs_render = pytest.mark.skipif(
    importlib.util.find_spec("rasterio") is None
    or importlib.util.find_spec("matplotlib") is None,
    reason="sin rasterio/matplotlib",
)
has_tiles = pytest.mark.skipif(
    not (FEATURES / "dsm").exists() or not (FEATURES / "dtm").exists(),
    reason="sin tiles de DSM/DTM (correr dvc repro primero)",
)


def run(script, *args, cwd=None):
    """Corre un CLI y devuelve el CompletedProcess."""
    return subprocess.run([sys.executable, str(SCRIPTS / script), *args],
                          check=False, capture_output=True, text=True,
                          cwd=str(cwd or ROOT))


@pytest.mark.parametrize("script", CLI)
def test_help_ok(script):
    r = run(script, "--help")
    assert r.returncode == 0, r.stderr
    assert "usage:" in r.stdout.lower()


@pytest.mark.parametrize("script", CLI)
def test_help_needs_no_third_party(script, tmp_path):
    """--help no debe depender de numpy, geopandas ni matplotlib.

    Regresion: render_productos.py tenia numpy a nivel de modulo, unico caso
    entre los seis, y por eso fallaba --help con un interprete pelado.
    """
    code = (f"import runpy,sys;sys.argv=['{script}','--help'];"
            f"runpy.run_path({str(SCRIPTS / script)!r}, run_name='__main__')")
    r = subprocess.run([sys.executable, "-S", "-c", code], check=False,
                       capture_output=True, text=True, cwd=str(tmp_path))
    assert r.returncode == 0, r.stderr
    assert "usage:" in r.stdout.lower()


@pytest.mark.parametrize("script", CLI)
def test_no_traceback_on_missing_input(script, tmp_path):
    """Un input inexistente debe dar error limpio, no un traceback."""
    r = run(script, "--tile", "NO_EXISTE", "--input", str(tmp_path / "nope.gpkg"),
            "--trees", str(tmp_path / "nope.gpkg"),
            "--data-dir", str(tmp_path / "nope"),
            cwd=tmp_path)
    assert "Traceback" not in r.stderr, r.stderr


@needs_geo
def test_filter_trees_output_extension_decides_format(tmp_path):
    """La extension de --output manda, no --format.

    Regresion: --format csv --output x.gpkg escribia texto CSV dentro de un
    archivo .gpkg y reportaba 'escrito'.
    """
    out = tmp_path / "salida.gpkg"
    r = run("filter_trees.py", "--grupo", "Dominante", "--format", "csv",
            "--output", str(out), "--overwrite")
    assert r.returncode == 0, r.stderr
    import geopandas as gpd
    gdf = gpd.read_file(out, layer="predictions")
    assert len(gdf) > 0
    assert gdf.crs is not None


@needs_geo
def test_filter_trees_rejects_unknown_extension(tmp_path):
    r = run("filter_trees.py", "--grupo", "Dominante",
            "--output", str(tmp_path / "salida.bogus"))
    assert r.returncode != 0
    assert "Traceback" not in r.stderr
    assert "no soportada" in (r.stdout + r.stderr)


@needs_geo
def test_filter_trees_refuses_overwrite_without_flag(tmp_path):
    out = tmp_path / "ya.gpkg"
    out.write_bytes(b"no soy un geopackage")
    r = run("filter_trees.py", "--grupo", "Dominante", "--output", str(out))
    assert r.returncode != 0
    assert "ya existe" in (r.stdout + r.stderr)
    assert out.read_bytes() == b"no soy un geopackage"


@needs_geo
def test_filter_trees_reports_missing_columns(tmp_path):
    r = run("filter_trees.py", "--input",
            str(REPORTING / "error_analysis" / "cv_errors.gpkg"),
            "--grupo", "Dominante")
    assert r.returncode != 0
    assert "Traceback" not in r.stderr
    assert "predicted_species" in (r.stdout + r.stderr)


@needs_data
@needs_geo
def test_site_summary_especie_has_no_zero_columns(tmp_path):
    """Con --level especie las columnas de clase no pueden quedar en cero.

    Regresion: las columnas estavam fijas a Dominante/Subdominante, asi que
    con predicciones de especie la tabla por tesela salia entera en ceros.
    """
    out = tmp_path / "especie.csv"
    r = run("site_summary.py", "--level", "especie", "--output", str(out))
    assert r.returncode == 0, r.stderr
    import pandas as pd
    df = pd.read_csv(out)
    assert "Dominante" not in df.columns
    assert "Subdominante" not in df.columns
    assert df["SCLO"].sum() > 0
    assert df["CAPA"].sum() > 0


@needs_data
@needs_geo
def test_site_summary_grupo_still_has_group_columns(tmp_path):
    out = tmp_path / "grupo.csv"
    r = run("site_summary.py", "--level", "grupo", "--output", str(out))
    assert r.returncode == 0, r.stderr
    import pandas as pd
    df = pd.read_csv(out)
    assert {"Dominante", "Subdominante"} <= set(df.columns)
    assert df["Dominante"].sum() > 0


@needs_data
@needs_pandas_stack
def test_inspect_tree_feat_dir_does_not_leak_repo_features(tmp_path):
    """Un --feat-dir que no existe no puede devolver features del repo.

    Regresion: FEAT era constante de modulo, asi que --data-dir no aislaba
    nada y las features se leian siempre del parquet del repo.
    """
    r = run("inspect_tree.py", "--tree-id", "3",
            "--feat-dir", str(tmp_path / "no_existe"))
    assert r.returncode == 0, r.stderr
    assert "area_m2" not in r.stdout
    assert "aviso" in r.stderr


@needs_data
@needs_pandas_stack
def test_inspect_tree_json_shape():
    r = run("inspect_tree.py", "--tree-id", "3", "--format", "json")
    assert r.returncode == 0, r.stderr
    import json
    info = json.loads(r.stdout)
    assert info["treeID"] == 3
    assert "height_m" in info and "predicted_species" in info


@needs_data
def test_compare_models_grupo():
    r = run("compare_models.py", "--level", "grupo", "--metric", "macro_f1")
    assert r.returncode == 0, r.stderr
    assert "baseline_rf" in r.stdout and "mejor:" in r.stdout


@needs_data
@needs_geo
def test_filter_trees_table(tmp_path):
    out = tmp_path / "marca.csv"
    r = run("filter_trees.py", "--grupo", "Dominante", "--min-prob", "0.7",
            "--output", str(out))
    assert r.returncode == 0, r.stderr
    assert out.exists() and out.stat().st_size > 0


@needs_data
@needs_geo
def test_site_summary_csv(tmp_path):
    out = tmp_path / "resumen.csv"
    r = run("site_summary.py", "--output", str(out))
    assert r.returncode == 0, r.stderr
    assert out.exists() and out.stat().st_size > 0


@needs_data
@needs_geo
def test_export_subset_bbox_validation(tmp_path):
    """Un bbox invalido debe fallar con mensaje, no escribir un archivo."""
    for bad in ["1,2,3", "5,5,1,1", "a,b,c,d"]:
        r = run("export_subset.py", "--bbox", bad,
                "--output", str(tmp_path / f"{bad}.gpkg"))
        assert r.returncode != 0, f"bbox {bad} deberia fallar"
        assert "Traceback" not in r.stderr, r.stderr


@needs_data
@needs_geo
def test_export_subset_writes_features(tmp_path):
    out = tmp_path / "subset.gpkg"
    r = run("export_subset.py", "--bbox", "4444228,7514370,4445029,7515033",
            "--output", str(out), "--overwrite")
    assert r.returncode == 0, r.stderr
    assert out.exists() and out.stat().st_size > 0
    import geopandas as gpd
    assert len(gpd.read_file(out)) > 0


def _renderable_tiles():
    """Teselas con DSM y DTM. Las que solo tienen DSM no se pueden renderizar."""
    dsm = {p.name[: -len("_dsm.tif")] for p in (FEATURES / "dsm").glob("*_dsm.tif")}
    dtm = {p.name[: -len("_dtm.tif")] for p in (FEATURES / "dtm").glob("*_dtm.tif")}
    return sorted(dsm & dtm)


@needs_render
@has_tiles
@pytest.mark.slow
def test_render_productos_writes_pngs(tmp_path):
    """Un render real produce los dos PNG pedidos, a resolucion baja."""
    tiles = _renderable_tiles()
    if not tiles:
        pytest.skip("sin teselas con DSM y DTM")
    r = run("render_productos.py", "--tile", tiles[0], "--level", "grupo",
            "--products", "chm_map", "dsm_hillshade",
            "--output-dir", str(tmp_path / "vis"), "--dpi", "30")
    assert r.returncode == 0, r.stderr
    pngs = sorted((tmp_path / "vis").glob("*.png"))
    assert len(pngs) == 2, [p.name for p in pngs]
    assert all(p.stat().st_size > 0 for p in pngs)


@needs_render
@has_tiles
def test_render_productos_no_dir_on_invalid_tile(tmp_path):
    """Un --tile invalido no debe dejar el directorio de salida creado.

    Regresion: out_dir.mkdir se ejecutaba antes de validar la tesela.
    """
    out = tmp_path / "vis"
    r = run("render_productos.py", "--tile", "NO_EXISTE",
            "--output-dir", str(out), "--dpi", "30")
    assert r.returncode != 0
    assert not out.exists(), "creo el directorio pese a fallar"


@needs_render
def test_render_productos_list_tiles_runs():
    r = run("render_productos.py", "--list-tiles")
    assert r.returncode == 0, r.stderr
    assert "renderizables" in r.stdout


# --- _common: una sola definicion de paths, EPSG, taxonomia y paleta --------

needs_yaml = pytest.mark.skipif(
    importlib.util.find_spec("yaml") is None,
    reason="sin pyyaml (uv run --with pyyaml ...)",
)


def _common():
    sys.path.insert(0, str(SCRIPTS))
    import _common as mod
    return mod


def test_common_resolves_paths_against_repo_root():
    """Las rutas por defecto no dependen del directorio de trabajo.

    Regresion: todos los scripts usaban literales relativos, asi que solo
    funcionaban corriendo desde la raiz del repo.
    """
    c = _common()
    assert c.RPT == ROOT / "forest_lidar_pipeline" / "data" / "06_reporting"
    assert c.FEAT == ROOT / "forest_lidar_pipeline" / "data" / "04_features"
    assert c.RPT.is_absolute() and c.FEAT.is_absolute()


def test_common_targets_epsg_5346():
    c = _common()
    assert c.TARGET_EPSG == 5346
    assert c.PRED_LAYER == "predictions"


@needs_yaml
def test_common_loads_taxonomy():
    """La taxonomia se lee del YAML del pipeline, no de una copia local."""
    c = _common()
    tax = c.load_taxonomy()
    assert tax["species_to_group"]["HAIM"] == "Dominante"
    assert tax["species_to_group"]["ASQU"] == "Subdominante"
    assert c.grupo_de_especie("SCLO", tax) == "Dominante"
    assert c.especies_de_grupo("Dominante", tax) == ["HAIM", "SCLO"]


@needs_yaml
def test_group_colors_cover_every_taxonomy_group():
    """La paleta tiene que cubrir todos los grupos de taxonomy.yaml.

    Si taxonomy.yaml gana un grupo y la paleta no, el mapa lo dibujaria con el
    color de fallback en vez de fallar.
    """
    c = _common()
    tax = c.load_taxonomy()
    for grupo in set(tax["species_to_group"].values()):
        assert grupo in c.GRUPO_COLORS, f"sin color definido para {grupo}"
    assert list(c.GRUPO_COLORS) == c.GRUPO_ORDEN


@needs_yaml
def test_unknown_species_fails_loudly():
    c = _common()
    with pytest.raises(SystemExit):
        c.grupo_de_especie("XXXX")


def test_qgis_palette_matches_common():
    """El .qml y el .qgs de QGIS usan la misma paleta que los mapas impresos.

    Regresion: el .qml usaba la paleta Material Design y render_productos.py
    otra oscura, asi que el mapa de QGIS y el PDF no coincidian.

    Se busca el triplet RGBA a secas, sin el atributo que lo envuelve: el
    .qml lo guarda como v="26,107,60,255" y el .qgs que escribe QGIS 3.44
    como value="26,107,60,255", y el test tiene que aguantar ambos.
    """
    c = _common()
    qml = ROOT / "herramientas" / "qgis" / "estilos" / "dominante_subdominante.qml"
    qgs = ROOT / "herramientas" / "qgis" / "INTA_Bosque_Yuto.qgs"
    esperado = sorted(f"{int(col[1:3], 16)},{int(col[3:5], 16)},"
                      f"{int(col[5:7], 16)},255"
                      for col in c.GRUPO_COLORS.values())
    for path in (qml, qgs):
        texto = path.read_text()
        for rgba in esperado:
            assert rgba in texto, f"{path.name} no usa {rgba} de _common.py"


def test_qgz_contains_the_current_qgs():
    """El .qgz no puede quedar desincronizado del .qgs que lo origina."""
    import zipfile
    qgz = ROOT / "herramientas" / "qgis" / "INTA_Bosque_Yuto.qgz"
    qgs = ROOT / "herramientas" / "qgis" / "INTA_Bosque_Yuto.qgs"
    with zipfile.ZipFile(qgz) as z:
        assert "INTA_Bosque_Yuto.qgs" in z.namelist()
        assert z.read("INTA_Bosque_Yuto.qgs") == qgs.read_bytes()


def test_qgs_declares_every_layer_in_the_layer_tree():
    """Cada capa del proyecto tiene que aparecer en el arbol de capas.

    Regresion: el .qgs declaraba las tres capas en <projectlayers> pero no
    tenia <layer-tree-group>, asi que QGIS abria el proyecto con el canvas
    en blanco y sin capas en el panel. Como el archivo esta escrito a mano,
    nada avisaba del olvido: solo se ve al abrirlo.
    """
    import xml.etree.ElementTree as ET
    qgs = ROOT / "herramientas" / "qgis" / "INTA_Bosque_Yuto.qgs"
    root = ET.parse(qgs).getroot()
    declaradas = [m.findtext("id") for m in root.findall("./projectlayers/maplayer")]
    en_arbol = [l.get("id") for l in root.findall("./layer-tree-group/layer-tree-layer")]
    assert en_arbol, "falta <layer-tree-group>: QGIS abre el proyecto en blanco"
    assert sorted(en_arbol) == sorted(declaradas), (
        f"el arbol y <projectlayers> no coinciden: {en_arbol} vs {declaradas}")


def test_qgs_uses_relative_paths_to_the_data():
    """Las datasources tienen que ser relativas, no absolutas.

    Regresion: con la ruta absoluta (/Users/<quien>/...) el proyecto solo le
    funciona a quien lo escribio, y en cualquier otra maquina QGIS complains
    "Invalid Data Source" con la ruta vacia. El proyecto se distribuye con
    el repo, asi que tiene que funcionar desde cualquier clon.
    """
    import xml.etree.ElementTree as ET
    qgs = ROOT / "herramientas" / "qgis" / "INTA_Bosque_Yuto.qgs"
    root = ET.parse(qgs).getroot()
    assert root.findtext("./properties/Paths/Absolute") == "false", (
        "el .qgs no declara <Paths><Absolute>false</Absolute>")
    fuentes = [m.findtext("datasource") for m in root.findall("./projectlayers/maplayer")]
    assert fuentes, "el proyecto no tiene capas"
    for src in fuentes:
        ruta = src.split("|")[0]
        assert not ruta.startswith("/"), f"datasource absoluto: {ruta}"
        assert ruta.startswith("../../"), f"no es relativo al repo: {ruta}"


@pytest.mark.parametrize("script", CLI)
def test_scripts_run_from_any_cwd(script, tmp_path):
    """Correr desde otro directorio no rompe la resolucion de defaults.

    Con rutas relativas en el codigo, todos los scripts fallaban salvo que
    el CWD fuera la raiz del repo.
    """
    r = run(script, "--help", cwd=tmp_path)
    assert r.returncode == 0, r.stderr


@needs_data
def test_defaults_resolve_from_another_cwd(tmp_path):
    """Un script que lee datos por default los encuentra desde otro CWD."""
    r = run("site_summary.py", "--level", "grupo", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert "arboles" in r.stdout


# --- el README no se desincroniza de los CLI -------------------------------

def test_readme_flags_exist_in_the_scripts():
    """Todo flag que el README documenta tiene que existir en el script.

    Regresion: el README documento --level como si aceptara una lista separada
    por pipes, y casi se le agrega --add-columns a site_summary.py, que nunca
    lo tuvo.
    """
    readme = (ROOT / "herramientas" / "README.md").read_text()
    for flag in ("--list-tiles", "--overwrite", "--feat-dir", "--no-features"):
        assert flag in readme, f"{flag} no esta documentado"
        assert any(flag in (SCRIPTS / s).read_text() for s in CLI), \
            f"{flag} se documenta pero no existe en ningun script"


def test_readme_mentions_every_cli():
    """Los seis scripts aparecen en el README."""
    readme = (ROOT / "herramientas" / "README.md").read_text()
    for script in CLI:
        assert script in readme, f"{script} no esta en el README"


def test_docs_do_not_contradict_epsg_5346():
    """EPSG:5346 es POSGAR 2007 faja 4, no faja 5.

    Regresion: el README raiz y el quickstart lo describian como Argentina 5.
    """
    for path in (ROOT / "README.md", ROOT / "docs" / "quickstart.md"):
        texto = path.read_text()
        assert "5346" in texto
        assert "faja 5" not in texto and "Argentina 5" not in texto
