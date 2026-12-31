"""Timestamps fijos para salidas deterministas del pipeline.

Los headers LAS/LAZ llevan fecha de creación y versión del software que los
escribió (PDAL/laspy), y los GPKG guardan ``gpkg_contents.last_change`` con
la fecha de corrida. Todo eso cambia en cada ejecución y hace que
``dvc status`` marque decenas de etapas como modificadas sin que haya
contenido real distinto (los puntos y las filas son idénticos).

Fijar estos campos hace que re-ejecutar el pipeline con el mismo código y
entorno produzca bytes idénticos. Nota: los bytes aún pueden diferir entre
máquinas con versiones distintas de PDAL/laszip/matplotlib (residuo
documentado en docs/windows.md).
"""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

# Fecha y software fijos: 2000-01-01 para que el byte no dependa de cuándo
# ni dónde corrió el pipeline. El string entra en los campos LAS de 32 bytes.
FIXED_DATE = date(2000, 1, 1)
FIXED_GENERATING_SOFTWARE = "forest_lidar_pipeline"
FIXED_LAST_CHANGE = "2000-01-01T00:00:00.000Z"


def pdal_las_header_opts() -> dict:
    """Opciones de ``writers.las`` (PDAL) que fijan creation date y software id."""
    return {
        "creation_doy": FIXED_DATE.timetuple().tm_yday,
        "creation_year": FIXED_DATE.year,
        "software_id": FIXED_GENERATING_SOFTWARE,
    }


def pin_las_header(header) -> None:
    """Fija creation_date, generating_software y system_identifier de un header laspy."""
    header.creation_date = FIXED_DATE
    header.generating_software = FIXED_GENERATING_SOFTWARE
    header.system_identifier = FIXED_GENERATING_SOFTWARE


def pin_gpkg_last_change(path: Path | str) -> None:
    """Fija ``gpkg_contents.last_change`` (GDAL lo escribe con la fecha de corrida).

    Debe llamarse después de escribir TODAS las capas del GPKG, porque cada
    ``to_file(..., mode='a')`` vuelve a sobrescribir el campo.
    """
    con = sqlite3.connect(str(path))
    try:
        con.execute(
            "UPDATE gpkg_contents SET last_change = ? WHERE last_change != ?",
            (FIXED_LAST_CHANGE, FIXED_LAST_CHANGE),
        )
        con.commit()
    finally:
        con.close()
