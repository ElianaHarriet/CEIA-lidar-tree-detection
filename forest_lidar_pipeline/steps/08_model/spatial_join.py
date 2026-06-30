from __future__ import annotations

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point


def spatial_join(
    labels_gdf: gpd.GeoDataFrame,
    apices_gdf: gpd.GeoDataFrame,
    max_distance_m: float = 5.0,
) -> pd.DataFrame:
    if len(labels_gdf) == 0:
        return pd.DataFrame(columns=["Arbol", "Especie", "treeID", "distance_m"])

    if labels_gdf.crs != apices_gdf.crs:
        apices_gdf = apices_gdf.to_crs(labels_gdf.crs)

    rows: list[dict] = []
    for _, label_row in labels_gdf.iterrows():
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
                    "treeID": None,
                    "distance_m": round(float(min_dist), 3),
                }
            )

    return pd.DataFrame(rows)
