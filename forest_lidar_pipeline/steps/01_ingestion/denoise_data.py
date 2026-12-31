"""
Denoise: Outlier removal and Z-range filtering for LiDAR tiles.

Reads tiles from data/01_raw_tiles/, applies:
  1. Statistical outlier filter (PDAL filters.outlier)
  2. Optional Z-range clip (PDAL filters.range) — solo si params.yaml
     define denoise.z_min y denoise.z_max; si no, se omite.
Writes cleaned tiles to data/03_interim/cleaned_tiles/.
"""

import json
import logging
import sys
from pathlib import Path

import pdal
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timestamps import pdal_las_header_opts

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

PARAMS_PATH = Path("params.yaml")


def _cleanup_enabled() -> bool:
    if not PARAMS_PATH.exists():
        return False
    with PARAMS_PATH.open() as f:
        raw = yaml.safe_load(f) or {}
    return bool(raw.get("pipeline", {}).get("cleanup_intermediate", False))


def _load_z_limits() -> tuple[float | None, float | None]:
    """Lee denoise.z_min / denoise.z_max de params.yaml.

    El clip de Z solo se aplica si ESTAN LOS DOS valores. Si la seccion
    no existe, alguno es null, o params.yaml no esta, se corre sin clip:
    un clip fijo tipo [-10, 100] solo sirve para alturas relativas y
    borraba el 100% de los puntos de vuelos con altitud absoluta
    (p. ej. > 100 m sobre el elipsoide).
    """
    if not PARAMS_PATH.exists():
        return None, None
    with PARAMS_PATH.open() as f:
        raw = yaml.safe_load(f) or {}
    cfg = raw.get("denoise") or {}
    z_min = cfg.get("z_min")
    z_max = cfg.get("z_max")
    if z_min is None or z_max is None:
        return None, None
    return float(z_min), float(z_max)


def _delete_laz(directory: Path) -> None:
    deleted = 0
    for p in directory.glob("*.laz"):
        try:
            p.unlink()
            deleted += 1
        except OSError as exc:
            logger.warning("Cleanup: failed to delete %s: %s", p, exc)
    logger.info("Cleanup: deleted %d LAZ tile(s) from %s", deleted, directory)


def remove_outliers(input_path: Path, output_path: Path,
                    mean_k: int = 8, multiplier: float = 3.0,
                    z_min: float | None = None, z_max: float | None = None) -> int:
    """
    Remove statistical outliers and (optionally) clip Z range from a single LiDAR tile.

    Args:
        input_path:  Source .laz tile.
        output_path: Destination .laz tile (cleaned).
        mean_k:      Number of nearest neighbours for statistical filter.
        multiplier:  Std-dev multiplier for outlier threshold.
        z_min:       Minimum valid Z value (metres). None = sin limite inferior.
        z_max:       Maximum valid Z value (metres). None = sin limite superior.
                     El filtro de Z solo se aplica si z_min y z_max estan ambos
                     seteados (ver _load_z_limits): un rango fijo no es portable
                     entre vuelos con altitudes relativas y absolutas.

    Returns:
        Number of points written to the output tile.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    pipeline_def = [
        {"type": "readers.las", "filename": str(input_path)},
        {
            "type": "filters.outlier",
            "method": "statistical",
            "mean_k": mean_k,
            "multiplier": multiplier,
        },
    ]
    if z_min is not None and z_max is not None:
        pipeline_def.append(
            {
                "type": "filters.range",
                "limits": f"Z[{z_min}:{z_max}]",
            }
        )
    pipeline_def.append(
        {
            "type": "writers.las",
            "filename": str(output_path),
            "compression": "laszip",
            "extra_dims": "all",
            **pdal_las_header_opts(),  # creation date/software fijos -> md5 estable
        }
    )

    pipeline = pdal.Pipeline(json.dumps(pipeline_def))
    n_points = pipeline.execute()
    return n_points


def main():
    input_dir = Path("data/01_raw_tiles")
    output_dir = Path("data/03_interim/cleaned_tiles")

    tiles = sorted(input_dir.glob("*.laz"))
    if not tiles:
        logger.error("No .laz tiles found in %s", input_dir)
        sys.exit(1)

    logger.info("Found %d tiles to denoise", len(tiles))
    z_min, z_max = _load_z_limits()
    if z_min is None:
        logger.info("Sin clip de Z (denoise.z_min/z_max no seteados en params.yaml)")
    else:
        logger.info("Clip de Z: [%s, %s]", z_min, z_max)
    total_in = 0
    total_out = 0

    for tile_path in tiles:
        out_path = output_dir / tile_path.name
        logger.info("Processing: %s", tile_path.name)
        try:
            n = remove_outliers(tile_path, out_path, z_min=z_min, z_max=z_max)
            total_out += n
            logger.info("  -> %d points written", n)
        except Exception as exc:
            logger.error("Failed on %s: %s", tile_path.name, exc)
            raise

    logger.info("Denoise complete. Input tiles: %d | Output points: %d",
                len(tiles), total_out)

    report_path = Path("data/06_reporting/denoise_report.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w") as f:
        json.dump(
            {
                "tiles_processed": len(tiles),
                "total_output_points": total_out,
                "input_dir": str(input_dir),
                "output_dir": str(output_dir),
            },
            f,
            indent=2,
        )
    logger.info("Denoise report written to %s", report_path)

    if _cleanup_enabled():
        _delete_laz(input_dir)


if __name__ == "__main__":
    main()