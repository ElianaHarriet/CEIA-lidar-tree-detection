#!/usr/bin/env python3
"""Generar las capturas del mapa QGIS que usa la wiki.

La guia de onboarding (docs/onboarding.md) le pide a una persona sin
conocimientos tecnicos que abra el proyecto QGIS y que sepa lo que tiene que
ver. Sin una imagen, el lector no tiene contra que comparar lo que ve en
pantalla y no puede distinguir "me cargo" de "asi se ve".

Este script renderiza el proyecto QGIS de Bosque Yuto con PyQGIS y escribe
tres imagenes en docs/assets/:

  * mapa_qgis_general.png    el predio completo con las 5 capas
  * mapa_qgis_detalle.png    un recorte con zoom, para ver copas individuales
  * ficha_arbol_esquema.png  como se ve la ficha de un arbol (con datos reales)

Hace falta PyQGIS, que no viene con el venv del proyecto. En macOS se corre con
el interprete de QGIS:

    A=/Applications/QGIS.app
    PYTHONHOME=$A/Contents/Frameworks \\
    PYTHONPATH=$A/Contents/Resources/python3.12/site-packages \\
    DYLD_LIBRARY_PATH=$A/Contents/Frameworks \\
    DYLD_FRAMEWORK_PATH=$A/Contents/Frameworks \\
    QGIS_PREFIX_PATH=$A \\
    PROJ_LIB=$A/Contents/Frameworks/proj \\
    GDAL_DATA=$A/Contents/Frameworks/gdal \\
    QT_PLUGIN_PATH=$A/Contents/PlugIns \\
    $A/Contents/MacOS/python3.12 \\
        herramientas/scripts/render_qgis_snapshots.py

En Linux suele bastar:

    python3 herramientas/scripts/render_qgis_snapshots.py

Dice "que no encuentro PyQGIS" si falta, sin traceback.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import REPO_ROOT, TARGET_EPSG, RPT, PRED_GPKG, PRED_LAYER  # noqa: E402

QGIS_DIR = REPO_ROOT / "herramientas" / "qgis"
DEFAULT_PROJECT = QGIS_DIR / "INTA_Bosque_Yuto.qgs"
DEFAULT_OUT_DIR = REPO_ROOT / "docs" / "assets"

# Tamano de las capturas. La ortoimage de fondo es de 811x681 px para todo el
# predio, o sea 1 metro por pixel: renderizar la vista general mas ancha que
# eso solo agranda el archivo sin agregar detalle. El recorte si se renderiza
# mas grande, porque ahi los arboles individuales son el contenido y los
# vectores se dibujan a la resolucion de salida.
ANCHO_GENERAL, ALTO_GENERAL = 1100, 860
ANCHO_DETALLE, ALTO_DETALLE = 1300, 1010


def _extent_del_proyecto(path):
    """Lee el <mapcanvas><extent> del .qgs sin necesidad de PyQGIS.

    El .qgs lo escribe make_qgis_project.py con el extent ya guardado, que es
    lo que hace que QGIS abra el proyecto con el lienzo encuadrado. Leerlo del
    XML es preferible a calcularlo de las capas: asi la captura muestra
    exactamente el encuadre que ve el usuario al abrir el proyecto.
    """
    import xml.etree.ElementTree as ET
    root = ET.parse(path).getroot()
    ext = root.find("./mapcanvas/extent")
    if ext is None:
        sys.exit("error: el .qgs no tiene <mapcanvas><extent>: "
                 "regeneralo con make_qgis_project.py")
    vals = {k: float(ext.findtext(k)) for k in ("xmin", "ymin", "xmax", "ymax")}
    if vals["xmin"] >= vals["xmax"] or vals["ymin"] >= vals["ymax"]:
        sys.exit(f"error: extent invalido en el .qgs: {vals}")
    return vals


def _extent_de_capas(proyecto):
    """Extent combined de las capas vectoriales, para elegir el recorte."""
    ext = None
    for lyr in proyecto.mapLayers().values():
        if not hasattr(lyr, "extent"):
            continue
        e = lyr.extent()
        if e.isEmpty():
            continue
        if ext is None:
            ext = e
        else:
            ext.combineExtentWith(e)
    return ext


def render_mapa(proyecto, extent, salida, ancho, alto):
    """Renderiza el proyecto con PyQGIS y guarda la imagen.

    El orden de las capas sale del arbol del proyecto, no de mapLayers(): en el
    arbol esta el orden que ve el usuario (species_predictions arriba,
    orthoimage al fondo). Si se usara el orden del diccionario, la orthoimage
    taparia los 2442 puntos de clasificacion y la captura saldria sin arboles.

    Se guarda en JPEG y no en PNG porque el fondo es una ortofoto: en PNG la
    misma imagen pesa 1,5 MB y en JPEG 250 KB, sin diferencia visible a este
    zoom. Los mapas sinteticos del wiki (CHM, matrices) si son PNG.
    """
    from qgis.core import (QgsApplication, QgsMapSettings, QgsMapRendererParallelJob,
                           QgsRectangle)
    from qgis.PyQt.QtCore import QSize, QBuffer, QByteArray
    from qgis.PyQt.QtGui import QColor

    capas = [n.layer() for n in proyecto.layerTreeRoot().findLayers()]
    capas = [c for c in capas if c is not None and c.isValid()]
    if not capas:
        sys.exit("error: el proyecto no tiene capas validas. "
                 "Falta correr el pipeline (dvc repro) o la orthoimage.")

    ms = QgsMapSettings()
    ms.setLayers(capas)
    ms.setBackgroundColor(QColor("white"))
    ms.setOutputSize(QSize(ancho, alto))
    ms.setDestinationCrs(proyecto.crs())
    ms.setExtent(QgsRectangle(extent["xmin"], extent["ymin"],
                              extent["xmax"], extent["ymax"]))
    ms.setOutputDpi(96)

    job = QgsMapRendererParallelJob(ms)
    job.start()
    job.waitForFinished()
    imagen = job.renderedImage()
    if imagen.isNull():
        sys.exit("error: el render devolvio una imagen vacia")

    salida.parent.mkdir(parents=True, exist_ok=True)
    # El QByteArray tiene que vivir en una variable propia: si se pasa como
    # temporal al QBuffer, Python lo libera y el buffer queda apuntando a
    # memoria muerta (SIGBUS al leer).
    datos = QByteArray()
    buffer_ = QBuffer(datos)
    buffer_.open(QBuffer.WriteOnly)
    imagen.save(buffer_, "PNG")
    buffer_.close()
    _guardar_jpeg_optimizado(bytes(datos.data()), salida)
    return salida


def _guardar_jpeg_optimizado(datos_png, salida):
    """Guarda un PNG renderizado como JPEG chico.

    PIL no esta en el venv del proyecto, pero si viene con el interprete de
    QGIS. Si no estuviera, se cae al save de Qt, que deja un JPEG de calidad
    bastante peor.
    """
    try:
        import io
        from PIL import Image
    except ImportError:
        sys.exit("error: falta Pillow para escribir el JPEG. "
                 "Correlo con el interprete de QGIS, que ya lo trae.")
    with Image.open(io.BytesIO(bytes(datos_png))) as img:
        img.convert("RGB").save(salida, format="JPEG", quality=84,
                                optimize=True, progressive=True)


def _valor_legible(nombre, valor):
    """Formatea el valor como lo muestra QGIS en el panel de atributos.

    QGIS redondea las probabilidades segun la precision del campo. Sin ese
    redondeo la ficha muestra 0.1716427587804543, que a un lector que recien
    arranca le parece un numero ilegible.
    """
    if isinstance(valor, float):
        if nombre.startswith("prob_"):
            return f"{valor:.2f}"
        return f"{valor:.2f}"
    return str(valor)


def render_ficha(tree_id, salida):
    """Dibuja la ficha de atributos de un arbol, con los valores reales.

    No es una captura de pantalla: es un esquema con la misma disposicion que
    usa QGIS para mostrar los atributos, dibujado con matplotlib para que se
    lea bien en la wiki. Los valores salen del GeoPackage, no inventados.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from qgis.core import QgsApplication, QgsVectorLayer

    gpkg = PRED_GPKG["grupo"]
    if not gpkg.exists():
        sys.exit(f"error: no existe {gpkg}. Falta correr el pipeline (dvc repro).")
    lyr = QgsVectorLayer(f"{gpkg}|layername={PRED_LAYER}", "predictions", "ogr")
    if not lyr.isValid():
        sys.exit(f"error: no se pudo abrir {gpkg}")

    fila = None
    for f in lyr.getFeatures():
        if int(f["treeID"]) == int(tree_id):
            fila = f
            break
    if fila is None:
        sys.exit(f"error: no existe el arbol treeID={tree_id} en {gpkg.name}")

    campos = [f.name() for f in lyr.fields() if f.name() != "fid"]
    filas = [(f, fila[f]) for f in campos]

    # Estilo de tabla: fondo claro, encabezado oscuro, monoespaciado para los
    # nombres de campo, que en QGIS se leen como codigo.
    fig, ax = plt.subplots(figsize=(9.0, 4.6), dpi=170)
    fig.patch.set_facecolor("#f7f7f7")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.add_patch(plt.Rectangle((0.0, 0.80), 1.0, 0.20, color="#3b4a4a"))
    ax.text(0.025, 0.90, f"Arbol treeID = {tree_id}", color="white",
            fontsize=15, va="center", fontweight="bold", family="sans-serif")
    ax.text(0.975, 0.90, "species_predictions", color="#c9d6d6",
            fontsize=10, va="center", ha="right", family="sans-serif")

    n = len(filas)
    alto_fila = 0.62 / max(n, 1)
    for i, (nombre, valor) in enumerate(filas):
        y = 0.76 - i * alto_fila
        if i % 2 == 0:
            ax.add_patch(plt.Rectangle((0.0, y - alto_fila), 1.0, alto_fila,
                                       color="#ffffff"))
        ax.text(0.025, y - alto_fila / 2, nombre,
                color="#1a1a1a", fontsize=11, va="center", family="monospace")
        if nombre == "predicted_species":
            ax.text(0.975, y - alto_fila / 2, str(valor), color="#1a6b3c",
                    fontsize=11, va="center", ha="right", fontweight="bold")
        else:
            ax.text(0.975, y - alto_fila / 2, _valor_legible(nombre, valor),
                    color="#1a1a1a", fontsize=11, va="center", ha="right",
                    family="monospace")
        ax.plot([0.0, 1.0], [y - alto_fila, y - alto_fila], color="#dcdcdc", lw=0.8)

    ax.add_patch(plt.Rectangle((0.0, 0.05), 1.0, 0.71, fill=False,
                               edgecolor="#c8c8c8", lw=1.0))
    ax.text(0.0, 0.022, "Los valores son reales: salen del GeoPackage de "
            "predicciones del pipeline.",
            color="#5a5a5a", fontsize=9, va="center", family="sans-serif")

    salida.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(salida, facecolor=fig.get_facecolor())
    plt.close(fig)
    return salida


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", default=str(DEFAULT_PROJECT),
                    help="proyecto QGIS a renderizar")
    ap.add_argument("--output-dir", default=str(DEFAULT_OUT_DIR),
                    help="carpeta donde escribir los PNG")
    ap.add_argument("--tree-id", type=int, default=3,
                    help="arbol del que se dibuja la ficha")
    ap.add_argument("--solo", choices=["general", "detalle", "ficha"],
                    action="append",
                    help="renderizar solo una de las capturas (repetible)")
    args = ap.parse_args()

    try:
        from qgis.core import QgsApplication, QgsProject
    except ImportError:
        sys.exit("error: falta PyQGIS. Hay que correrlo con el interprete de QGIS; "
                 "el docstring de este script tiene la linea de comando completa.")

    proyecto_path = Path(args.project)
    if not proyecto_path.exists():
        sys.exit(f"error: no existe {proyecto_path}")
    out_dir = Path(args.output_dir)

    app = QgsApplication([], False)
    app.initQgis()
    try:
        proyecto = QgsProject.instance()
        if not proyecto.read(str(proyecto_path)):
            sys.exit(f"error: no se pudo leer {proyecto_path}")

        general_ext = _extent_del_proyecto(proyecto_path)
        capas_ext = _extent_de_capas(proyecto)
        # El recorte detalle se centra donde el relevamiento aereo midio las
        # copas: es la zona con dato de campo al lado del dato del laser, la
        # que mejor muestra de que se trata la guia.
        detalle = general_ext
        if capas_ext is not None and not capas_ext.isEmpty():
            ancho_det = (general_ext["xmax"] - general_ext["xmin"]) * 0.42
            alto_det = (general_ext["ymax"] - general_ext["ymin"]) * 0.42
            cx = (capas_ext.xMinimum() + capas_ext.xMaximum()) / 2
            cy = (capas_ext.yMinimum() + capas_ext.yMaximum()) / 2
            detalle = {
                "xmin": cx - ancho_det / 2, "xmax": cx + ancho_det / 2,
                "ymin": cy - alto_det / 2, "ymax": cy + alto_det / 2,
            }

        pedidos = args.solo or ["general", "detalle", "ficha"]
        if "general" in pedidos:
            p = render_mapa(proyecto, general_ext,
                            out_dir / "mapa_qgis_general.jpg",
                            ANCHO_GENERAL, ALTO_GENERAL)
            print(f"escrito: {p}")
        if "detalle" in pedidos:
            p = render_mapa(proyecto, detalle,
                            out_dir / "mapa_qgis_detalle.jpg",
                            ANCHO_DETALLE, ALTO_DETALLE)
            print(f"escrito: {p}")
        if "ficha" in pedidos:
            p = render_ficha(args.tree_id, out_dir / "ficha_arbol_esquema.png")
            print(f"escrito: {p}")
    finally:
        app.exitQgis()


if __name__ == "__main__":
    main()
