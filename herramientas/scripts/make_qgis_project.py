#!/usr/bin/env python3
"""Regenerar el proyecto QGIS de Bosque Yuto desde cero.

El .qgs/.qgz se generaba a mano con un script suelto en /tmp, que ya se perdio
dos veces. Este script es esa misma logica, versionada y con la ortoimage y las
copas de relevamiento aereo como capas de fondo.

Hace falta PyQGIS, que no viene con el venv del proyecto. En macOS se corre con
el interprete de QGIS:

    PYTHONHOME=/Applications/QGIS.app/Contents/Frameworks \\
    PYTHONPATH=/Applications/QGIS.app/Contents/Resources/python3.11/site-packages \\
    DYLD_LIBRARY_PATH=/Applications/QGIS.app/Contents/Frameworks \\
    QGIS_PREFIX_PATH=/Applications/QGIS.app \\
    /Applications/QGIS.app/Contents/MacOS/python3.12 \\
        herramientas/scripts/make_qgis_project.py

Dice "que no encuentro PyQGIS" si falta, sin traceback.
"""
import argparse
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import REPO_ROOT, TARGET_EPSG, RPT, GRUPO_COLORS  # noqa: E402

QGIS_DIR = REPO_ROOT / "herramientas" / "qgis"
DEFAULT_OUT = QGIS_DIR / "INTA_Bosque_Yuto.qgs"
ORTHO = QGIS_DIR / "INTA_Bosque_Yuto_ortho.tif"
COPAS = REPO_ROOT / "forest_lidar_pipeline" / "data" / "02_external" / "Copa" / "Copa.shp"

TITULO = "INTA Bosque Yuto - arboles con grupo ecologico"


def _hex_a_rgb(h):
    """'#1a6b3c' -> (26, 107, 60). La paleta vive en _common.py."""
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def insertar_mapcanvas(path, extent):
    """Agrega el bloque <mapcanvas> si falta, y devuelve si lo agrego.

    PyQGIS no escribe <mapcanvas> porque no tiene lienzo, y sin ese bloque QGIS
    abre el proyecto con el lienzo en blanco: no hay de donde sacar el extent.
    Por eso el extent hay que pasarselo a mano, aunque el proyecto declare el
    CRS correcto y las capas sean validas.
    """
    s = path.read_text()
    if "<mapcanvas" in s:
        return False
    m = re.search(r"<spatialrefsys.*?</spatialrefsys>", s, re.S)
    if not m:
        sys.exit("error: el .qgs no tiene <spatialrefsys>, no se puede armar <mapcanvas>")
    srs = "\n".join("    " + linea for linea in m.group(0).splitlines())
    bloque = f"""<mapcanvas name="theMapCanvas" annotationsVisible="1">
  <units>meters</units>
  <extent>
    <xmin>{extent.xMinimum():.3f}</xmin>
    <ymin>{extent.yMinimum():.3f}</ymin>
    <xmax>{extent.xMaximum():.3f}</xmax>
    <ymax>{extent.yMaximum():.3f}</ymax>
  </extent>
  <rotation>0</rotation>
  <destinationsrs>
{srs}
  </destinationsrs>
  <rendermaptile>0</rendermaptile>
  <expressionContextScope/>
</mapcanvas>
</qgis>"""
    if s.count("</qgis>") != 1:
        sys.exit("error: el .qgs no cierra bien </qgis>")
    path.write_text(s.replace("</qgis>", bloque))
    return True


def empaquetar(qgs, qgz):
    """Regenera el .qgz a partir del .qgs.

    Se hace acá y no con `zip` a mano para que no se desincronicen: un test
    compara el .qgs dentro del .qgz con el del repositorio.
    """
    with zipfile.ZipFile(qgz, "w", zipfile.ZIP_DEFLATED) as z:
        info = zipfile.ZipInfo(qgs.name, date_time=(2026, 9, 26, 16, 5, 6))
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        z.writestr(info, qgs.read_bytes())


def rgb_sin_ajustar(lyr):
    """Renderer RGB que deja los valores como estan.

    Hay que setear el contrast enhancement de las tres bandas aunque el ajuste
    sea NoEnhancement: con la instancia en None el render se cuelga (verificado
    en 3.44.14). NoEnhancement y no Stretch porque es true color: estirar los
    valores cambia el color real de la vegetacion, que es lo que hay que mostrar.
    """
    from qgis.core import QgsMultiBandColorRenderer, QgsContrastEnhancement
    r = QgsMultiBandColorRenderer(lyr.dataProvider(), 1, 2, 3)
    for setter in (r.setRedContrastEnhancement, r.setGreenContrastEnhancement,
                   r.setBlueContrastEnhancement):
        ce = QgsContrastEnhancement(lyr.dataProvider().dataType(1))
        ce.setContrastEnhancementAlgorithm(QgsContrastEnhancement.NoEnhancement)
        setter(ce)
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", default=str(DEFAULT_OUT),
                    help="ruta del .qgs a escribir (el .qgz va al lado)")
    ap.add_argument("--ortho", default=str(ORTHO),
                    help="orthoimage de fondo (correr build_orthophoto.py antes)")
    ap.add_argument("--copas", default=str(COPAS),
                    help="poligonos de copa del relevamiento aereo")
    ap.add_argument("--sin-copas", action="store_true",
                    help="no agregar la capa de copas")
    args = ap.parse_args()

    try:
        from qgis.core import (Qgis, QgsApplication, QgsProject, QgsVectorLayer,
                               QgsRasterLayer, QgsWkbTypes, QgsRectangle, QgsSymbol,
                               QgsCategorizedSymbolRenderer, QgsSingleSymbolRenderer,
                               QgsRendererCategory, QgsCoordinateReferenceSystem)
        from qgis.PyQt.QtGui import QColor
    except ImportError:
        sys.exit("error: falta PyQGIS. Hay que correrlo con el interprete de QGIS; "
                 "el docstring de este script tiene la linea de comando completa.")

    for etiqueta, ruta, requerido in (
        ("orthoimage", args.ortho, True),
        ("copas", args.copas, not args.sin_copas),
    ):
        if requerido and not Path(ruta).exists():
            extra = ""
            if etiqueta == "orthoimage":
                extra = "\n  (correr build_orthophoto.py para generarla)"
            sys.exit(f"error: no existe {ruta} ({etiqueta}){extra}")

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    app = QgsApplication([], False)
    app.initQgis()
    proyecto = QgsProject.instance()
    proyecto.clear()
    proyecto.setCrs(QgsCoordinateReferenceSystem(f"EPSG:{TARGET_EPSG}"))
    proyecto.setTitle(TITULO)
    # Rutas relativas: el proyecto se distribuye con el repo, con ruta absoluta
    # solo le funciona a quien lo escribio.
    proyecto.setFilePathStorage(Qgis.FilePathType.Relative)

    def punto(fill, contorno, ancho, size):
        s = QgsSymbol.defaultSymbol(QgsWkbTypes.PointGeometry)
        sl = s.symbolLayer(0)
        sl.setColor(QColor(*fill))
        sl.setStrokeColor(QColor(*contorno))
        sl.setStrokeWidth(ancho)
        sl.setSize(size)
        return s

    def poligono(relleno, contorno, ancho):
        s = QgsSymbol.defaultSymbol(QgsWkbTypes.PolygonGeometry)
        sl = s.symbolLayer(0)
        sl.setColor(QColor(*relleno))
        sl.setStrokeColor(QColor(*contorno))
        sl.setStrokeWidth(ancho)
        return s

    def vector(uri, nombre):
        lyr = QgsVectorLayer(uri, nombre, "ogr")
        if not lyr.isValid():
            sys.exit(f"error: capa invalida: {uri}\n"
                     "  (falta correr el pipeline: dvc repro)")
        return lyr

    # Orden de alta = de arriba hacia abajo en el panel de capas. La orthoimage
    # se agrega ultima, asi queda al fondo y no tapa los puntos.
    preds = vector(f"{RPT}/species_predictions.gpkg|layername=predictions",
                   "species_predictions (Dominante/Subdominante)")
    dom, sub = _hex_a_rgb(GRUPO_COLORS["Dominante"]), _hex_a_rgb(GRUPO_COLORS["Subdominante"])
    preds.setRenderer(QgsCategorizedSymbolRenderer("predicted_species", [
        QgsRendererCategory("Dominante", punto(dom, (0, 0, 0), 0.2, 2.0), "Dominante"),
        QgsRendererCategory("Subdominante", punto(sub, (0, 0, 0), 0.2, 2.0), "Subdominante"),
    ]))

    apices = vector(f"{RPT}/trees.gpkg|layername=apices", "trees (apices)")
    apices.setRenderer(QgsSingleSymbolRenderer(punto((33, 33, 33), (33, 33, 33), 0.0, 1.2)))

    tiles = vector(f"{RPT}/site_summary_tiles.geojson", "tiles (54 teselas)")
    tiles.setRenderer(QgsSingleSymbolRenderer(poligono((0, 0, 0, 0), (90, 90, 90), 0.3)))

    capas = [preds, apices, tiles]

    if not args.sin_copas:
        copas = vector(args.copas, "copas (relevamiento aereo)")
        copas.setRenderer(QgsSingleSymbolRenderer(poligono((0, 0, 0, 0), (255, 255, 0), 0.5)))
        capas.append(copas)

    orto = QgsRasterLayer(args.ortho, "orthoimage (RGB desde la nube)")
    if not orto.isValid():
        sys.exit(f"error: raster invalido: {args.ortho}")
    # Sin esto QGIS lo muestra en escala de grises: el default de un raster no
    # sabe que las tres bandas son R, G y B.
    orto.setRenderer(rgb_sin_ajustar(orto))
    capas.append(orto)

    # addMapLayer deja la ultima agregada ARRIBA en el panel, o sea al frente.
    # Por eso se agrega al reves: asi `capas` queda en el orden del panel, de
    # arriba hacia abajo, con la orthoimage al fondo. (insertLayer e
    # insertChildNode duplican nodos en vez de moverlos, no sirven para reordenar.)
    for lyr in reversed(capas):
        proyecto.addMapLayer(lyr)

    ext = QgsRectangle()
    for lyr in capas:
        if lyr.extent().isEmpty():
            continue
        if ext.isEmpty():
            ext = QgsRectangle(lyr.extent())
        else:
            ext.combineExtentWith(lyr.extent())

    if not proyecto.write(str(out)):
        sys.exit(f"error: no se pudo escribir {out}")
    agregado = insertar_mapcanvas(out, ext)
    empaquetar(out, out.with_suffix(".qgz"))

    print(f"escrito: {out}")
    print(f"escrito: {out.with_suffix('.qgz')}")
    print(f"capas: {len(capas)}  (orthoimage al fondo)")
    print(f"QGIS: {Qgis.QGIS_VERSION}   CRS: EPSG:{TARGET_EPSG}")
    print(f"extent: {ext.xMinimum():.0f} {ext.yMinimum():.0f} {ext.xMaximum():.0f} {ext.yMaximum():.0f}")
    print(f"mapcanvas: {'agregado' if agregado else 'ya estaba'}")
    app.exitQgis()


if __name__ == "__main__":
    main()
