#!/usr/bin/env python3
"""Empaquetar los resultados del pipeline para entregarlos a un tercero.

El problema que resuelve: el proyecto QGIS lee sus capas por ruta relativa
al repositorio, y los resultados viven en una carpeta que no se versiona. Un
tercero que recibe "el gpkg" suelto no puede abrir el mapa, porque el .qgs
busca los archivos en ../../forest_lidar_pipeline/data/06_reporting/.

Este script arma un zip autocontenido que reproduce esa estructura de
carpetas, de modo que al descomprimirlo y abrir
herramientas/qgis/INTA_Bosque_Yuto.qgs todo resuelve solo. Ademas incluye
un README.txt con las instrucciones para quien no es tecnico.

    uv run python herramientas/scripts/empaquetar_entregables.py

Solo usa la biblioteca estandar: zipfile y shutil. No hace falta geopandas
ni ningun otro paquete, asi que corre en cualquier Python.

No pisa un zip existente sin que se lo pidas (--overwrite).
"""
import argparse
import sys
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import REPO_ROOT, RPT, DATA_ROOT  # noqa: E402

QGIS_DIR = REPO_ROOT / "herramientas" / "qgis"
COPAS = DATA_ROOT / "02_external" / "Copa"
README = REPO_ROOT / "herramientas" / "README_entregables.md"

DEFAULT_OUT = REPO_ROOT / "entregables_INTA_Yuto.zip"

# (ruta dentro del zip, ruta en el repo). Las rutas relativas del .qgs son
# "../../forest_lidar_pipeline/data/..." y "./INTA_Bosque_Yuto_ortho.tif", asi
# que el zip tiene que repetir la misma estructura del repo.
CONTENIDO = [
    ("herramientas/qgis/INTA_Bosque_Yuto.qgs", QGIS_DIR / "INTA_Bosque_Yuto.qgs"),
    ("herramientas/qgis/INTA_Bosque_Yuto_ortho.tif",
     QGIS_DIR / "INTA_Bosque_Yuto_ortho.tif"),
    ("forest_lidar_pipeline/data/02_external/Copa/Copa.shp", COPAS / "Copa.shp"),
    ("forest_lidar_pipeline/data/02_external/Copa/Copa.dbf", COPAS / "Copa.dbf"),
    ("forest_lidar_pipeline/data/02_external/Copa/Copa.shx", COPAS / "Copa.shx"),
    ("forest_lidar_pipeline/data/02_external/Copa/Copa.prj", COPAS / "Copa.prj"),
    ("forest_lidar_pipeline/data/02_external/Copa/Copa.cpg", COPAS / "Copa.cpg"),
    ("forest_lidar_pipeline/data/06_reporting/species_predictions.gpkg",
     RPT / "species_predictions.gpkg"),
    ("forest_lidar_pipeline/data/06_reporting/trees.gpkg", RPT / "trees.gpkg"),
    ("forest_lidar_pipeline/data/06_reporting/site_summary_tiles.geojson",
     RPT / "site_summary_tiles.geojson"),
    ("forest_lidar_pipeline/data/06_reporting/site_summary_table.csv",
     RPT / "site_summary_table.csv"),
    ("forest_lidar_pipeline/data/06_reporting/features_dictionary.yaml",
     RPT / "features_dictionary.yaml"),
    ("forest_lidar_pipeline/data/06_reporting/consolidated_report/consolidated_report.json",
     RPT / "consolidated_report" / "consolidated_report.json"),
    ("forest_lidar_pipeline/data/06_reporting/consolidated_report/consolidated_report.md",
     RPT / "consolidated_report" / "consolidated_report.md"),
    ("forest_lidar_pipeline/data/06_reporting/error_analysis/errors.gpkg",
     RPT / "error_analysis" / "errors.gpkg"),
    ("forest_lidar_pipeline/data/06_reporting/error_analysis/error_map.png",
     RPT / "error_analysis" / "error_map.png"),
    ("forest_lidar_pipeline/data/06_reporting/shap_grupo/shap_beeswarm.png",
     RPT / "shap_grupo" / "shap_beeswarm.png"),
    ("forest_lidar_pipeline/data/06_reporting/shap_grupo/shap_bar.png",
     RPT / "shap_grupo" / "shap_bar.png"),
]

# Lo que va aparte y con aviso: la version por especie es un borrador.
OPCIONAL = [
    ("forest_lidar_pipeline/data/06_reporting/species_predictions_especie.gpkg",
     RPT / "species_predictions_especie.gpkg"),
]


def _faltantes():
    """Devuelve la lista de archivos que no estan, con su ruta en el zip."""
    faltan = []
    for nombre, ruta in CONTENIDO + OPCIONAL:
        if not ruta.exists():
            faltan.append((nombre, ruta))
    return faltan


def _manifiesto(entradas, incluir_especie):
    """Texto con el inventario del paquete y de donde sale cada archivo."""
    lineas = [
        "CONTENIDO DEL PAQUETE",
        "=" * 60,
        "",
        "Este archivo se genero automaticamente el "
        f"{datetime.now().strftime('%Y-%m-%d %H:%M')}.",
        "",
    ]
    for nombre, ruta, tam in entradas:
        lineas.append(f"  {nombre}  ({tam:,} bytes)")
    lineas += [
        "",
        "Como abrir el mapa",
        "-" * 60,
        "  1. Descomprimir el zip en una carpeta cualquiera.",
        "  2. Abrir QGIS (version 3.44 o superior).",
        "  3. Archivo > Abrir: elegir herramientas/qgis/INTA_Bosque_Yuto.qgs",
        "",
        "  El proyecto encuentra solo los archivos que tiene al lado.",
        "  Si se abre el .qgz en vez del .qgs, QGIS pierde las rutas.",
        "",
        "Donde esta la documentacion",
        "-" * 60,
        "  La guia de uso esta en la wiki del proyecto:",
        "  https://elianaharriet.github.io/CEIA-lidar-tree-detection/",
        "",
    ]
    if incluir_especie:
        lineas += [
            "Aviso sobre la version por especie",
            "-" * 60,
            "  species_predictions_especie.gpkg es un BORRADOR: intenta",
            "  distinguir las 5 especies por separado y todavia no es confiable.",
            "  Para trabajar, usar species_predictions.gpkg, que clasifica en",
            "  grupo ecologico (dominante / codominante).",
            "",
        ]
    return "\n".join(lineas)


def empaquetar(salida, incluir_especie=False, overwrite=False):
    """Arma el zip y devuelve (ruta, entradas)."""
    salida = Path(salida)
    if salida.exists() and not overwrite:
        sys.exit(f"error: ya existe {salida}. Usar --overwrite para reemplazarlo.")

    if not README.exists():
        sys.exit(f"error: no existe {README}")
    faltan = _faltantes()
    if faltan:
        detalle = "\n".join(f"  {n}  (falta {r})" for n, r in faltan)
        sys.exit("error: faltan archivos del pipeline. Correr `dvc repro`.\n"
                 + detalle)

    contenidos = list(CONTENIDO)
    if incluir_especie:
        contenidos += OPCIONAL

    entradas = []
    for nombre, ruta in contenidos:
        entradas.append((nombre, ruta, ruta.stat().st_size))

    salida.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, ruta, _ in entradas:
            z.write(ruta, nombre)
        readme = README.read_text()
        z.writestr("README.txt", readme + "\n\n" + _manifiesto(entradas,
                                                            incluir_especie))
    return salida, entradas


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--output", default=str(DEFAULT_OUT),
                    help="ruta del zip a escribir")
    ap.add_argument("--include-especie", action="store_true",
                    help="incluir el GeoPackage por especie, que es un borrador")
    ap.add_argument("--overwrite", action="store_true",
                    help="reemplazar el zip si ya existe")
    args = ap.parse_args()

    salida, entradas = empaquetar(args.output, args.include_especie,
                                   args.overwrite)
    total = sum(t for _, _, t in entradas)
    print(f"escrito: {salida}")
    print(f"archivos: {len(entradas)}  ({total / 1024 / 1024:.1f} MB)")
    print(f"abrir: herramientas/qgis/INTA_Bosque_Yuto.qgs  (dentro del zip)")


if __name__ == "__main__":
    main()
