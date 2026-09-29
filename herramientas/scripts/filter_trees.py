#!/usr/bin/env python3
"""Filtrar arboles por grupo, probabilidad y altura. Uso INTA: marcacion y muestreo.

El formato del archivo de salida lo decide la extension de --output, no --format
(--format solo controla como se imprime en stdout). Para filtrar por especie hay
que apuntar --input al GeoPackage de especie:

  filter_trees.py --input forest_lidar_pipeline/data/06_reporting/species_predictions_especie.gpkg \\
    --grupo SCLO --min-prob 0.7
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import PRED_GPKG, PRED_LAYER  # noqa: E402

CANDIDATES = [str(PRED_GPKG["grupo"])]

DRIVERS = {
    ".gpkg": "GPKG",
    ".geojson": "GeoJSON",
    ".json": "GeoJSON",
    ".shp": "ESRI Shapefile",
    ".csv": None,
}


def resolve(path_arg):
    if path_arg:
        p = Path(path_arg)
        if p.exists():
            return p
        sys.exit(f"error: no existe --input {p}")
    for c in CANDIDATES:
        if Path(c).exists():
            return Path(c)
    sys.exit("error: no se encontro species_predictions.gpkg (pasa --input)")


def read_predictions(gpd, inp):
    try:
        return gpd.read_file(inp, layer=PRED_LAYER)
    except Exception:
        return gpd.read_file(inp)


def write_output(gdf, out_arg, overwrite):
    """Escribe gdf segun la extension de out_arg. Devuelve un mensaje o None si va a stdout."""
    out = Path(out_arg)
    ext = out.suffix.lower()
    if ext not in DRIVERS:
        sys.exit(f"error: extension no soportada {ext!r}; usa "
                 f"{', '.join(sorted(DRIVERS))}")
    if out.exists() and not overwrite:
        sys.exit(f"error: {out} ya existe; pasa --overwrite para reemplazarlo")
    if out.parent and not out.parent.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
    if ext == ".csv":
        cols = [c for c in ["treeID", "height_m", "n_points", "predicted_species"]
                if c in gdf.columns]
        cols += sorted(c for c in gdf.columns if c.startswith("prob_"))
        gdf.drop(columns="geometry")[cols].to_csv(out, index=False)
        return f"escrito: {out} (csv, {len(cols)} columnas)"
    kwargs = {"driver": DRIVERS[ext]}
    if ext == ".gpkg":
        kwargs["layer"] = PRED_LAYER
    if ext == ".shp":
        # El shapefile limita los nombres de campo a 10 caracteres y no tiene
        # booleano. predicted_species y prob_* se cortan igual, asi que se avisa
        # en vez de dejar que el usuario descubra el recorte al abrir el .dbf.
        cols = [c for c in gdf.columns if c != "geometry"]
        for c in cols:
            if gdf[c].dtype == bool:
                gdf[c] = gdf[c].astype(int)
        largos = [c for c in cols if len(c) > 10]
        if largos:
            print(f"  aviso: shapefile, nombres de campo truncados a 10 caracteres; "
                  f"quedarian {', '.join(sorted(largos))}")
    gdf.to_file(out, **kwargs)
    extra = f", capa '{PRED_LAYER}'" if ext == ".gpkg" else ""
    return f"escrito: {out} ({ext[1:]}{extra}, {len(gdf)} features)"


def main():
    ap = argparse.ArgumentParser(
        description="Filtrar arboles por grupo/probabilidad/altura",
        epilog="El formato de --output lo decide su extension (.gpkg/.geojson/.shp/.csv). "
               "Para especie: --input .../species_predictions_especie.gpkg")
    ap.add_argument("--input", default=None)
    ap.add_argument("--grupo", default=None,
                    help="Valor de predicted_species (ej. Dominante, SCLO)")
    ap.add_argument("--min-prob", type=float, default=None,
                    help="Probabilidad minima del grupo predicho (0-1)")
    ap.add_argument("--min-height", type=float, default=None)
    ap.add_argument("--max-height", type=float, default=None)
    ap.add_argument("--min-points", type=int, default=None)
    ap.add_argument("--output", default=None,
                    help="Archivo de salida; la extension define el formato")
    ap.add_argument("--overwrite", action="store_true",
                    help="Permitir reemplazar un --output existente")
    ap.add_argument("--format", choices=["table", "csv"], default="table",
                    help="Como imprimir en stdout cuando no hay --output")
    args = ap.parse_args()

    import geopandas as gpd

    inp = resolve(args.input)
    gdf = read_predictions(gpd, inp)
    if "predicted_species" not in gdf.columns:
        sys.exit(f"error: {inp} no tiene columna 'predicted_species'; "
                 f"columnas: {list(gdf.columns)}")
    for col, flag in (("height_m", "--min-height/--max-height"),
                      ("n_points", "--min-points")):
        if (args.min_height is not None or args.max_height is not None
                or args.min_points is not None) and col not in gdf.columns:
            sys.exit(f"error: {inp} no tiene columna '{col}' necesaria para {flag}")

    n0 = len(gdf)
    if args.grupo is not None:
        valid = sorted(gdf["predicted_species"].unique())
        if args.grupo not in valid:
            sys.exit(f"error: --grupo {args.grupo} no existe; valores: {valid}")
        gdf = gdf[gdf["predicted_species"] == args.grupo]
    if args.min_prob is not None:
        prob_col = f"prob_{args.grupo}" if args.grupo else None
        if prob_col and prob_col in gdf.columns:
            gdf = gdf[gdf[prob_col] >= args.min_prob]
        else:
            keep = None
            for val in gdf["predicted_species"].unique():
                pc = f"prob_{val}"
                if pc in gdf.columns:
                    m = (gdf["predicted_species"] == val) & (gdf[pc] >= args.min_prob)
                    keep = m if keep is None else (keep | m)
            if keep is None:
                sys.exit("error: sin columnas prob_* para --min-prob")
            gdf = gdf[keep]
    if args.min_height is not None:
        gdf = gdf[gdf["height_m"] >= args.min_height]
    if args.max_height is not None:
        gdf = gdf[gdf["height_m"] <= args.max_height]
    if args.min_points is not None:
        gdf = gdf[gdf["n_points"] >= args.min_points]

    print(f"{len(gdf)} de {n0} arboles")
    if not gdf.empty:
        print(gdf["predicted_species"].value_counts().to_string())
    if args.output:
        print(write_output(gdf, args.output, args.overwrite))
        return
    cols = [c for c in ["treeID", "height_m", "n_points", "predicted_species"]
            if c in gdf.columns]
    cols += sorted(c for c in gdf.columns if c.startswith("prob_"))
    if gdf.empty:
        return
    if args.format == "csv":
        print(gdf[cols].to_csv(index=False))
    else:
        print(gdf[cols].head(20).to_string(index=False))


if __name__ == "__main__":
    main()
