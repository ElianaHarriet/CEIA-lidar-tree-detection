from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timestamps import pin_gpkg_last_change

logger = logging.getLogger(__name__)


def export_predictions(
    predictions_path: str | Path,
    geometries_path: str | Path,
    output_path: str | Path,
) -> dict[str, Any]:
    preds = pd.read_csv(predictions_path)
    geo = gpd.read_file(str(geometries_path), layer="apices")

    if geo.crs is None:
        raise ValueError("Geometries have no CRS defined")
    if not geo.crs.is_projected:
        raise ValueError(
            f"Geometries CRS is geographic (EPSG:{geo.crs.to_epsg()}), "
            "expected projected CRS with meter units"
        )

    merged = geo.merge(preds, on="treeID", how="inner")
    if len(merged) == 0:
        logger.warning("No matching treeIDs between predictions and geometries")

    gdf = gpd.GeoDataFrame(merged, geometry="geometry", crs=geo.crs)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(str(output_path), layer="predictions", driver="GPKG")
    pin_gpkg_last_change(output_path)
    logger.info("Exported predictions to %s (%d trees)", output_path, len(gdf))

    return {"n_trees": len(gdf), "output_path": str(output_path)}


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(
        description="Export predictions as GeoPackage/GeoJSON",
    )
    parser.add_argument("--predictions-path", required=True)
    parser.add_argument("--geometries-path", required=True)
    parser.add_argument("--output-path", required=True)
    args = parser.parse_args(argv)

    export_predictions(
        predictions_path=args.predictions_path,
        geometries_path=args.geometries_path,
        output_path=args.output_path,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    main()
