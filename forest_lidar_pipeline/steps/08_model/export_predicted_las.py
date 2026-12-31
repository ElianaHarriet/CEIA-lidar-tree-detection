from __future__ import annotations

import json
import logging
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import laspy
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timestamps import pin_las_header

logger = logging.getLogger(__name__)

_OUTPUT_DTYPE = np.dtype([
    ("X", "f8"),
    ("Y", "f8"),
    ("Z", "f8"),
    ("treeID", "i8"),
    ("HeightAboveGround", "f8"),
    ("red", "u2"),
    ("green", "u2"),
    ("blue", "u2"),
])

_EXTRA_DIMS = [
    ("HeightAboveGround", "f8"),
    ("treeID", "i8"),
    ("species_pred", "u4"),
]


def _get_field(chunk, name: str, default=None):
    dims = {d.name for d in chunk.point_format.dimensions}
    if name in dims:
        return np.asarray(chunk[name])
    return default


def _write_labeled_laz(path: Path, points: np.ndarray, species_idx: int) -> None:
    header = laspy.LasHeader(point_format=7, version="1.4")
    header.scales = [0.001, 0.001, 0.001]
    header.offsets = [0.0, 0.0, 0.0]
    pin_las_header(header)

    for name, dtype in _EXTRA_DIMS:
        header.add_extra_dim(laspy.ExtraBytesParams(name=name, type=np.dtype(dtype)))

    record = laspy.ScaleAwarePointRecord.zeros(len(points), header=header)
    for field in points.dtype.names:
        setattr(record, field, points[field])
    setattr(record, "species_pred", np.full(len(points), species_idx, dtype=np.uint32))

    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(record)


def export_predicted_las(
    tile_dir: str | Path,
    predictions_path: str | Path,
    output_dir: str | Path,
) -> dict[str, Any]:
    tile_dir = Path(tile_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    preds = pd.read_csv(predictions_path)
    species_names = sorted(preds["predicted_species"].unique())
    species_to_idx = {s: i for i, s in enumerate(species_names)}
    pred_map = dict(zip(preds["treeID"], preds["predicted_species"]))

    mapping_path = output_dir / "species_mapping.json"
    with open(mapping_path, "w") as f:
        json.dump(species_to_idx, f, indent=2)

    tree_buffers: dict[int, list[np.ndarray]] = defaultdict(list)
    pred_tids = np.asarray(sorted(pred_map.keys()), dtype=np.int64)

    for laz_path in sorted(tile_dir.glob("*.laz")):
        with laspy.open(laz_path) as f:
            for chunk in f.chunk_iterator(1_000_000):
                tids = np.asarray(chunk["treeID"])
                present = np.intersect1d(tids, pred_tids)
                for tid in present:
                    mask = tids == tid
                    n = int(mask.sum())
                    out = np.empty(n, dtype=_OUTPUT_DTYPE)
                    out["X"] = np.asarray(chunk["X"])[mask]
                    out["Y"] = np.asarray(chunk["Y"])[mask]
                    out["Z"] = np.asarray(chunk["Z"])[mask]
                    out["treeID"] = tid

                    hag = _get_field(chunk, "HeightAboveGround")
                    out["HeightAboveGround"] = hag[mask] if hag is not None else 0.0

                    red = _get_field(chunk, "red")
                    out["red"] = red[mask] if red is not None else 0
                    green = _get_field(chunk, "green")
                    out["green"] = green[mask] if green is not None else 0
                    blue = _get_field(chunk, "blue")
                    out["blue"] = blue[mask] if blue is not None else 0

                    tree_buffers[tid].append(out)

    wrote = 0
    for tid, chunks in tree_buffers.items():
        if not chunks:
            logger.warning("treeID %d: no points found", tid)
            continue
        points = np.concatenate(chunks)
        species_name = pred_map.get(tid, "UNKN")
        species_idx = species_to_idx.get(species_name, 9999)
        out_path = output_dir / f"{tid}.laz"
        _write_labeled_laz(out_path, points, species_idx)
        wrote += 1

    logger.info("Wrote %d labeled tree LAS files to %s", wrote, output_dir)

    return {"n_trees": wrote, "output_dir": str(output_dir)}


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(
        description="Export per-tree LAS with species labels",
    )
    parser.add_argument("--tile-dir", required=True)
    parser.add_argument("--predictions-path", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)

    export_predicted_las(
        tile_dir=args.tile_dir,
        predictions_path=args.predictions_path,
        output_dir=args.output_dir,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    main()
