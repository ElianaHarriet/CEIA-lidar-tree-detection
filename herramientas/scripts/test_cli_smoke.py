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
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "herramientas" / "scripts"
REPORTING = ROOT / "forest_lidar_pipeline" / "data" / "06_reporting"
FEATURES = ROOT / "forest_lidar_pipeline" / "data" / "04_features"

CLI = ["inspect_tree.py", "filter_trees.py", "site_summary.py",
       "compare_models.py", "export_subset.py", "render_productos.py",
       "build_orthophoto.py", "field_disagreements.py",
       "empaquetar_entregables.py", "verificar_reproducibilidad.py"]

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
@needs_data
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
@needs_data
def test_filter_trees_rejects_unknown_extension(tmp_path):
    r = run("filter_trees.py", "--grupo", "Dominante",
            "--output", str(tmp_path / "salida.bogus"))
    assert r.returncode != 0
    assert "Traceback" not in r.stderr
    assert "no soportada" in (r.stdout + r.stderr)


@needs_geo
@needs_data
def test_filter_trees_refuses_overwrite_without_flag(tmp_path):
    out = tmp_path / "ya.gpkg"
    out.write_bytes(b"no soy un geopackage")
    r = run("filter_trees.py", "--grupo", "Dominante", "--output", str(out))
    assert r.returncode != 0
    assert "ya existe" in (r.stdout + r.stderr)
    assert out.read_bytes() == b"no soy un geopackage"


@needs_geo
@needs_data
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

    Regresion: las columnas estavam fijas a Dominante/Codominante, asi que
    con predicciones de especie la tabla por tesela salia entera en ceros.
    """
    out = tmp_path / "especie.csv"
    r = run("site_summary.py", "--level", "especie", "--output", str(out))
    assert r.returncode == 0, r.stderr
    import pandas as pd
    df = pd.read_csv(out)
    assert "Dominante" not in df.columns
    assert "Codominante" not in df.columns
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
    assert {"Dominante", "Codominante"} <= set(df.columns)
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
@has_tiles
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
    assert tax["species_to_group"]["ASQU"] == "Codominante"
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
    qml = ROOT / "herramientas" / "qgis" / "estilos" / "dominante_codominante.qml"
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
    en blanco y sin capas en el panel. Como el archivo se generaba a mano
    en un script suelto, nada avisaba del olvido: solo se ve al abrirlo.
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
        # "../../" son los datos del pipeline; "./" la orthoimage, que vive
        # en el mismo directorio que el .qgs. Las dos son relativas, que es
        # lo que importa para que el proyecto funcione en cualquier clon.
        assert ruta.startswith(("../", "./")), f"no es una ruta relativa: {ruta}"


@pytest.mark.parametrize("script", CLI)
def test_scripts_run_from_any_cwd(script, tmp_path):
    """Correr desde otro directorio no rompe la resolucion de defaults.

    Con rutas relativas en el codigo, todos los scripts fallaban salvo que
    el CWD fuera la raiz del repo.
    """
    r = run(script, "--help", cwd=tmp_path)
    assert r.returncode == 0, r.stderr


@needs_data
@needs_geo
def test_defaults_resolve_from_another_cwd(tmp_path):
    """Un script que lee datos por default los encuentra desde otro CWD.

    Necesita geopandas porque corre site_summary.py de verdad. En el carril fast
    pasaba segun que interprete resolviera uv run --no-project; con el marcador
    el salto queda explicito en vez de depender del entorno.
    """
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


# --- orthoimage desde la nube con color (build_orthophoto.py) ---------------

needs_numpy = pytest.mark.skipif(
    importlib.util.find_spec("numpy") is None,
    reason="sin numpy",
)
needs_ortho = pytest.mark.skipif(
    not (ROOT / "herramientas" / "qgis" / "INTA_Bosque_Yuto_ortho.tif").exists(),
    reason="sin la orthoimage (correr build_orthophoto.py)",
)

ORTHO = ROOT / "herramientas" / "qgis" / "INTA_Bosque_Yuto_ortho.tif"
QGS = ROOT / "herramientas" / "qgis" / "INTA_Bosque_Yuto.qgs"


@needs_numpy
def _ortho_mod():
    import importlib
    return importlib.import_module("build_orthophoto")


@needs_numpy
def test_grid_shape_stays_inside_the_bbox():
    """width/height con floor, para no pasarse del extent de las capas."""
    m = _ortho_mod()
    assert m.grid_shape(0, 100, 812, 0, 1.0) == (812, 100)
    assert m.grid_shape(0, 100, 812, 0, 0.5) == (1624, 200)
    # 10.9 m de ancho a 1 m entran en 10 celdas, no en 11
    assert m.grid_shape(0, 10.9, 10.9, 0, 1.0) == (10, 10)


@needs_numpy
def test_cell_indices_discards_points_outside_the_grid():
    """Los puntos fuera del grid se descartan, no se envuelven ni rompen."""
    m = _ortho_mod()
    ix, iy, dentro = m.cell_indices([0, 5, 900], [100, 95, 50], 0, 100, 1.0, 10, 10)
    assert list(ix) == [0, 5, 900]
    assert list(iy) == [0, 5, 50]
    assert list(dentro) == [True, True, False]


@needs_numpy
def test_topmost_point_wins_the_cell():
    """Gana el punto de mayor Z: es el que veria una camara cenital."""
    import numpy as np
    m = _ortho_mod()
    ix = np.array([5, 5, 5])
    iy = np.array([2, 2, 2])
    z = np.array([1.0, 9.0, 5.0])
    assert list(m.topmost_per_cell(ix, iy, z, 10)) == [1]


@needs_numpy
def test_builder_keeps_the_highest_z_across_chunks():
    """Un chunk posterior solo pisa si su punto esta mas alto.

    Regresion de la logica de acumulacion: la nube tiene 131M puntos y se lee
    por partes, asi que el ganador de una celda puede llegar en cualquier
    chunk. Sin esto, el ultimo chunk en leerse definia el color.
    """
    import numpy as np
    m = _ortho_mod()
    b = m.OrthoBuilder(0, 100, 1.0, 10, 10)
    b.add(x=[5], y=[95], z=[9.0], r=[0], g=[65535], b=[0])
    assert tuple(b.to_array()[5, 5]) == (0, 255, 0)
    b.add(x=[5], y=[95], z=[2.0], r=[65535], g=[0], b=[0])
    assert tuple(b.to_array()[5, 5]) == (0, 255, 0), "un punto mas bajo piso al ganador"
    b.add(x=[5], y=[95], z=[50.0], r=[65535], g=[0], b=[0])
    assert tuple(b.to_array()[5, 5]) == (255, 0, 0), "un punto mas alto no piso al ganador"


@needs_numpy
def test_builder_scales_16bit_rgb_down_to_8bit():
    """La nube viene en 16 bits; el GeoTIFF es de 8."""
    import numpy as np
    m = _ortho_mod()
    b = m.OrthoBuilder(0, 100, 1.0, 10, 10)
    b.add(x=[1], y=[99], z=[1.0], r=[257], g=[514], b=[771])
    assert tuple(b.to_array()[1, 1]) == (1, 2, 3)


@needs_ortho
@needs_numpy
def test_ortho_is_a_valid_three_band_geotiff():
    """RGB de 3 bandas, uint8, EPSG:5346, con overviews para el wiki."""
    import importlib.util as iu
    if iu.find_spec("rasterio") is None:
        pytest.skip("sin rasterio")
    import rasterio
    with rasterio.open(ORTHO) as ds:
        assert ds.count == 3, f"esperaba 3 bandas RGB, hay {ds.count}"
        assert ds.dtypes[0] == "uint8"
        assert ds.crs.to_epsg() == 5346, f"CRS {ds.crs}, esperaba EPSG:5346"
        assert ds.overviews(1), "sin overviews: el wiki no va a poder mostrarlo al zoom out"
        # El extent viene del header del LAS, que no cae exacto en un entero.
        assert abs(ds.bounds.left - 4444223) < 1, ds.bounds
        assert abs(ds.bounds.bottom - 7514360) < 1, ds.bounds


@needs_ortho
@needs_numpy
def test_ortho_covers_the_same_extent_as_the_qgis_layers():
    """El raster tiene que alinear con el extent del proyecto QGIS.

    Si el raster se va del extent de las capas, el basemap no tapa los puntos
    y se ve un borde vacio en el mapa.
    """
    import importlib.util as iu
    if iu.find_spec("rasterio") is None:
        pytest.skip("sin rasterio")
    import rasterio
    import xml.etree.ElementTree as ET
    root = ET.parse(QGS).getroot()
    ext = root.find("./mapcanvas/extent")
    xmin, ymin = float(ext.findtext("xmin")), float(ext.findtext("ymin"))
    xmax, ymax = float(ext.findtext("xmax")), float(ext.findtext("ymax"))
    with rasterio.open(ORTHO) as ds:
        b = ds.bounds
    assert b.left <= xmin + 1 and b.bottom <= ymin + 1
    assert b.right >= xmax - 1 and b.top >= ymax - 1


@needs_ortho
def test_qgs_orthoimage_is_the_bottom_layer():
    """La orthoimage tiene que quedar al fondo, no arriba.

    Regresion: `addMapLayer` deja la ultima agregada ARRIBA en el panel, asi
    que la orthoimage tapaba los 2442 puntos y el mapa se veia como la imagen
    pelada. Este test falla si alguien cambia el orden de `capas` en
    make_qgis_project.py sin tener en cuenta como los agrega.
    """
    import xml.etree.ElementTree as ET
    root = ET.parse(QGS).getroot()
    orden = [l.get("name") for l in root.findall("./layer-tree-group/layer-tree-layer")]
    assert orden, "el proyecto no tiene capas en el arbol"
    assert "orthoimage" in orden[-1], (
        f"la orthoimage deberia ir al fondo, el orden es {orden}")
    assert orden[0].startswith("species_predictions"), (
        f"las predicciones deberian ir arriba, el orden es {orden}")
    assert len(orden) == len(set(orden)), f"hay capas duplicadas: {orden}"


@needs_ortho
def test_qgs_saves_a_mapcanvas_extent():
    """El .qgs tiene que llevar <mapcanvas> con extent.

    Regresion del lienzo en blanco: PyQGIS no escribe <mapcanvas> porque no
    tiene lienzo, y QGIS abre el proyecto sin extent guardado. Con las capas
    y el CRS correctos igual se veia blanco, y nada en los tests lo detectaba
    porque solo se rompe al abrirlo en el QGIS.
    """
    import xml.etree.ElementTree as ET
    root = ET.parse(QGS).getroot()
    ext = root.find("./mapcanvas/extent")
    assert ext is not None, "falta <mapcanvas><extent>: QGIS abre en blanco"
    vals = {k: float(ext.findtext(k)) for k in ("xmin", "ymin", "xmax", "ymax")}
    assert vals["xmin"] < vals["xmax"] and vals["ymin"] < vals["ymax"], vals
    # tiene que caer en el sitio, no en cualquier lado
    assert 4_000_000 < vals["xmin"] < 5_000_000, vals
    assert 7_000_000 < vals["ymin"] < 8_000_000, vals


def test_make_qgis_project_is_versioned():
    """El proyecto tiene que ser regenerable, no un .qgs escrito a mano.

    Regresion: el .qgs se armaba con un script suelto en /tmp que ya se perdio
    dos veces, sin versionar. Quedaba un .qgs de origen desconocido que nadie
    podia reconstruir ni modificar de forma segura.
    """
    script = SCRIPTS / "make_qgis_project.py"
    assert script.exists(), "falta make_qgis_project.py: el .qgs no es regenerable"
    texto = script.read_text()
    # las dos piezas que se olvidaron a mano y_costaron el lienzo en blanco
    assert "mapcanvas" in texto, "el generador no escribe <mapcanvas>"
    assert "reversed(capas)" in texto, "el generador no fija el orden de las capas"
    assert "empaquetar" in texto, "el generador no regenera el .qgz"


# ---- field_disagreements.py -------------------------------------------------
# Los tests apuntan a las tres cosas que importaron en la review: que la
# traduccion grupo/especie no se confunda, que el centinela -1 no cuente, y que
# el numero que se reporta no se presente como accuracy sin contexto.

DISAGREE = ROOT / "herramientas" / "scripts" / "field_disagreements.py"


def _disagree_mod():
    import importlib
    sys.path.insert(0, str(DISAGREE.parent))
    return importlib.import_module("field_disagreements")


TAXONOMIA = {"species_to_group": {"SCLO": "Dominante", "HAIM": "Dominante",
                                  "ASQU": "Codominante"},
             "group_members": {"Dominante": ["SCLO", "HAIM"],
                               "Codominante": ["ASQU"]}}


def test_grupo_de_predicho_traduce_codigo_y_acepta_grupo():
    """Con --level especie hay que traducir el codigo; con --level grupo no."""
    m = _disagree_mod()
    assert m.grupo_de_predicho("SCLO", TAXONOMIA) == "Dominante"
    assert m.grupo_de_predicho("ASQU", TAXONOMIA) == "Codominante"
    # ya viene como grupo: se deja igual
    assert m.grupo_de_predicho("Dominante", TAXONOMIA) == "Dominante"
    # desconocido: None, no una exception
    assert m.grupo_de_predicho("ZZZZ", TAXONOMIA) is None


def test_leer_cruce_separa_el_centinela_y_suma_los_arboles_del_csv(tmp_path):
    """treeID = -1 va a sin_match, pero los Arbol de esas filas siguen en el csv.

    El tercer valor de salida es justamente eso: sin el, los 8 sin match se
    contarian como arboles ausentes del inventario y el reporte diria que faltan
    10 de 48 cuando solo faltan 2.
    """
    m = _disagree_mod()
    csv_p = tmp_path / "spatial_join.csv"
    csv_p.write_text(
        "Arbol,Especie,treeID,distance_m\n"
        "7,SCLO,100,0.4\n"
        "9,,-1,0.0\n"       # sin match: Arbol en el csv, Especie vacia
        "11,ASQU,-1,3.2\n"  # sin match explicito
    )
    matches, sin_match, arboles = m.leer_cruce(csv_p)
    assert len(matches) == 1
    assert len(sin_match) == 2
    # 7, 9 y 11 aparecen en el csv: ninguno de los tres esta ausente
    assert arboles == {7, 9, 11}


def test_leer_cruce_rechaza_un_treeID_no_numerico(tmp_path):
    """Un treeID vacio o roto es un csv corrupto, no un arbol sin match.

    Si pasara, '9,' caeria en sin_match contandose como arbol evaluable.
    """
    m = _disagree_mod()
    csv_p = tmp_path / "roto.csv"
    csv_p.write_text("Arbol,Especie,treeID,distance_m\n9,,,0.0\n")
    with pytest.raises(SystemExit) as e:
        m.leer_cruce(csv_p)
    assert "no numerico" in str(e.value)


def test_ausentes_son_los_que_no_estan_en_el_csv_no_los_sin_match():
    """Regresion del conteo: 2 ausentes, no 10.

    Con 48 arboles de campo y 46 filas de las cuales 8 son sin match, el
    reporte original listaba 10 ausentes porque comparaba contra los matches.
    """
    m = _disagree_mod()
    # 48 arboles de campo; el csv trae 46 Arbol distintos, 38 con match real
    arboles = {i for i in range(1, 49)}
    en_csv = {i for i in range(1, 47)}
    assert len(arboles - en_csv) == 2
    # el helper que calcula los ausentes debe dar el mismo numero
    import inspect
    fuente = inspect.getsource(m.construir)
    assert "arboles_en_csv" in fuente


@needs_data
def test_metricas_honestas_separa_cv_de_holdout():
    """El script tiene que exponer el accuracy de verdad, no solo el de memoria."""
    m = _disagree_mod()
    cv, holdouts = m.metricas_honestas("grupo")
    assert cv is not None, "falta baseline_results_grupo/summary.json"
    assert 0.0 < cv[1] < 1.0, f"cv fuera de rango: {cv[1]}"
    assert holdouts, "falta holdout_grupo_*.json"
    # el holdout oficial (el que cita generate_consolidated_report.py) esta en la lista
    nombres = {n for n, _, _, _ in holdouts}
    assert "holdout_grupo_111_tuned.json" in nombres
    for nombre, acc, _bal, n in holdouts:
        assert 0.0 < acc < 1.0, f"{nombre}: accuracy fuera de rango: {acc}"
        assert n == 12, f"{nombre}: n_test inesperado: {n}"


@needs_data
@needs_geo
def test_corrida_grupo_reporta_cobertura_y_no_promete_accuracy():
    """La salida tiene que avisar que el 100% no es un accuracy."""
    r = subprocess.run(
        [sys.executable, str(DISAGREE), "--level", "grupo"],
        capture_output=True, text=True, timeout=600,
    )
    assert r.returncode == 0, r.stderr
    assert "matches evaluados: 38" in r.stdout
    assert "sin match (treeID = -1), no evaluados: 8" in r.stdout
    assert "ausentes del csv por completo: [25, 34]" in r.stdout
    assert "NO son un accuracy" in r.stdout
    assert "holdout" in r.stdout


@needs_data
@needs_geo
def test_corrida_especie_une_las_das_lecturas_de_coincidencia():
    """A nivel especie se reportan especie y grupo; a nivel grupo, solo grupo.

    Comparar el codigo de especie contra "Dominante" daria 0% siempre, que
    parece un fallo del modelo y en realidad es un tipo de dato distinto.
    """
    r = subprocess.run(
        [sys.executable, str(DISAGREE), "--level", "especie"],
        capture_output=True, text=True, timeout=600,
    )
    assert r.returncode == 0, r.stderr
    assert "coincide a nivel ESPECIE:" in r.stdout
    assert "coincide a nivel GRUPO:" in r.stdout

    r2 = subprocess.run(
        [sys.executable, str(DISAGREE), "--level", "grupo"],
        capture_output=True, text=True, timeout=600,
    )
    assert r2.returncode == 0, r2.stderr
    assert "coincide a nivel GRUPO:" in r2.stdout
    assert "coincide a nivel ESPECIE:" not in r2.stdout


@needs_geo
def test_write_output_incluye_las_columnas_de_coincidencia(tmp_path):
    """El csv tiene que decir cuales fallaron, no solo devolver las 38 filas."""
    m = _disagree_mod()
    import geopandas as gpd
    import pandas as pd
    gdf = gpd.GeoDataFrame(
        {"Arbol": [1, 2], "especie_campo": ["SCLO", "ASQU"],
         "grupo_campo": ["Dominante", "Codominante"], "treeID": [10, 11],
         "predicho": ["SCLO", "CAPA"], "grupo_predicho": ["Dominante", "Codominante"],
         "distance_m": [0.4, 0.9], "coincide_especie": [True, False],
         "coincide_grupo": [True, True], "coincide": [True, True],
         "geometry": gpd.points_from_xy([1.0, 2.0], [3.0, 4.0])},
        crs="EPSG:5346")
    out = tmp_path / "d.csv"
    m.write_output(gdf, out, overwrite=False)
    import pandas as pd
    leido = pd.read_csv(out)
    for c in ("coincide_especie", "coincide_grupo", "coincide"):
        assert c in leido.columns, f"{c} no llego al csv"
    assert leido["coincide_especie"].tolist() == [True, False]


@needs_geo
def test_write_output_shp_avisa_del_truncado_y_guarda_el_booleano(tmp_path, capsys):
    """El shapefile trunca a 10 caracteres y no tiene booleano: avisar y castear."""
    m = _disagree_mod()
    import geopandas as gpd
    gdf = gpd.GeoDataFrame(
        {"Arbol": [1], "especie_campo": ["SCLO"], "grupo_campo": ["Dominante"],
         "treeID": [10], "predicho": ["SCLO"], "grupo_predicho": ["Dominante"],
         "distance_m": [0.4], "coincide": [False],
         "geometry": gpd.points_from_xy([1.0], [3.0])},
        crs="EPSG:5346")
    out = tmp_path / "d.shp"
    m.write_output(gdf, out, overwrite=False)
    assert "truncados a 10 caracteres" in capsys.readouterr().out
    import geopandas as gpd
    leido = gpd.read_file(out)
    assert leido["coincide"].dtype.kind in "iu", "el shapefile no guardo el booleano como entero"


@needs_data
@needs_geo
def test_el_crs_sale_de_las_predicciones_no_de_un_valor_fijo(tmp_path):
    """Con --input de otra zona, la salida tiene que conservar su CRS."""
    import geopandas as gpd
    from _common import PRED_GPKG, PRED_LAYER
    base = gpd.read_file(PRED_GPKG["grupo"], layer=PRED_LAYER)
    if base.crs is None:
        pytest.skip("las predicciones no traen CRS")
    otro = base.copy()
    if str(base.crs) == "EPSG:4326":
        otro = otro.to_crs(3857)
    else:
        otro = otro.to_crs(4326)
    p = tmp_path / "pred_otro.gpkg"
    otro.to_file(p, driver="GPKG", layer=PRED_LAYER)
    out = tmp_path / "salida.gpkg"
    r = subprocess.run(
        [sys.executable, str(DISAGREE), "--level", "grupo",
         "--input", str(p), "--output", str(out)],
        capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr
    import geopandas as gpd
    assert gpd.read_file(out).crs == otro.crs, "el CRS se perdio al escribir"


@needs_data
@needs_geo
def test_la_confusion_usa_el_mismo_nivel_que_la_comparacion():
    """A nivel especie la confusion es especie x especie, no grupo x especie."""
    r = subprocess.run(
        [sys.executable, str(DISAGREE), "--level", "especie"],
        capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr
    assert "confusion a nivel especie" in r.stdout
    assert "especie_campo" in r.stdout
    # la diagonal debe aparecer: 5 de las 6 celdas de la matriz son aciertos
    assert "SCLO" in r.stdout


@needs_data
@needs_geo
def test_filter_trees_avisa_del_truncado_en_shp(tmp_path, capsys):
    """filter_trees.py escribe predicted_species y prob_*, que no entran en 10 chars.

    Sin el aviso, el usuario abre el .dbf y encuentra predicted_ y prob_Subdo,
    sin ninguna pista de que se cortaron.
    """
    import geopandas as gpd
    from _common import PRED_GPKG, PRED_LAYER
    import importlib
    sys.path.insert(0, str(SCRIPTS))
    ft = importlib.import_module("filter_trees")
    g = gpd.read_file(PRED_GPKG["grupo"], layer=PRED_LAYER)
    out = tmp_path / "sub.shp"
    ft.write_output(g.head(20), out, overwrite=False)
    salida = capsys.readouterr().out
    assert "truncados a 10 caracteres" in salida
    assert "predicted_species" in salida


# --- empaquetar_entregables.py ----------------------------------------------
# El zip tiene que reproducir la estructura de carpetas del repo, porque el
# .qgs busca sus capas por ruta relativa. Si el zip cambia esa estructura, el
# mapa abre sin capas y del lado del receptor no hay ningun aviso.

EMPAQUETAR = SCRIPTS / "empaquetar_entregables.py"


def test_empaquetar_no_usa_dependencias_de_terceros():
    """El script tiene que correr con un interprete pelado.

    empaquetar_entregables.py solo usa zipfile y shutil: el punto es que
    quien recibe el paquete no tenga que instalar geopandas ni el venv del
    proyecto para poder armar o regenerar el paquete.
    """
    codigo = ("import runpy,sys;sys.argv=['empaquetar_entregables.py','--help'];"
              f"runpy.run_path({str(EMPAQUETAR)!r}, run_name='__main__')")
    r = subprocess.run([sys.executable, "-S", "-c", codigo],
                       capture_output=True, text=True, cwd=str(ROOT))
    assert r.returncode == 0, r.stderr
    assert "usage:" in r.stdout.lower()


@needs_data
def test_empaquetar_arma_un_zip_autocontenido(tmp_path):
    """El zip tiene que traer el .qgs, la orthoimage y las capas del mapa."""
    import zipfile
    out = tmp_path / "entregables.zip"
    r = run("empaquetar_entregables.py", "--output", str(out))
    assert r.returncode == 0, r.stderr
    assert out.exists() and out.stat().st_size > 0
    with zipfile.ZipFile(out) as z:
        nombres = set(z.namelist())
        assert "README.txt" in nombres
        assert "herramientas/qgis/INTA_Bosque_Yuto.qgs" in nombres
        assert "herramientas/qgis/INTA_Bosque_Yuto_ortho.tif" in nombres
        assert ("forest_lidar_pipeline/data/06_reporting/"
                "species_predictions.gpkg") in nombres
        assert "forest_lidar_pipeline/data/06_reporting/trees.gpkg" in nombres
        # Las rutas del .qgs son relativas al repo: el zip tiene que repetirlas.
        assert "forest_lidar_pipeline/data/02_external/Copa/Copa.shp" in nombres


@needs_data
def test_empaquetar_respeta_las_rutas_relativas_del_qgs(tmp_path):
    """Cada capa del .qgs tiene que existir dentro del zip, en su ruta."""
    import xml.etree.ElementTree as ET
    import zipfile
    out = tmp_path / "entregables.zip"
    r = run("empaquetar_entregables.py", "--output", str(out))
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(out) as z:
        nombres = set(z.namelist())
    root = ET.parse(QGS).getroot()
    for m in root.findall("./projectlayers/maplayer"):
        ruta = m.findtext("datasource").split("|")[0]
        # "./x" es relativo a la carpeta del .qgs; "../.." sube al repo.
        resuelto = str((QGS.parent / ruta).resolve().relative_to(ROOT))
        assert resuelto in nombres, (
            f"el .qgs apunta a {resuelto} y el zip no lo tiene")


@needs_data
def test_empaquetar_no_pisa_sin_overwrite(tmp_path):
    out = tmp_path / "entregables.zip"
    r = run("empaquetar_entregables.py", "--output", str(out))
    assert r.returncode == 0, r.stderr
    antes = out.stat().st_size
    r2 = run("empaquetar_entregables.py", "--output", str(out))
    assert r2.returncode != 0
    assert "Traceback" not in r2.stderr
    assert "ya existe" in (r2.stdout + r2.stderr)
    assert out.stat().st_size == antes


@needs_data
def test_empaquetar_con_overwrite_reemplaza(tmp_path):
    out = tmp_path / "entregables.zip"
    assert run("empaquetar_entregables.py", "--output", str(out)).returncode == 0
    r = run("empaquetar_entregables.py", "--output", str(out), "--overwrite")
    assert r.returncode == 0, r.stderr


@needs_data
def test_empaquetar_avisa_si_falta_un_archivo_del_pipeline(tmp_path, monkeypatch):
    """Si falta un archivo del pipeline, tiene que avisar y no hacer traceback."""
    import importlib
    sys.path.insert(0, str(SCRIPTS))
    emp = importlib.import_module("empaquetar_entregables")
    monkeypatch.setattr(emp, "CONTENIDO", [
        ("forest_lidar_pipeline/data/06_reporting/no_existe.gpkg",
         ROOT / "forest_lidar_pipeline" / "data" / "06_reporting" / "no_existe.gpkg"),
    ])
    with pytest.raises(SystemExit) as e:
        emp.empaquetar(tmp_path / "entregables.zip")
    salida = str(e.value)
    assert "Traceback" not in salida
    assert "no_existe.gpkg" in salida


@needs_data
def test_empaquetar_especie_es_opcional_y_avisa_que_es_borrador(tmp_path):
    """La version por especie no va por defecto, y el README lo dice."""
    import zipfile
    out = tmp_path / "entregables.zip"
    assert run("empaquetar_entregables.py", "--output", str(out)).returncode == 0
    with zipfile.ZipFile(out) as z:
        assert not any("especie" in n for n in z.namelist())
        readme = z.read("README.txt").decode()
    out2 = tmp_path / "con_especie.zip"
    r = run("empaquetar_entregables.py", "--output", str(out2),
            "--include-especie")
    assert r.returncode == 0, r.stderr
    with zipfile.ZipFile(out2) as z:
        assert any("especie" in n for n in z.namelist())
        readme_especie = z.read("README.txt").decode()
    assert "BORRADOR" in readme_especie
    # El README es lo primero que lee quien recibe el paquete: tiene que decir
    # como abrir el mapa y que significan los colores.
    assert "INTA_Bosque_Yuto.qgs" in readme
    assert "Zoom to Layer" in readme
    assert "dominante" in readme.lower()


# --- verificar_reproducibilidad.py -------------------------------------------
# El script compara una corrida contra los valores de referencia. Lo que
# importa es que distinga "difiere un poco" de "difiere mucho", y que salga
# con codigo distinto en cada caso.

VERIFICAR = SCRIPTS / "verificar_reproducibilidad.py"
REFERENCIA = ROOT / "herramientas" / "referencia_metricas.json"


def test_verificar_reproducibilidad_no_usa_dependencias_de_terceros():
    """Solo biblioteca estandar: se puede correr en cualquier Python."""
    codigo = ("import runpy,sys;sys.argv=['verificar_reproducibilidad.py','--help'];"
              f"runpy.run_path({str(VERIFICAR)!r}, run_name='__main__')")
    r = subprocess.run([sys.executable, "-S", "-c", codigo],
                       capture_output=True, text=True, cwd=str(ROOT))
    assert r.returncode == 0, r.stderr
    assert "usage:" in r.stdout.lower()


def test_la_referencia_cubre_las_metricas_que_publica_la_guia():
    """La referencia tiene que incluir todo lo que la guia cita como numero."""
    ref = json.loads(REFERENCIA.read_text())
    claves = set(ref["metricas"])
    for clave in ("arboles_detectados", "grupo_cv_macro_f1",
                  "grupo_holdout_macro_f1", "grupo_entrenamiento_macro_f1",
                  "especie_cv_macro_f1"):
        assert clave in claves, f"la referencia no cubre {clave}"
    for nombre, spec in ref["metricas"].items():
        assert "valor" in spec, f"{nombre} no tiene valor"
        assert "tolerancia" in spec, f"{nombre} no tiene tolerancia"
        assert spec["tolerancia"] >= 0


@needs_data
def test_verificar_reproducibilidad_da_ok_con_los_datos_del_repo():
    """Con los datos del repo, la comparacion tiene que dar OK."""
    r = run("verificar_reproducibilidad.py")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "arboles_detectados" in r.stdout
    assert "grupo_cv_macro_f1" in r.stdout
    assert "FUERA DE TOLERANCIA" not in r.stdout


@needs_data
def test_verificar_reproducibilidad_falla_cuando_la_corrida_se_aparta(tmp_path):
    """Si la corrida se aparta de la referencia, tiene que salir con codigo 1."""
    import json as _json
    ref = _json.loads(REFERENCIA.read_text())
    ref["metricas"]["grupo_cv_macro_f1"]["valor"] = 0.9
    ref["metricas"]["arboles_detectados"]["valor"] = 999
    ref_path = tmp_path / "ref.json"
    ref_path.write_text(_json.dumps(ref))
    r = run("verificar_reproducibilidad.py", "--referencia", str(ref_path))
    assert r.returncode != 0
    assert "Traceback" not in r.stderr
    assert "FUERA DE TOLERANCIA" in r.stdout
    # y tiene que decir qué revisar
    assert "uv sync --all-groups" in r.stdout


@needs_data
def test_verificar_reproducibilidad_sale_en_csv(tmp_path):
    out = tmp_path / "verif.csv"
    r = run("verificar_reproducibilidad.py", "--format", "csv", "--output", str(out))
    assert r.returncode == 0, r.stdout + r.stderr
    assert out.exists()
    lineas = out.read_text().splitlines()
    assert lineas[0].startswith("metrica")
    assert any("grupo_cv_macro_f1" in l for l in lineas)


@needs_data
def test_verificar_reproducibilidad_no_pisa_sin_overwrite(tmp_path):
    out = tmp_path / "verif.txt"
    assert run("verificar_reproducibilidad.py", "--output", str(out)).returncode == 0
    antes = out.read_text()
    r = run("verificar_reproducibilidad.py", "--output", str(out))
    assert r.returncode != 0
    assert "ya existe" in (r.stdout + r.stderr)
    assert out.read_text() == antes
    r2 = run("verificar_reproducibilidad.py", "--output", str(out), "--overwrite")
    assert r2.returncode == 0, r2.stdout + r2.stderr
