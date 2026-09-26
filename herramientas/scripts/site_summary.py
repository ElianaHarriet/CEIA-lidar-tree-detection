#!/usr/bin/env python3
"""Resumen por tesela y global: densidad, cobertura y conteo por clase.

Uso INTA: planificar parcelas y detectar teselas con solapamiento de copas.

  site_summary.py --level grupo
  site_summary.py --level especie --output resumen_especie.csv

Las columnas de clase se derivan de las categorias presentes en
predicted_species, no de una lista fija, asi que el mismo comando sirve para
grupo y especie. Con --level elige tambien el GeoPackage de entrada por defecto.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import PRED_GPKG, PRED_LAYER, RPT  # noqa: E402

LEVEL_FILES = {
    "grupo": PRED_GPKG["grupo"].name,
    "especie": PRED_GPKG["especie"].name,
}
BASE_COLS = ["area_ha", "n_individuos", "densidad_ind_ha", "coverage_pct_net"]
OPTIONAL_BASE = ["site", "crown_area_gross_ha", "crown_area_net_ha"]
COVERAGE_WARN = 100.0


def pick(*names):
    for n in names:
        p = RPT / n
        if p.exists():
            return p
    sys.exit(f"error: no se encontro {names[0]} (corre el pipeline o pasa --tiles/--trees)")


def read_layer(gpd, path, layer=PRED_LAYER):
    """Lee una capa|nombrando las disponibles si la capa pedida no existe."""
    try:
        return gpd.read_file(path, layer=layer)
    except Exception:
        pass
    try:
        layers = [r[0] for r in gpd.list_layers(path).itertuples(index=False)]
    except Exception:
        layers = []
    if len(layers) > 1:
        sys.exit(f"error: {path} tiene varias capas {layers}; no se pudo leer "
                 f"'{layer}'. Pasa un archivo de una sola capa.")
    return gpd.read_file(path)


def main():
    ap = argparse.ArgumentParser(
        description="Resumen por tesela y global",
        epilog="Las columnas de clase se derivan de predicted_species, "
               "por lo que sirve para grupo y para especie.")
    ap.add_argument("--tiles", default=None, help="GeoPackage/GeoJSON de teselas")
    ap.add_argument("--trees", default=None, help="GeoPackage de predicciones")
    ap.add_argument("--level", choices=["grupo", "especie"], default="grupo",
                    help="Define el archivo de entrada por defecto y el titulo")
    ap.add_argument("--output", default=None, help="CSV de salida por tesela")
    ap.add_argument("--overwrite", action="store_true",
                    help="Permitir reemplazar un --output existente")
    args = ap.parse_args()

    import geopandas as gpd

    tiles_p = Path(args.tiles) if args.tiles else pick("site_summary_tiles.geojson")
    trees_p = Path(args.trees) if args.trees else pick(LEVEL_FILES[args.level])
    if args.tiles and not tiles_p.exists():
        sys.exit(f"error: no existe --tiles {tiles_p}")
    if args.trees and not trees_p.exists():
        sys.exit(f"error: no existe --trees {trees_p} "
                 f"(para --level {args.level} el nombre esperado es "
                 f"{LEVEL_FILES[args.level]})")
    if args.output and Path(args.output).exists() and not args.overwrite:
        sys.exit(f"error: {args.output} ya existe; pasa --overwrite")

    tiles = read_layer(gpd, tiles_p)
    trees = read_layer(gpd, trees_p)

    missing = [c for c in ("tile", *BASE_COLS) if c not in tiles.columns]
    if missing:
        sys.exit(f"error: {tiles_p} sin columnas {missing}")
    if "predicted_species" not in trees.columns:
        sys.exit(f"error: {trees_p} sin columna 'predicted_species'; "
                 f"columnas: {list(trees.columns)}")

    joined = gpd.sjoin(trees, tiles[["tile", "geometry"]], how="left",
                       predicate="within")
    fuera = int(joined["tile"].isna().sum())
    if fuera:
        joined = joined[joined["tile"].notna()]

    base_cols = [c for c in BASE_COLS if c in tiles.columns]
    base = tiles.set_index("tile")[base_cols]
    extra = [c for c in OPTIONAL_BASE if c in tiles.columns]
    grp = (joined.groupby(["tile", "predicted_species"]).size()
           .unstack(fill_value=0).sort_index())
    clases = sorted(grp.columns)
    out = base.join(grp).reset_index()
    for c in extra:
        if c not in out.columns:
            out[c] = tiles.set_index("tile")[c].reindex(out["tile"]).values

    n_tiles = len(out)
    print(f"nivel: {args.level}  teselas: {n_tiles}  arboles: {len(trees)}")
    print(trees["predicted_species"].value_counts().to_string())
    print(f"densidad media [ind/ha]: {out['densidad_ind_ha'].mean():.1f}  "
          f"cobertura mediana [%]: {out['coverage_pct_net'].median():.1f}")

    avisos = []
    if fuera:
        avisos.append(f"{fuera} arboles caen fuera de toda tesela y no se contaron")
    if "coverage_pct_net" in out.columns:
        sobre = out[out["coverage_pct_net"] > COVERAGE_WARN]
        if len(sobre):
            avisos.append(f"{len(sobre)}/{n_tiles} teselas con cobertura neta >"
                          f"{COVERAGE_WARN:.0f}% (copas solapadas, max "
                          f"{sobre['coverage_pct_net'].max():.1f}%)")
    descuadre = out[(out[clases].sum(axis=1) != out["n_individuos"])]
    if len(descuadre):
        avisos.append(f"{len(descuadre)}/{n_tiles} teselas donde la suma de clases "
                      f"no coincide con n_individuos")
    if avisos:
        print("\nAVISOS:")
        for a in avisos:
            print(f"  - {a}")

    cols = ["tile", "n_individuos", "densidad_ind_ha", "coverage_pct_net"] + clases
    print()
    print(out[cols].to_string(index=False))

    if args.output:
        out_p = Path(args.output)
        if out_p.parent and not out_p.parent.exists():
            out_p.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(out_p, index=False)
        print(f"\nescrito: {out_p} ({len(out)} filas, {len(out.columns)} columnas)")


if __name__ == "__main__":
    main()
