#!/usr/bin/env python3
"""Comparar los resultados de una corrida contra los valores de referencia.

El problema que resuelve: el pipeline se puede correr en cualquier maquina,
pero los numeros que publica la guia (0,705 de validacion cruzada, 2.442
arboles) son los de una corrida de referencia. Si en otra maquina da
distinto, hay que saber si es variacion esperable o un problema real.

Este script hace esa comparacion y dice cual de las dos cosas es:

    uv run python herramientas/scripts/verificar_reproducibilidad.py

Los valores de referencia viven en herramientas/referencia_metricas.json, que
esta versionado: es el contrato de reproducibilidad del proyecto. Cada metrica
tiene su tolerancia, porque no todas las cosas se reproducen con la misma
exactitud.

Sale con codigo 1 si alguna metrica se sale de la tolerancia, para que se
pueda usar como control en un script.

Solo usa la biblioteca estandar.
"""
import argparse
import csv
import io
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import REPO_ROOT, RPT  # noqa: E402

REFERENCIA = REPO_ROOT / "herramientas" / "referencia_metricas.json"
LOCK_REFERENCIA = REPO_ROOT / "forest_lidar_pipeline" / "dvc.lock"
REPORTE = RPT / "consolidated_report" / "consolidated_report.json"
PRED_GPKG = RPT / "species_predictions.gpkg"

# Secciones del dvc.lock. Solo interesan las salidas: los hashes de las
# entradas y de los parametros no cambian con una corrida.
_SECCION = re.compile(r"^    (deps|outs|params):\s*$")
_ETAPA = re.compile(r"^  ([A-Za-z0-9_]+):\s*$")
_PATH = re.compile(r"^    - path:\s*(.*)$")
_MD5 = re.compile(r"^      md5:\s*(.*)$")


def _parse_lock(ruta):
    """Saca, por etapa, el md5 de cada salida declarada en un dvc.lock.

    No usa yaml a proposito: el script tiene que correr sin dependencias y
    la estructura del lock es simple (etapa -> outs -> path + md5).
    """
    etapas = {}
    etapa = None
    seccion = None
    path = None
    for linea in Path(ruta).read_text().splitlines():
        m = _ETAPA.match(linea)
        if m:
            etapa, seccion, path = m.group(1), None, None
            etapas.setdefault(etapa, {})
            continue
        if etapa is None:
            continue
        m = _SECCION.match(linea)
        if m:
            seccion, path = m.group(1), None
            continue
        if seccion != "outs":
            continue
        m = _PATH.match(linea)
        if m:
            path = m.group(1).strip()
            continue
        m = _MD5.match(linea)
        if m and path:
            etapas[etapa][path] = m.group(1).strip()
            path = None
    return etapas


def comparar_lock(ruta_lock, ruta_referencia):
    """Devuelve (etapas_comunes, diferencias) entre dos dvc.lock.

    Una diferencia es una salida cuyo md5 no coincide: el pipeline produjo
    bytes distintos. Es la version bit a bit de la misma pregunta.
    """
    lock = _parse_lock(ruta_lock)
    ref = _parse_lock(ruta_referencia)
    diferencias = []
    for etapa in sorted(set(lock) & set(ref)):
        for salida in sorted(set(lock[etapa]) & set(ref[etapa])):
            if lock[etapa][salida] != ref[etapa][salida]:
                diferencias.append((etapa, salida))
    comunes = len(set(lock) & set(ref))
    return comunes, diferencias


def _leer_referencia(ruta):
    if not Path(ruta).exists():
        sys.exit(f"error: no existe {ruta}")
    with open(ruta) as fh:
        return json.load(fh)


def _leer_reporte(directorio):
    ruta = Path(directorio) / "consolidated_report" / "consolidated_report.json"
    if not ruta.exists():
        sys.exit(f"error: no existe {ruta}\n"
                 "  (correr el pipeline: dvc repro)")
    with open(ruta) as fh:
        return json.load(fh)


def _leer_arboles(directorio):
    ruta = Path(directorio) / "species_predictions.gpkg"
    if not ruta.exists():
        sys.exit(f"error: no existe {ruta}\n"
                 "  (correr el pipeline: dvc repro)")
    con = sqlite3.connect(ruta)
    try:
        return con.execute("select count(*) from predictions").fetchone()[0]
    finally:
        con.close()


def _extraer(reporte, clave):
    """Saca el valor de la metrica del reporte consolidado."""
    rutas = {
        "grupo_cv_macro_f1": ("summary_grupo", "best_macro_f1"),
        "grupo_holdout_macro_f1": ("holdout", "grupo", "macro_f1"),
        "grupo_entrenamiento_macro_f1": ("train", "macro_f1"),
        "especie_cv_macro_f1": ("summary_especie", "best_macro_f1"),
        "especie_holdout_macro_f1": ("holdout", "especie", "macro_f1"),
        "pointnet_grupo_macro_f1": ("models_grupo", "pointnet", "macro_f1"),
        "pointnet_especie_macro_f1": ("models_especie", "pointnet_especie", "macro_f1"),
    }
    if clave not in rutas:
        return None
    valor = reporte
    for paso in rutas[clave]:
        if not isinstance(valor, dict) or paso not in valor:
            return None
        valor = valor[paso]
    return valor


def comparar(referencia, directorio):
    """Devuelve la lista de filas comparadas: (clave, valor, dif, estado)."""
    reporte = _leer_reporte(directorio)
    filas = []
    for clave, spec in referencia["metricas"].items():
        if clave == "arboles_detectados":
            actual = _leer_arboles(directorio)
        else:
            actual = _extraer(reporte, clave)
        if actual is None:
            filas.append((clave, None, None, "NO ENCONTRADO"))
            continue
        esperado = spec["valor"]
        tolerancia = spec.get("tolerancia", 0)
        dif = abs(actual - esperado)
        estado = "OK" if dif <= tolerancia + 1e-9 else "FUERA DE TOLERANCIA"
        filas.append((clave, actual, dif, estado))
    return filas


def _formatear(filas, referencia):
    ancho = max(len(f[0]) for f in filas) + 2
    lineas = []
    lineas.append("VERIFICACION DE REPRODUCIBILIDAD")
    lineas.append("=" * 72)
    lineas.append("")
    lineas.append(f"Sitio: {referencia['site']}    Referencia: {referencia['generado']}")
    lineas.append("")
    header = (f"{'Metrica':<{ancho}} {'Referencia':>12} {'Tu corrida':>12} "
              f"{'Diferencia':>12}  Estado")
    lineas.append(header)
    lineas.append("-" * 72)
    for clave, valor, dif, estado in filas:
        ref = referencia["metricas"][clave]["valor"]
        if valor is None:
            lineas.append(f"{clave:<{ancho}} {ref:>12} {'-':>12} {'-':>12}  {estado}")
            continue
        lineas.append(f"{clave:<{ancho}} {ref:>12.3f} {valor:>12.3f} "
                      f"{dif:>12.4f}  {estado}")
    lineas.append("")
    lineas.append("Las referencias estan redondeadas a 3 decimales: una diferencia")
    lineas.append("de 0,0004 es solo el redondeo, no una corrida distinta.")
    lineas.append("")
    fuera = [f for f in filas if f[3] != "OK"]
    if not fuera:
        lineas.append("Todo coincide con la referencia.")
        lineas.append("")
        return "\n".join(lineas)

    lineas.append("Hay diferencias. Antes de desconfiar de la corrida, revisá esto:")
    lineas.append("")
    for paso in referencia.get("si_difiere", []):
        lineas.append(f"  - {paso}")
    lineas.append("")
    lineas.append("Fuentes de variacion conocidas:")
    lineas.append("")
    for causa in referencia.get("fuentes_de_variacion", []):
        lineas.append(f"  - {causa}")
    lineas.append("")
    return "\n".join(lineas)


def _formatear_lock(comunes, diferencias):
    lineas = ["", "COMPARACION BIT A BIT DEL dvc.lock", "-" * 72]
    if not comunes:
        lineas.append("El lock no tiene etapas en comun con la referencia.")
        return "\n".join(lineas) + "\n"
    if not diferencias:
        lineas.append(f"{comunes} etapas comparadas: todos los archivos de salida")
        lineas.append("salen byte a byte iguales a la referencia.")
        return "\n".join(lineas) + "\n"
    lineas.append(f"{comunes} etapas comparadas, {len(diferencias)} salidas con hash distinto:")
    lineas.append("")
    for etapa, salida in diferencias[:40]:
        lineas.append(f"  - {etapa}: {salida}")
    if len(diferencias) > 40:
        lineas.append(f"  ... y {len(diferencias) - 40} mas")
    lineas.append("")
    lineas.append("Un hash distinto no siempre es un error: puede ser la marca de tiempo")
    lineas.append("de un archivo, o un orden de recorrido distinto. Si las metricas de arriba")
    lineas.append("estan OK, la corrida es equivalente.")
    return "\n".join(lineas) + "\n"


def _csv(filas, referencia):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["metrica", "referencia", "tu_corrida", "diferencia", "estado"])
    for clave, valor, dif, estado in filas:
        ref = referencia["metricas"][clave]["valor"]
        w.writerow([clave, ref,
                    "" if valor is None else round(valor, 6),
                    "" if dif is None else round(dif, 6),
                    estado])
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--referencia", default=str(REFERENCIA),
                    help="archivo con los valores de referencia")
    ap.add_argument("--format", choices=["table", "csv"], default="table",
                    help="como se imprime el resultado")
    ap.add_argument("--output", default=None,
                    help="archivo donde escribir el resultado (por defecto, stdout)")
    ap.add_argument("--overwrite", action="store_true",
                    help="reemplazar el archivo de salida si ya existe")
    ap.add_argument("--lock", default=None,
                    help="un dvc.lock para comparar bit a bit contra el de referencia")
    ap.add_argument("--lock-referencia", default=str(LOCK_REFERENCIA),
                    help="el dvc.lock de referencia (el del repositorio)")
    ap.add_argument("--data-dir", default=str(RPT),
                    help="carpeta 06_reporting de la corrida que se quiere verificar")
    args = ap.parse_args()

    referencia = _leer_referencia(args.referencia)
    filas = comparar(referencia, args.data_dir)

    if args.format == "csv":
        texto = _csv(filas, referencia)
    else:
        texto = _formatear(filas, referencia)

    if args.lock:
        comunes, diferencias = comparar_lock(args.lock, args.lock_referencia)
        texto += _formatear_lock(comunes, diferencias)

    if args.output:
        out = Path(args.output)
        if out.exists() and not args.overwrite:
            sys.exit(f"error: ya existe {out}. Usar --overwrite para reemplazarlo.")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(texto)
        print(f"escrito: {out}")
    else:
        print(texto)

    if any(f[3] != "OK" for f in filas):
        sys.exit(1)


if __name__ == "__main__":
    main()
