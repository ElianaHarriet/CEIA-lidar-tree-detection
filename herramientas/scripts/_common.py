"""Definiciones compartidas por las herramientas CLI de herramientas/.

Existe para que las rutas, el EPSG, la taxonomia y la paleta de colores tengan
una sola definicion. Antes cada script repetia literales como
"forest_lidar_pipeline/data/06_reporting", y ya se habian desincronizado: el
nombre de la capa era "predictions" en unos scripts y "subset" en otros, y los
colores de grupo no coincidian con los del estilo de QGIS.

Importar este modulo no debe arrastrar dependencias de terceros: --help tiene
que funcionar en un interprete limpio. Por eso yaml se importa adentro de la
funcion que lo necesita.
"""
import sys
from pathlib import Path

# Raiz del repo: dos niveles arriba de este archivo
# (herramientas/scripts/_common.py -> herramientas -> repo).
REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# Sistema de coordenadas. Todos los productos del pipeline usan el mismo, asi
# que el bbox de export_subset y los recalculos de CRS pueden asumirlo.
TARGET_EPSG = 5346
TARGET_CRS_NAME = "Argentina 4 (SA continental 4)"

# Subdirectorios de datos. Todos se resuelven contra REPO_ROOT, no contra el
# directorio de trabajo, para que los scripts funcionen desde cualquier lado.
DATA_ROOT = REPO_ROOT / "forest_lidar_pipeline" / "data"
RPT = DATA_ROOT / "06_reporting"
FEAT = DATA_ROOT / "04_features"

TAXONOMY_FILE = (
    REPO_ROOT / "forest_lidar_pipeline" / "config" / "taxonomy.yaml"
)

# GeoPackage de predicciones por nivel. Mismo esquema de columnas.
PRED_GPKG = {
    "grupo": RPT / "species_predictions.gpkg",
    "especie": RPT / "species_predictions_especie.gpkg",
}
PRED_LAYER = "predictions"

TREE_FEATURES = FEAT / "tree_features.parquet"

# Cruce entre el inventario de campo (Arboles.shp) y los arboles segmentados.
# Lo produce la etapa de site_summary y lo consumen field_disagreements.py.
SPATIAL_JOIN = RPT / "spatial_join.csv"
CAMPO_SHAPE = DATA_ROOT / "02_external" / "Arboles" / "Arboles.shp"

# Asignacion train/test de los 38 arboles etiquetados. Necesaria para no confundir
# accuracy de entrenamiento con accuracy real: las predicciones desplegadas salen
# de un modelo entrenado sobre esos mismos 38 arboles.
HOLDOUT_ASSIGN = RPT / "holdout_assignments.csv"

# Paleta canonica de grupos. Antes vivia duplicada: render_productos.py tenia
# una version oscura pensada para impresion y el .qml de QGIS otra (Material
# Design). Ahora la de impresion es la unica definicion y el .qml se genero
# desde aca, asi que el mapa impreso y el de QGIS muestran los mismos grupos.
GRUPO_COLORS = {
    "Dominante": "#1a6b3c",
    "Codominante": "#c1660f",
}

# Orden de los grupos segun taxonomy.yaml, para que las barras y las
# leyendas no reordenen los grupos entre corridas.
GRUPO_ORDEN = ["Dominante", "Codominante"]


def load_taxonomy():
    """Lee taxonomy.yaml, la fuente de verdad de grupos y familias.

    HU7 agrupa por habito/ecologia y no por familia porque en este dataset
    las 5 especies caen en 4 familias (ANCO y CAPA comparten Fabaceae), asi
    que clasificar por familia apenas reduce una clase.
    """
    try:
        import yaml
    except ImportError:
        sys.exit("error: falta pyyaml (uv run --with pyyaml ...)")
    if not TAXONOMY_FILE.exists():
        sys.exit(f"error: no existe {TAXONOMY_FILE}")
    with open(TAXONOMY_FILE) as fh:
        return yaml.safe_load(fh)


def grupo_de_especie(codigo, taxonomy=None):
    """Devuelve el grupo ecologico de un codigo de especie (HAIM -> Dominante)."""
    tax = taxonomy if taxonomy is not None else load_taxonomy()
    grupos = tax.get("species_to_group") or {}
    if codigo not in grupos:
        sys.exit(f"error: especie desconocida en taxonomy.yaml: {codigo}")
    return grupos[codigo]


def especies_de_grupo(grupo, taxonomy=None):
    """Devuelve los codigos de especie de un grupo, en el orden de taxonomy.yaml."""
    tax = taxonomy if taxonomy is not None else load_taxonomy()
    miembros = (tax.get("group_members") or {}).get(grupo)
    if not miembros:
        sys.exit(f"error: grupo desconocido en taxonomy.yaml: {grupo}")
    return list(miembros)
