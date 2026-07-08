from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import pandas as pd

logger = logging.getLogger(__name__)


def _validate_crs(gdf: gpd.GeoDataFrame, name: str) -> None:
    if gdf.crs is None:
        raise ValueError(f"{name} has no CRS defined")
    if not gdf.crs.is_projected:
        raise ValueError(
            f"{name} CRS is geographic (EPSG:{gdf.crs.to_epsg()}), "
            "expected projected CRS with meter units"
        )


def spatial_join(
    labels_gdf: gpd.GeoDataFrame,
    apices_gdf: gpd.GeoDataFrame,
    max_distance_m: float = 5.0,
) -> pd.DataFrame:
    if len(labels_gdf) == 0:
        return pd.DataFrame(columns=["Arbol", "Especie", "treeID", "distance_m"])

    _validate_crs(labels_gdf, "labels")
    _validate_crs(apices_gdf, "apices")

    if labels_gdf.crs != apices_gdf.crs:
        apices_gdf = apices_gdf.to_crs(labels_gdf.crs)

    rows: list[dict] = []
    for _, label_row in labels_gdf.iterrows():
        if label_row.geometry is None or label_row.geometry.is_empty:
            logger.warning("Skipping Arbol %s: null geometry", label_row.get("Arbol"))
            rows.append(
                {
                    "Arbol": label_row.get("Arbol"),
                    "Especie": None,
                    "treeID": -1,
                    "distance_m": None,
                }
            )
            continue
        distances = apices_gdf.distance(label_row.geometry)
        min_dist = distances.min()
        if min_dist <= max_distance_m:
            closest_idx = distances.idxmin()
            rows.append(
                {
                    "Arbol": label_row.get("Arbol"),
                    "Especie": label_row.get("Especie"),
                    "treeID": int(apices_gdf.loc[closest_idx, "treeID"]),
                    "distance_m": round(float(min_dist), 3),
                }
            )
        else:
                rows.append(
                    {
                        "Arbol": label_row.get("Arbol"),
                        "Especie": None,
                        "treeID": -1,
                        "distance_m": round(float(min_dist), 3),
                    }
                )

    return pd.DataFrame(rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--labels-path", required=True)
    parser.add_argument("--apices-path", required=True)
    parser.add_argument("--output-path", required=True)
    parser.add_argument("--max-distance-m", type=float, default=5.0)
    args = parser.parse_args()

    labels_gdf = gpd.read_file(args.labels_path)
    apices_gdf = gpd.read_file(args.apices_path, layer="apices")

    result = spatial_join(labels_gdf, apices_gdf, max_distance_m=args.max_distance_m)

    output_path = Path(args.output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_path, index=False)
    matched = int(result["treeID"].notna().sum())
    total = len(result)
    logger.info("Spatial join complete: %d/%d labels matched, saved to %s", matched, total, output_path)
