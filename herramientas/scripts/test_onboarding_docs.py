#!/usr/bin/env python3
"""Tests que mantienen la guia de onboarding al dia con el codigo y los datos.

La guia de onboarding (docs/onboarding.md) y la de capacitacion
(docs/capacitacion.md) citan comandos, rutas, imagenes, cifras y enlaces a
otras paginas. Todo eso puede quedar viejo sin que nadie se entere: un script
se renombra, una cifra cambia porque se reentreno el modelo, una imagen se
borra y la pagina queda con un icono roto.

Estos tests miran la guia contra la realidad del repo. Son la red de seguridad
que hace que "perfectamente preparado" sea una afirmacion verificable y no
una intencion.

    uv run --project herramientas pytest herramientas -q

Los que necesitan los resultados del pipeline se saltean si no estan.
"""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
SCRIPTS = ROOT / "herramientas" / "scripts"
QGIS_DIR = ROOT / "herramientas" / "qgis"
QGS = QGIS_DIR / "INTA_Bosque_Yuto.qgs"
REPORTING = ROOT / "forest_lidar_pipeline" / "data" / "06_reporting"
FEATURES = ROOT / "forest_lidar_pipeline" / "data" / "04_features"
PIPELINE = ROOT / "forest_lidar_pipeline"

ONBOARDING = DOCS / "onboarding.md"
CAPACITACION = DOCS / "capacitacion.md"
GUIA = [ONBOARDING, CAPACITACION]

needs_data = pytest.mark.skipif(
    not (REPORTING / "species_predictions.gpkg").exists(),
    reason="sin datos del pipeline (correr dvc repro primero)",
)

# Flags que son de uv y no de los scripts, asi que no se buscan en el codigo.
FLAGS_GLOBALES = {"--with", "--all-groups", "--project", "--no-project",
                  "--python", "--frozen"}

SCRIPT_CITADO = re.compile(r"herramientas/scripts/([A-Za-z0-9_]+\.py)")
BLOQUE_BASH = re.compile(r"```bash\n(.*?)```", re.S)
FLAG = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]+)")
PATH_EN_BACKTICKS = re.compile(r"`(herramientas/[^`]+)`")
IMAGEN = re.compile(r"\]\((assets/[^)]+)\)")
ENLACE_ANCLA = re.compile(r"\]\(([A-Za-z0-9_./-]*\.md)?#([^)]+)\)")
# Todo ](...) sea lo que sea: despues se filtra lo que ya cubre otro test.
ENLACE_PLANO = re.compile(r"\]\(([^)]+)\)")


def _texto(path):
    return path.read_text()


def _bloques(texto):
    return BLOQUE_BASH.findall(texto)


def _slug(titulo):
    """Como MyST arma el id de un encabezado.

    Minusculas, se borran los signos que no son letras, digitos, espacios ni
    guiones, y los espacios pasan a ser guiones. El guion largo del titulo se
    borra y deja dos guiones, que es lo que genera MyST.
    """
    t = titulo.strip().lower()
    t = re.sub(r"[^\w\s\-]", "", t, flags=re.UNICODE)
    return re.sub(r"\s", "-", t)


def _anchors(path):
    """Los ids que genera MyST para los encabezados de un documento."""
    ids = set()
    for linea in _texto(path).splitlines():
        m = re.match(r"^(#{1,3})\s+(.*)$", linea)
        if m:
            ids.add(_slug(re.sub(r"[`*]", "", m.group(2))))
    return ids


# --- lo que la guia cita tiene que existir ----------------------------------

@pytest.mark.parametrize("doc", GUIA, ids=lambda p: p.name)
def test_los_scripts_citados_existen(doc):
    """Un script que se renombra no puede quedar citado en la guia."""
    for nombre in set(SCRIPT_CITADO.findall(_texto(doc))):
        assert (SCRIPTS / nombre).exists(), (
            f"{doc.name} cita {nombre}, que no existe")


@pytest.mark.parametrize("doc", GUIA, ids=lambda p: p.name)
def test_los_flags_citados_existen_en_el_script(doc):
    """Cada --flag de un bloque tiene que existir en el script del bloque."""
    for bloque in _bloques(_texto(doc)):
        scripts = SCRIPT_CITADO.findall(bloque)
        if not scripts:
            continue
        fuentes = [(s, (SCRIPTS / s).read_text()) for s in scripts
                   if (SCRIPTS / s).exists()]
        assert fuentes, f"{doc.name} cita un script inexistente"
        for flag in set(FLAG.findall(bloque)) - FLAGS_GLOBALES:
            assert any(flag in fuente for _, fuente in fuentes), (
                f"{doc.name} usa {flag}, que no existe en "
                f"{', '.join(s for s, _ in fuentes)}")


@pytest.mark.parametrize("doc", GUIA, ids=lambda p: p.name)
def test_los_paths_de_herramientas_citados_existen(doc):
    """Las rutas a carpetas de herramientas tienen que estar en el repo."""
    for ruta in set(PATH_EN_BACKTICKS.findall(_texto(doc))):
        limpio = ruta.rstrip("/")
        assert (ROOT / limpio).exists(), (
            f"{doc.name} cita {ruta}, que no existe")


@pytest.mark.parametrize("doc", GUIA, ids=lambda p: p.name)
def test_las_imagenes_citadas_existen(doc):
    """Una imagen que se borra deja un icono roto en la wiki."""
    for asset in set(IMAGEN.findall(_texto(doc))):
        assert (DOCS / asset).exists(), (
            f"{doc.name} cita {asset}, que no existe")


@pytest.mark.parametrize("doc", GUIA, ids=lambda p: p.name)
def test_las_anclas_internas_resuelven(doc):
    """Todo enlace a un encabezado tiene que apuntar a uno que exista."""
    ids = _anchors(doc)
    for documento, ancla in ENLACE_ANCLA.findall(_texto(doc)):
        if documento:
            destino = DOCS / documento
            if not destino.exists():
                # puede ser un symlink, como herramientas.md -> ../herramientas/README.md
                destino = DOCS / (documento[:-3] + ".md")
            assert destino.exists(), f"{doc.name} enlaza a {documento}, que no existe"
            ids_destino = _anchors(destino)
        else:
            ids_destino = ids
        assert ancla in ids_destino, (
            f"{doc.name} enlaza a #{ancla}, que no es ningun encabezado")


@pytest.mark.parametrize("doc", GUIA, ids=lambda p: p.name)
def test_los_enlaces_a_paginas_existen(doc):
    """Un documento renombrado deja un enlace muerto que ningun otro test ve.

    ENLACE_ANCLA solo mira los que llevan #ancla y IMAGEN solo los de
    assets/: un enlace plano a otra pagina, como [](herramientas), no lo
    revisa nadie. MyST lo resuelve con o sin la extension .md.
    """
    for destino in set(ENLACE_PLANO.findall(_texto(doc))):
        if destino.startswith("#") or destino.startswith("assets/"):
            continue  # ya los cubren test_las_anclas_internas_resuelven e IMAGEN
        if "://" in destino or destino.startswith("mailto:"):
            continue
        # el fragmento (#ancla) ya lo valida test_las_anclas_internas_resuelven
        pagina = destino.split("#", 1)[0]
        archivo = DOCS / pagina
        if not archivo.exists():
            archivo = DOCS / (pagina if pagina.endswith(".md")
                              else pagina + ".md")
        assert archivo.exists(), f"{doc.name} enlaza a {destino}, que no existe"


# --- lo que la guia cuenta tiene que ser verdad ------------------------------

@needs_data
def test_los_numeros_de_la_guia_coinciden_con_los_datos():
    """Las cifras que la guia repite tienen que salir de los artefactos.

    Si se reentrena el modelo y cambia el numero de arboles o el
    desempeño, la guia tiene que enterarse.

    El control no es "la guia menciona 2.442" sino "todos los numeros de
    arboles que dice la guia son 2.442". Asi, cambiar uno solo de los dos
    lugares donde aparece hace fallar el test.
    """
    texto = _texto(ONBOARDING)
    reporte = json.loads(
        (REPORTING / "consolidated_report" / "consolidated_report.json").read_text())
    ref = json.loads((ROOT / "herramientas" / "referencia_metricas.json").read_text())

    # arboles detectados
    import sqlite3
    con = sqlite3.connect(REPORTING / "species_predictions.gpkg")
    n_arboles = con.execute("select count(*) from predictions").fetchone()[0]
    assert n_arboles == 2442, f"el gpkg tiene {n_arboles} arboles"

    for n in re.findall(r"2\.(\d{3}) árboles", texto):
        assert n == "442", f"la guia dice 2.{n} arboles, son {n_arboles}"
    for n in re.findall(r"(\d{3}) árboles clasificados", texto):
        assert n == "442", f"la guia dice {n} arboles, son {n_arboles}"

    # teselas y copas
    teselas = len(json.loads(
        (REPORTING / "site_summary_tiles.geojson").read_text())["features"])
    for n in re.findall(r"(\d+) teselas", texto):
        assert int(n) == teselas, f"la guia dice {n} teselas, hay {teselas}"

    import geopandas as gpd
    copas = len(gpd.read_file(
        ROOT / "forest_lidar_pipeline" / "data" / "02_external" / "Copa" / "Copa.shp"))
    for n in re.findall(r"(\d+) copas", texto):
        assert int(n) == copas, f"la guia dice {n} copas, hay {copas}"

    campo = len(gpd.read_file(
        ROOT / "forest_lidar_pipeline" / "data" / "02_external" / "Arboles" / "Arboles.shp"))
    for n in re.findall(r"(\d+) árboles del inventario", texto):
        assert int(n) == campo, f"la guia dice {n} arboles de campo, hay {campo}"

    # arboles de campo vinculados al lidar
    import csv
    filas = list(csv.DictReader((REPORTING / "spatial_join.csv").open()))
    vinculados = sum(1 for f in filas if int(f["treeID"]) >= 0)
    for a, b in re.findall(r"(\d+) de los (\d+) árboles", texto):
        assert (int(a), int(b)) == (vinculados, campo), (
            f"la guia dice {a} de {b}; son {vinculados} de {campo}")

    # valores de desempeño: cada 0,XXX de la guia tiene que ser uno conocido
    esperados = {
        "0,705": reporte["summary_grupo"]["best_macro_f1"],
        "0,580": reporte["holdout"]["grupo"]["macro_f1"],
        "0,972": reporte["train"]["macro_f1"],
        "0,544": reporte["summary_especie"]["best_macro_f1"],
        "0,567": reporte["models_grupo"]["pointnet"]["macro_f1"],
        "0,137": reporte["models_especie"]["pointnet_especie"]["macro_f1"],
    }
    for numero, valor in esperados.items():
        assert f"{valor:.3f}".replace(".", ",") == numero, (
            f"el dato de {numero} ahora es {valor:.3f}")
    # El borde evita que un numero dentro de coordenadas se lea como un
    # desempeño: en "7514370,4445029" hay un "0,444" que no es una metrica.
    # Los valores admitidos salen del archivo de referencias: el principal y,
    # cuando existe, el que da la corrida con los parametros por defecto.
    admitidos = set()
    for spec in ref["metricas"].values():
        # solo los scores: el conteo de arboles no es un F1
        if spec["valor"] >= 1:
            continue
        admitidos.add(f"{spec['valor']:.3f}".replace(".", ","))
        if "valor_si_parametros_por_defecto" in spec:
            admitidos.add(
                f"{spec['valor_si_parametros_por_defecto']:.3f}".replace(".", ","))
    for n in set(re.findall(r"(?<![\d,])0,(\d{3})(?![\d])", texto)):
        assert f"0,{n}" in admitidos, (
            f"la guia cita 0,{n}, que no es un numero de desempeño conocido. "
            f"Admitidos: {sorted(admitidos)}")


def test_la_guia_no_contradice_el_epsg():
    """EPSG:5346 es POSGAR 2007 faja 4, no faja 5.

    Regresion: el README raiz y el quickstart lo describian como Argentina 5.
    """
    assert "5346" in _texto(ONBOARDING)
    for doc in GUIA:
        texto = _texto(doc)
        assert "faja 5" not in texto and "Argentina 5" not in texto


def test_el_conteo_de_etapas_que_cita_la_guia_es_el_real():
    """Si la guia dice N etapas del pipeline, dvc.yaml tiene que tener N.

    El numero se compara contra el archivo, no contra un valor fijo: si se
    agrega o se saca una etapa, el texto de la guia hay que corregirlo y el
    test avisa. Las 8 etapas de la guia no se cuentan: son otra cosa.

    Se mira cualquier frase que hable del pipeline y nombre una cantidad de
    etapas o de pasos, asi se cubren las dos formas de decirlo ("las 57
    etapas del pipeline" y "una receta con 57 etapas"). Antes solo se buscaba
    la primera, y un "59 pasos" quedaba sin verificar.
    """
    texto = _texto(ONBOARDING)
    dvc = (PIPELINE / "dvc.yaml").read_text()
    reales = len(re.findall(r"^  ([a-z_0-9]+):", dvc, re.M))

    citados = set()
    for frase in re.split(r"[.!?]\s+|\n", texto):
        if "pipeline" not in frase and "receta" not in frase:
            continue
        citados |= {int(n) for n in re.findall(r"(\d+) (?:etapas|pasos)", frase)}

    assert citados, "la guia no dice cuantas etapas tiene el pipeline"
    for n in citados:
        assert n == reales, (
            f"la guia dice {n} etapas/pasos del pipeline y dvc.yaml "
            f"tiene {reales}")


def test_la_guia_tiene_las_ocho_etapas():
    """La guia promete 8 etapas: tienen que estar las ocho."""
    texto = _texto(ONBOARDING)
    etapas = re.findall(r"^## Etapa (\d+)", texto, re.M)
    assert etapas == [str(i) for i in range(1, 9)], f"encontradas: {etapas}"
    assert "8 etapas" in texto


# --- la guia y el proyecto QGIS tienen que contar lo mismo -------------------

def test_el_qgs_tiene_las_cinco_capas_que_describe_la_guia():
    """Si el proyecto QGIS cambia de capas, la guia tiene que cambiar con el."""
    import xml.etree.ElementTree as ET
    root = ET.parse(QGS).getroot()
    capas = [l.get("name") for l in root.findall("./layer-tree-group/layer-tree-layer")]
    assert len(capas) == 5, f"el proyecto tiene {len(capas)} capas: {capas}"
    texto = _texto(ONBOARDING)
    for nombre in ("species_predictions", "trees", "tiles", "copas", "orthoimage"):
        # el .qgs llama a las capas con su nombre corto y una aclaracion
        assert any(c.startswith(nombre) for c in capas), (
            f"el .qgs no tiene la capa {nombre}: {capas}")
        assert nombre in texto, f"la guia no menciona la capa {nombre}"


def test_la_guia_aclara_el_orden_de_las_capas():
    """El orden de las capas importa: la orthoimage tiene que ir al fondo.

    Si en algun momento se agrega una capa al proyecto, la guia tiene que
    decir en que posicion quedo.
    """
    import xml.etree.ElementTree as ET
    root = ET.parse(QGS).getroot()
    capas = [l.get("name") for l in root.findall("./layer-tree-group/layer-tree-layer")]
    assert "orthoimage" in capas[-1], (
        f"la orthoimage deberia ir al fondo, el orden es {capas}")
    texto = _texto(ONBOARDING)
    assert "5 capas" in texto


# --- las dos guias tienen que estar conectadas ------------------------------

def test_las_guias_se_enlazan_entre_si():
    """El onboarding lleva a la capacitacion y al reves."""
    assert "capacitacion.md" in _texto(ONBOARDING)
    assert "onboarding.md" in _texto(CAPACITACION)


def test_la_capacitacion_usa_anchos_de_etapa_que_existen():
    """La agenda del facilitador depende de las etapas del onboarding."""
    ids = _anchors(ONBOARDING)
    for _, ancla in ENLACE_ANCLA.findall(_texto(CAPACITACION)):
        if ancla.startswith("etapa-"):
            assert ancla in ids, f"la agenda enlaza a #{ancla}, que no existe"


def test_la_capacitacion_dice_el_zip_que_armar_el_script_real():
    """El material que se menciona tiene que existir de verdad."""
    assert (ROOT / "herramientas" / "scripts" / "empaquetar_entregables.py").exists()
    assert (ROOT / "herramientas" / "README_entregables.md").exists()
    assert "empaquetar_entregables.py" in _texto(CAPACITACION)


def test_la_nota_del_taller_coincide_con_la_agenda():
    """La nota del onboarding promete lo mismo que la agenda del facilitador.

    La nota avisa, al principio de la guia, que el taller cubre unas
    etapas y no otras por falta de tiempo. Esa promesa sale de la
    agenda de la capacitacion: si la agenda cambia, la nota queda
    mintiendo en silencio. Este test la ata al texto real.
    """
    notas = [l for l in _texto(ONBOARDING).splitlines()
             if "taller en vivo" in l]
    assert len(notas) == 1, "la nota del taller en vivo falta o esta repetida"
    nota = notas[0]
    texto_cap = _texto(CAPACITACION)
    lineas = texto_cap.splitlines()

    # Solo la seccion de la agenda: las otras tablas de la pagina
    # (seguimiento, errores) tambien enlazan etapas y no son la sesion.
    inicio = next((i for i, l in enumerate(lineas)
                   if l.startswith("## La agenda")), None)
    assert inicio is not None, (
        "la capacitacion ya no tiene la seccion de la agenda")
    fin = next((i for i, l in enumerate(lineas[inicio + 1:], inicio + 1)
                if l.startswith("## ")), None)
    assert fin is not None, "la agenda no tiene ninguna seccion despues"
    agenda = lineas[inicio:fin]

    # Las dos partes dicen la misma duracion de la sesion.
    dur = re.search(r"dura (\d+) minutos", nota)
    assert dur, "la nota no dice la duracion de la sesion"
    assert f"{dur.group(1)} minutos" in texto_cap, (
        f"la capacitacion no habla de {dur.group(1)} minutos")

    # La nota menciona cada etapa exactamente una vez: primero las que
    # cubre, y despues de "no entran" las que se salvan por tiempo. La
    # lista, no el set: un set esconderia una etapa repetida o dicha de
    # los dos lados del "no entran".
    antes, separador, despues = nota.partition("no entran")
    assert separador, "la nota no dice que etapas quedan fuera"
    mencion_antes = [int(n) for n in re.findall(r"Etapa (\d+)", antes)]
    mencion_despues = [int(n) for n in re.findall(r"Etapa (\d+)", despues)]
    assert sorted(mencion_antes + mencion_despues) == list(range(1, 9)), (
        f"antes={mencion_antes} despues={mencion_despues}")
    cubiertas = set(mencion_antes)
    fuera = set(mencion_despues)

    # La agenda solo puede llevar etapas que la nota dice que entran.
    for fila in agenda:
        if fila.startswith("| ") and "Etapa" in fila:
            for n in re.findall(r"Etapa (\d+)", fila):
                assert int(n) in cubiertas, (
                    f"la agenda lleva la Etapa {n} y la nota dice que no entra")

    # Lo que la agenda descarta explicitamente, la nota tambien.
    descarte = [l for l in lineas if "NO va a la sesión" in l]
    assert len(descarte) == 1, "la capacitacion no dice que no va a la sesion"
    for n in re.findall(r"Etapa (\d+)", descarte[0]):
        assert int(n) in fuera, (
            f"la capacitacion descarta la Etapa {n} y la nota dice que entra")

    # El cierre de la agenda es el plan de muestreo que promete la nota.
    assert "cierre" in nota and "plan de muestreo" in nota
    assert "plan de muestreo" in texto_cap

    # Las franjas de la agenda son contiguas y llegan hasta la duracion.
    rangos = [(int(a), int(b)) for a, b in
              re.findall(r"^\| (\d+)–(\d+) \|", "\n".join(agenda), re.M)]
    assert rangos, "la agenda no tiene franjas de minutos"
    assert rangos[0][0] == 0 and rangos[-1][1] == int(dur.group(1)), (
        f"las franjas van de {rangos[0][0]} a {rangos[-1][1]}, "
        f"la nota dice {dur.group(1)} minutos")
    assert all(b == c for (_, b), (c, _) in zip(rangos, rangos[1:])), (
        f"las franjas no son contiguas: {rangos}")


def test_la_guia_cita_los_mismos_numeros_que_la_referencia():
    """La guia y el archivo de referencia no pueden contradecirse.

    La referencia es el contrato de reproducibilidad: es contra ese archivo
    que se compara una corrida hecha en otra maquina. Si la guia y la
    referencia dijeran numeros distintos, uno de los dos estaria mintiendo.
    """
    ref = json.loads((ROOT / "herramientas" / "referencia_metricas.json").read_text())
    texto = _texto(ONBOARDING)
    esperado = {
        "grupo_cv_macro_f1": "0,705",
        "grupo_holdout_macro_f1": "0,580",
        "grupo_entrenamiento_macro_f1": "0,972",
        "especie_cv_macro_f1": "0,544",
    }
    for clave, numero in esperado.items():
        valor = ref["metricas"][clave]["valor"]
        assert f"{valor:.3f}".replace(".", ",") == numero, (
            f"la referencia dice {valor:.3f} para {clave}, la guia dice {numero}")
        assert numero in texto, f"la guia no menciona {numero}"
    # los arboles tambien tienen que coincidir
    arboles = ref["metricas"]["arboles_detectados"]["valor"]
    assert f"{arboles:,}".replace(",", ".") in texto


def test_la_guia_explica_la_tolerancia():
    """Si la guia dice que los numeros pueden moverse, tiene que decir cuanto."""
    texto = _texto(ONBOARDING)
    assert "tolerancia" in texto.lower()
    assert "referencia_metricas.json" in texto
    assert "verificar_reproducibilidad.py" in texto


def test_el_readme_del_paquete_no_pide_cosas_que_no_existen():
    """El README va dentro del zip: sus links tienen que resolver."""
    readme = (ROOT / "herramientas" / "README_entregables.md").read_text()
    for nombre in set(re.findall(r"`([A-Za-z0-9_./-]+\.(?:gpkg|qgs|tif|csv|json|md|yaml))`", readme)):
        # pueden ser rutas relativas dentro del zip: se buscan en el repo
        if nombre.startswith("herramientas/"):
            assert (ROOT / nombre).exists(), f"el README cita {nombre}, que no existe"
    assert "INTA_Bosque_Yuto.qgs" in readme
    assert "Zoom to Layer" in readme
