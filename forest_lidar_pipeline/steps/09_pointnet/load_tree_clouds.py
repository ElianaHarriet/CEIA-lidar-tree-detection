from __future__ import annotations

import logging
import sys
from collections import defaultdict
from pathlib import Path

import laspy
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timestamps import pin_las_header

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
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


def _get_field(chunk, name: str, default=None):
    dims = {d.name for d in chunk.point_format.dimensions}
    if name in dims:
        return np.asarray(chunk[name])
    return default


def extract_tree_points(tile_path: str, tree_id: int) -> np.ndarray:
    buffers: list[np.ndarray] = []
    with laspy.open(tile_path) as f:
        for chunk in f.chunk_iterator(1_000_000):
            tids = np.asarray(chunk["treeID"])
            mask = tids == tree_id
            if mask.any():
                n = int(mask.sum())
                out = np.empty(n, dtype=_OUTPUT_DTYPE)
                out["X"] = np.asarray(chunk["X"])[mask]
                out["Y"] = np.asarray(chunk["Y"])[mask]
                out["Z"] = np.asarray(chunk["Z"])[mask]
                out["treeID"] = tree_id

                hag = _get_field(chunk, "HeightAboveGround")
                out["HeightAboveGround"] = hag[mask] if hag is not None else 0.0

                red = _get_field(chunk, "red")
                out["red"] = red[mask] if red is not None else 0
                green = _get_field(chunk, "green")
                out["green"] = green[mask] if green is not None else 0
                blue = _get_field(chunk, "blue")
                out["blue"] = blue[mask] if blue is not None else 0
                buffers.append(out)
    if buffers:
        return np.concatenate(buffers)
    return np.empty(0, dtype=_OUTPUT_DTYPE)


_EXTRA_DIMS = [
    ("HeightAboveGround", "f8"),
    ("treeID", "i8"),
]


def _write_laz(path: Path, points: np.ndarray) -> None:
    header = laspy.LasHeader(point_format=7, version="1.4")
    header.scales = [0.001, 0.001, 0.001]
    header.offsets = [0.0, 0.0, 0.0]
    pin_las_header(header)

    for name, dtype in _EXTRA_DIMS:
        header.add_extra_dim(laspy.ExtraBytesParams(name=name, type=np.dtype(dtype)))

    record = laspy.ScaleAwarePointRecord.zeros(len(points), header=header)
    for field in points.dtype.names:
        setattr(record, field, points[field])
    with laspy.open(path, mode="w", header=header) as writer:
        writer.write_points(record)


def extract_labeled_tree_clouds(
    tile_dir: str, fold_path: str, output_dir: str
) -> None:
    # NOTE: treeID 1932 has 2 label rows (SCLO + CAPA) in fold_assignments.csv.
    # Only one LAZ is written per treeID. The PointNet++ DataLoader must handle
    # this multi-label case by loading the cloud once and associating both species.
    tile_dir = Path(tile_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    folds = pd.read_csv(fold_path)
    labeled = folds[folds["Especie"].notna()]
    target_id_set = set(labeled["treeID"].unique())
    target_id_arr = np.array(list(target_id_set))
    logger.info("Extracting %d labeled trees", len(target_id_set))

    tree_buffers: dict[int, list[np.ndarray]] = defaultdict(list)

    for laz_path in sorted(tile_dir.glob("*.laz")):
        with laspy.open(laz_path) as f:
            for chunk in f.chunk_iterator(1_000_000):
                tids = np.asarray(chunk["treeID"])
                unique_in_chunk = np.unique(tids)
                present = unique_in_chunk[np.isin(unique_in_chunk, target_id_arr)]
                for tid in present:
                    mask = tids == tid
                    if mask.any():
                        n = int(mask.sum())
                        pts = np.empty(n, dtype=_OUTPUT_DTYPE)
                        pts["X"] = np.asarray(chunk["X"])[mask]
                        pts["Y"] = np.asarray(chunk["Y"])[mask]
                        pts["Z"] = np.asarray(chunk["Z"])[mask]
                        pts["treeID"] = tid
                        hag = _get_field(chunk, "HeightAboveGround")
                        pts["HeightAboveGround"] = hag[mask] if hag is not None else 0.0
                        red = _get_field(chunk, "red")
                        pts["red"] = red[mask] if red is not None else 0
                        green = _get_field(chunk, "green")
                        pts["green"] = green[mask] if green is not None else 0
                        blue = _get_field(chunk, "blue")
                        pts["blue"] = blue[mask] if blue is not None else 0
                        tree_buffers[tid].append(pts)

    wrote = 0
    for tid, chunks in tree_buffers.items():
        if not chunks:
            logger.warning("treeID %d: no points found", tid)
            continue
        points = np.concatenate(chunks)
        out_path = output_dir / f"{tid}.laz"
        _write_laz(out_path, points)
        wrote += 1

    logger.info("Wrote %d/%d tree clouds to %s", wrote, len(target_id_set), output_dir)


def main(argv: list[str] | None = None) -> None:
    import argparse
    parser = argparse.ArgumentParser(
        description="Extract per-tree point clouds from segmented LAZ tiles"
    )
    parser.add_argument("--tile-dir", required=True)
    parser.add_argument("--fold-path", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args(argv)
    extract_labeled_tree_clouds(args.tile_dir, args.fold_path, args.output_dir)


if __name__ == "__main__":
    main()
