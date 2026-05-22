"""Batch inspection: run inspect_tree for a list of treeIDs in sequence.

Usage:
    uv run python scripts/python/batch_inspect_trees.py --tree-ids 100 200 300
    uv run python scripts/python/batch_inspect_trees.py --random 10 --seed 42
    uv run python scripts/python/batch_inspect_trees.py --random 10 --no-fig
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.python.inspect_segmented_tree import inspect_segmented_tree  # noqa: E402

OUT_DIR = PROJECT_ROOT / "outputs" / "figures" / "tree_inspection"
GPKG_PATH = PROJECT_ROOT / "data" / "06_reporting" / "trees.gpkg"


def _random_tree_ids(n: int, seed: int | None) -> list[int]:
    import geopandas as gpd
    apices = gpd.read_file(GPKG_PATH, layer="apices")
    all_ids = sorted(apices["treeID"].tolist())
    rng = random.Random(seed)
    return sorted(rng.sample(all_ids, min(n, len(all_ids))))


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch tree inspection")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--tree-ids", type=int, nargs="+", metavar="ID", help="Explicit list of treeIDs")
    group.add_argument("--random", type=int, metavar="N", help="Pick N random treeIDs from trees.gpkg")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument("--no-fig", action="store_true", help="Skip figure generation")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR, help="Output directory for JSON and PNG files")
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.random:
        tree_ids = _random_tree_ids(args.random, args.seed)
        print(f"Sampled treeIDs (seed={args.seed}): {tree_ids}", file=sys.stderr)
    else:
        tree_ids = args.tree_ids

    summary = {"total": len(tree_ids), "ok": [], "err": []}

    for tree_id in tree_ids:
        fig_path = out_dir / f"tree_{tree_id}.png"
        json_path = out_dir / f"tree_{tree_id}.json"
        print(f"[{tree_ids.index(tree_id)+1}/{len(tree_ids)}] treeID={tree_id}…", file=sys.stderr)
        try:
            result = inspect_segmented_tree(
                tree_id=tree_id,
                export_figure=not args.no_fig,
                figure_path=fig_path if not args.no_fig else None,
            )
            json_path.write_text(json.dumps(result, indent=2, ensure_ascii=False))
            summary["ok"].append(tree_id)
            print(f"  OK  → {json_path.name}", file=sys.stderr)
        except Exception as exc:
            summary["err"].append({"id": tree_id, "error": str(exc)})
            print(f"  ERR → {exc}", file=sys.stderr)

    # Write summary
    summary_path = out_dir / "batch_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
