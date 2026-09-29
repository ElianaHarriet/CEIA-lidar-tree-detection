#!/usr/bin/env python3
"""Cruzar el inventario de campo contra la prediccion del modelo. Uso INTA: revision.

El pipeline evaluo el modelo contra 38 arboles etiquetados a mano y reporto un
accuracy. Este script responde la pregunta que queda: *cuales* son esos arboles y
*donde* se equivoco, para poder ir a mirarlos.

    field_disagreements.py --level grupo                 # grupo: Dominante/Subdominante
    field_disagreements.py --level especie --output discrepancias.gpkg

Tres cosas que este script no esconde:

- spatial_join.csv trae 46 filas pero solo 38 son matches reales. Las otras 8
  traen treeID = -1, que es el centinela de "no encontre arbol cercano", y el
  campo Especie va vacio. Contarlas como si fueran arboles evaluados bajaria el
  accuracy artificialmente, asi que quedan afuera y se reportan aparte.

- 2 arboles del inventario (25 y 34) ni siquiera aparecen en el csv. Con eso,
  10 de los 48 arboles de campo quedan fuera de la evaluacion: el denominador
  real es 38, no 48.

- **La coincidencia que calcula este script NO es un accuracy.** Las
  predicciones de species_predictions.gpkg salen de un modelo que train_baselines
  entrena "on all labeled data for persistence": vio los 38 arboles de campo. Que
  acierte la etiqueta de campo mide memorizacion, no generalizacion, y por eso da
  ~100%. El script lo dice en voz alta y muestra al lado el numero honesto del
  holdout geografico (holdout_grupo_*.json), donde el test son 12 arboles que el
  modelo no vio. Comparar 100% contra el ~60-80% de esos JSONs sin esta aclaracion
  es la forma mas facil de malinterpretar el resultado.

La geometria de salida es la del arbol *predicho* (punto), no la del poligono del
campo, para que las discrepancias se puedan superponer sobre las 2442
predicciones en QGIS. El desfasaje queda en la columna distance_m.
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    PRED_GPKG, PRED_LAYER, SPATIAL_JOIN, CAMPO_SHAPE, HOLDOUT_ASSIGN, TARGET_EPSG,
    load_taxonomy, grupo_de_especie,
)

# GeoPackage de predicciones por nivel, igual que site_summary.py.
LEVEL_FILES = {
    "grupo": PRED_GPKG["grupo"].name,
    "especie": PRED_GPKG["especie"].name,
}

# treeID que escribe el cruce cuando un arbol de campo no quedo cerca de ninguno
# segmentado. No es un arbol: es "no hay match".
SIN_MATCH = -1

DRIVERS = {
    ".gpkg": "GPKG",
    ".geojson": "GeoJSON",
    ".json": "GeoJSON",
    ".shp": "ESRI Shapefile",
    ".csv": None,
}

COLS_REPORTE = ["Arbol", "especie_campo", "grupo_campo", "treeID", "predicho",
                "grupo_predicho", "distance_m", "height_m", "n_points"]


def leer_cruce(path):
    """Lee spatial_join.csv y separa matches reales de los que quedaron sin match.

    Devuelve (matches, sin_match, arboles_en_csv). El tercero son los Arbol de
    todas las filas, matcheadas o no: permite decir cuantos del inventario no
    aparecen en el csv, que es distinto de cuantos quedaron sin match.
    No usa pandas todavia para que un csv corrupto o ausente falle antes de
    cargar geopandas.
    """
    if not path.exists():
        sys.exit(f"error: no existe {path} (correr el pipeline primero)")
    matches, sin_match = [], []
    with open(path, newline="") as fh:
        reader = csv.DictReader(fh)
        cols = reader.fieldnames or []
        faltan = [c for c in ("Arbol", "Especie", "treeID") if c not in cols]
        if faltan:
            sys.exit(f"error: {path} no tiene columna(s) {faltan}; columnas: {cols}")
        for n, row in enumerate(reader, start=2):
            try:
                tid = int(row["treeID"])
            except (TypeError, ValueError):
                sys.exit(f"error: {path}:{n} tiene treeID no numerico: {row['treeID']!r}")
            (sin_match if tid == SIN_MATCH else matches).append(row)
    try:
        arboles_en_csv = {int(r["Arbol"]) for r in matches + sin_match}
    except (TypeError, ValueError):
        sys.exit(f"error: {path} tiene valores no numericos en la columna Arbol")
    return matches, sin_match, arboles_en_csv


def grupo_de_predicho(valor, taxonomia):
    """Grupo ecologico de lo que predijo el modelo.

    Con --level grupo el modelo ya devuelve el grupo; con --level especie
    devuelve un codigo que hay que traducir. Sin esta distincion, correr a nivel
    especie meteria 'SCLO' en una columna de grupos.
    """
    mapa = taxonomia.get("species_to_group") or {}
    if valor in mapa:
        return mapa[valor]
    grupos = set(taxonomia.get("group_members") or {})
    if valor in grupos:
        return valor
    return None


def metricas_honestas(nivel):
    """Los numeros que si valen como estimacion, leidos de lo que dejo el pipeline.

    cv: accuracy de cross-validation espacial, de baseline_results_<nivel>/
    summary.json (el "7 de cada 10" de la wiki). holdouts: la lista de
    holdout_<nivel>_*.json (el "6 de cada 10" sale de _111_tuned para grupo).
    Se devuelven ambos porque ninguno solo cuenta la historia: la CV promedia
    tres folds, el holdout es una sola zona geografica nunca vista.
    """
    import json
    cv = None
    p = HOLDOUT_ASSIGN.parent / f"baseline_results_{nivel}" / "summary.json"
    if p.exists():
        try:
            d = json.loads(p.read_text())
            modelos = d.get("models") or {}
            best = d.get("best")
            cv = (best, modelos.get(best, d.get("best_macro_f1")))
        except (OSError, ValueError):
            cv = None
    filas = []
    for f in sorted(HOLDOUT_ASSIGN.parent.glob(f"holdout_{nivel}_*.json")):
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if d.get("accuracy") is None:
            continue
        filas.append((f.name, d["accuracy"], d.get("balanced_accuracy"),
                      d.get("n_test")))
    return cv, filas


def construir(matches, pred, arboles, taxonomia, nivel, arboles_en_csv):
    """Arma el GeoDataFrame de discrepancias: cruce + predicciones + grupos.

    Devuelve (gdf, ausentes). ausentes son los Arbol del inventario que no
    figuran en el csv en absoluto, que no es lo mismo que los que quedaron sin
    match: esos si estan en el csv, con treeID = -1.
    """
    import geopandas as gpd
    import pandas as pd

    if not matches:
        sys.exit("error: el cruce no tiene ningun match real (todas las filas "
                 f"tienen treeID = {SIN_MATCH})")

    df = pd.DataFrame(matches)
    df["Arbol"] = df["Arbol"].astype(int)
    df["treeID"] = df["treeID"].astype(int)
    if "distance_m" in df.columns:
        df["distance_m"] = pd.to_numeric(df["distance_m"], errors="coerce")
    df = df.rename(columns={"Especie": "especie_campo"})

    # El inventario manda sobre el csv: en las filas con match el csv trae la
    # especie, pero si el shapefile esta disponible es la fuente de verdad y
    # cubre tambien lo que el csv dejo vacio.
    ausentes = []
    if arboles is not None and "Especie" in arboles.columns:
        # Se renombra antes de unir: como el csv ya paso a llamarse
        # especie_campo, un merge con "Especie" entraria sin colision y
        # sobreescribiria silenciosamente el valor del csv.
        inv = (arboles[["Arbol", "Especie"]]
               .drop_duplicates(subset=["Arbol"])
               .rename(columns={"Especie": "especie_inventario"}))
        df = df.merge(inv, on="Arbol", how="left")
        df["especie_campo"] = df["especie_inventario"].fillna(df["especie_campo"])
        df = df.drop(columns=["especie_inventario"])
        ausentes = sorted(set(arboles["Arbol"]) - arboles_en_csv)

    if df["especie_campo"].isna().any():
        n = int(df["especie_campo"].isna().sum())
        sys.exit(f"error: {n} match(es) sin especie de campo; revisa el cruce")

    # Union con las predicciones. left para no perder matches si un treeID falta.
    cols = ["treeID", "predicted_species", "height_m", "n_points"]
    cols += [c for c in pred.columns if c.startswith("prob_")]
    cols = [c for c in cols if c in pred.columns]
    df = df.merge(pred[cols], on="treeID", how="left")
    if df["predicted_species"].isna().any():
        n = int(df["predicted_species"].isna().sum())
        sys.exit(f"error: {n} treeID del cruce no estan en las predicciones; "
                 "el cruce y las predicciones estan desactualizados")

    df = df.rename(columns={"predicted_species": "predicho"})
    df["grupo_campo"] = df["especie_campo"].map(lambda c: grupo_de_especie(c, taxonomia))
    df["grupo_predicho"] = df["predicho"].map(lambda v: grupo_de_predicho(v, taxonomia))
    if df["grupo_predicho"].isna().any():
        malos = sorted(set(df.loc[df["grupo_predicho"].isna(), "predicho"]))
        sys.exit(f"error: no se puede traducir a grupo: {malos}. Revisa taxonomy.yaml")

    # Dos comparaciones, porque con --level grupo la columna predicho trae
    # "Dominante" y compararla contra el codigo de especie daria siempre False:
    # un 0% que parece un resultado del modelo y en realidad es otro tipo de
    # dato. "coincide" es la del nivel pedido; la otra queda disponible.
    df["coincide_especie"] = df["especie_campo"] == df["predicho"]
    df["coincide_grupo"] = df["grupo_campo"] == df["grupo_predicho"]
    df["coincide"] = (df["coincide_grupo"] if nivel == "grupo"
                      else df["coincide_especie"])

    # Geometria: la del arbol predicho, para que las discrepancias se alineen
    # con el resto del mapa. El CRS sale de las propias predicciones y no de
    # TARGET_EPSG: con --input de otra zona, fijarlo a mano etiquetaria mal las
    # coordenadas sin avisar.
    geom = pred.set_index("treeID").geometry.loc[df["treeID"]].values
    gdf = gpd.GeoDataFrame(df, geometry=geom,
                           crs=pred.crs or f"EPSG:{TARGET_EPSG}")
    return gdf, ausentes


def write_output(gdf, out_arg, overwrite):
    """Escribe gdf segun la extension de out_arg, como filter_trees.py."""
    out = Path(out_arg)
    ext = out.suffix.lower()
    if ext not in DRIVERS:
        sys.exit(f"error: extension no soportada {ext!r}; usa "
                 f"{', '.join(sorted(DRIVERS))}")
    if out.exists() and not overwrite:
        sys.exit(f"error: {out} ya existe; pasa --overwrite para reemplazarlo")
    if out.parent and not out.parent.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
    cols = [c for c in COLS_REPORTE if c in gdf.columns]
    cols += sorted(c for c in gdf.columns if c.startswith("prob_"))
    # Las columnas de coincidencia son el resultado del script: un csv de 38
    # filas sin la columna que diga cuales fallaron no sirve para nada.
    cols += [c for c in ("coincide_especie", "coincide_grupo", "coincide")
             if c in gdf.columns]
    if ext == ".csv":
        gdf.drop(columns="geometry")[cols].to_csv(out, index=False)
        return f"escrito: {out} (csv, {len(cols)} columnas)"
    kwargs = {"driver": DRIVERS[ext]}
    if ext == ".gpkg":
        kwargs["layer"] = PRED_LAYER
    if ext == ".shp":
        # El shapefile no tiene booleano: se escribe 0/1 o aborta el driver.
        gdf = gdf.copy()
        for c in cols:
            if gdf[c].dtype == bool:
                gdf[c] = gdf[c].astype(int)
        largos = [c for c in cols if len(c) > 10]
        if largos:
            print(f"  aviso: shapefile, nombres de campo truncados a 10 caracteres; "
                  f"quedarian {', '.join(largos)}")
    gdf.to_file(out, **kwargs)
    extra = f", capa '{PRED_LAYER}'" if ext == ".gpkg" else ""
    return f"escrito: {out} ({ext[1:]}{extra}, {len(gdf)} features)"


def main():
    ap = argparse.ArgumentParser(
        description="Cruzar el inventario de campo contra la prediccion del modelo",
        epilog="Sin --max-distance se evaluan los 38 matches, que es el mismo "
               "denominador que uso el pipeline. Filtrar por distancia cambia el "
               "accuracy y deja de ser comparable con el reportado.")
    ap.add_argument("--level", choices=["grupo", "especie"], default="grupo",
                    help="Nivel a comparar. Ninguno de los dos domina: grupo "
                         "rinde mejor en cross-validation (0.705 vs 0.544) y "
                         "especie mejor en el holdout de 12 arboles (0.750 vs "
                         "0.583), una muestra chica donde esa diferencia no "
                         "llega a significar nada")
    ap.add_argument("--input", default=None,
                    help="GeoPackage de predicciones (por defecto, el de --level)")
    ap.add_argument("--join", default=None,
                    help=f"cruce campo->treeID (por defecto {SPATIAL_JOIN.name})")
    ap.add_argument("--max-distance", type=float, default=None,
                    help="Descartar matches mas lejos de esta distancia en metros")
    ap.add_argument("--only-disagreements", action="store_true",
                    help="Escribir solo los arboles donde la prediccion falla")
    ap.add_argument("--output", default=None,
                    help="Archivo de salida; la extension define el formato")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--format", choices=["table", "csv"], default="table",
                    help="Como imprimir el detalle en stdout")
    args = ap.parse_args()

    # geopandas se importa adentro de main y no al tope del modulo para que
    # --help funcione en un interprete limpio, como el resto de los scripts.
    import geopandas as gpd
    import pandas as pd

    join_p = Path(args.join) if args.join else SPATIAL_JOIN
    matches, sin_match, arboles_en_csv = leer_cruce(join_p)

    # PRED_GPKG ya trae la ruta resuelta contra REPO_ROOT; LEVEL_FILES solo
    # sirve para el mensaje de error. Usar solo el nombre dejaria el default
    # dependia del CWD, igual que rompia el resto de los scripts.
    pred_p = Path(args.input) if args.input else PRED_GPKG[args.level]
    if not pred_p.exists():
        sys.exit(f"error: no existe {pred_p} (para --level {args.level} el nombre "
                 f"esperado es {LEVEL_FILES[args.level]})")
    try:
        pred = gpd.read_file(pred_p, layer=PRED_LAYER)
    except Exception:
        pred = gpd.read_file(pred_p)

    taxonomia = load_taxonomy()
    arboles = gpd.read_file(CAMPO_SHAPE) if CAMPO_SHAPE.exists() else None

    gdf, ausentes = construir(matches, pred, arboles, taxonomia, args.level,
                              arboles_en_csv)

    n_filtrado = 0
    if args.max_distance is not None:
        if "distance_m" not in gdf.columns:
            sys.exit("error: el cruce no trae distance_m, no se puede filtrar por distancia")
        antes = len(gdf)
        gdf = gdf[gdf["distance_m"] <= args.max_distance]
        n_filtrado = antes - len(gdf)
        if gdf.empty:
            sys.exit(f"error: ningun match queda dentro de {args.max_distance} m")

    # ---- cobertura: el denominador es lo que hay que poder defender ----
    print(f"nivel comparado: {args.level}")
    print(f"matches evaluados: {len(gdf)}   de {len(matches)} con match real")
    if n_filtrado:
        print(f"descartados por --max-distance {args.max_distance}: {n_filtrado}")
    if sin_match:
        print(f"sin match (treeID = {SIN_MATCH}), no evaluados: {len(sin_match)}")
    if arboles is not None:
        print(f"inventario de campo: {len(arboles)} arboles")
        if ausentes:
            print(f"  ausentes del csv por completo: {ausentes} (no evaluables)")
    if "distance_m" in gdf.columns and gdf["distance_m"].notna().any():
        d = gdf["distance_m"]
        for lim in (1, 2, 3):
            print(f"  distancia <= {lim} m: {int((d <= lim).sum())}/{len(gdf)}")
        print(f"  distancia max: {d.max():.2f} m")

    if gdf.empty:
        sys.exit("error: no queda ningun arbol para comparar")

    # La precision por nivel: el accuracy del nivel pedido siempre, y el del
    # otro solo cuando tiene sentido. Con --level grupo el modelo devuelve
    # "Dominante", asi que medir coincidencia de especie ahi daria 0% por un
    # problema de unidades, no porque el modelo falle.
    print()
    if args.level == "grupo":
        print(f"coincide a nivel GRUPO:   {int(gdf['coincide'].sum())}/{len(gdf)}"
              f" = {100*gdf['coincide'].mean():.0f}%")
    else:
        print(f"coincide a nivel ESPECIE: {int(gdf['coincide'].sum())}/{len(gdf)}"
              f" = {100*gdf['coincide'].mean():.0f}%")
        print(f"coincide a nivel GRUPO:   {int(gdf['coincide_grupo'].sum())}/{len(gdf)}"
              f" = {100*gdf['coincide_grupo'].mean():.0f}%")

    # El aviso va pegado al numero, no en el docstring: quien mira la salida tiene
    # que verlo sin abrir el codigo. Sin esto, el ~100% de arriba se lee como si
    # el modelo fuera perfecto, cuando en realidad memorizo estos 38 arboles.
    print()
    print("(1) Estas coincidencias NO son un accuracy. Esas predicciones salen de un")
    print("    modelo entrenado sobre los 38 arboles de campo, asi que acertar la")
    print("    etiqueta mide memorizacion. Los numeros honestos son estos:")
    oficial = (f"holdout_{args.level}_111_tuned.json" if args.level == "grupo"
               else f"holdout_{args.level}_111.json")
    cv, honesto = metricas_honestas(args.level)
    if cv and cv[1] is not None:
        print(f"      cross-validation espacial ({cv[0]}): accuracy {cv[1]:.3f}"
              "   <- promedio de 3 folds")
    if honesto:
        print("      holdout geografico (12 arboles que el modelo no vio):")
        for nombre, acc, bal, n in honesto:
            bal_s = f"{bal:.3f}" if bal is not None else "  n/d"
            etiqueta = "  <- el que reporta la wiki" if nombre == oficial else ""
            print(f"        {nombre:<30} accuracy {acc:.3f}  balanced {bal_s}  "
                  f"n={n}{etiqueta}")
    else:
        print(f"      no encontre holdout_{args.level}_*.json en "
              f"{HOLDOUT_ASSIGN.parent}: sin ese numero no hay estimacion "
              "fuera de muestra, solo la coincidencia de arriba")
    # Confusion: filas y columnas tienen que ser del mismo nivel, o el
    # cruzamiento no es la matriz de la comparacion que se acaba de reportar.
    # Con --level especie, cruzar grupo_campo contra un predicho de especie
    # mezcla Dominante/Subdominante con SCLO/CAPA y no se lee como un error.
    col_campo = "grupo_campo" if args.level == "grupo" else "especie_campo"
    print()
    print(f"confusion a nivel {args.level}, campo (fila) contra predicho (columna):")
    print(pd.crosstab(gdf[col_campo], gdf["predicho"]).to_string())

    # --only-disagreements afecta lo que se escribe, no las metricas de arriba:
    # filtrar antes de reportar convertiria el accuracy en "1.0 de los que
    # quedan", que es justo lo contrario de lo que se quiere medir.
    if args.only_disagreements:
        gdf = gdf[~gdf["coincide"]]

    mal = gdf[~gdf["coincide"]]
    cols = [c for c in COLS_REPORTE if c in gdf.columns]
    cols += sorted(c for c in gdf.columns if c.startswith("prob_"))
    if not mal.empty:
        print(f"\n{len(mal)} discrepancias a nivel {args.level}:")
        if args.format == "csv":
            print(mal[cols].to_csv(index=False))
        else:
            print(mal[cols].to_string(index=False))
    else:
        print(f"\nninguna discrepancia a nivel {args.level}")

    if args.output:
        print()
        print(write_output(gdf, args.output, args.overwrite))


if __name__ == "__main__":
    main()
