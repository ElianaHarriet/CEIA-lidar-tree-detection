"""Inspect all available data sources for a single tree.

Modos de uso:

  1) Árbol de referencia (por ID en Copa/Arboles):
       uv run python scripts/python/inspect_tree.py --arbol-id 48
       uv run python scripts/python/inspect_tree.py --arbol-id 48 --export-figure

  2) Árbol segmentado (por treeID global del pipeline):
       uv run python scripts/python/inspect_tree.py --tree-id 1234
       uv run python scripts/python/inspect_tree.py --tree-id 1234 --no-fig
"""

from __future__ import annotations

import argparse
import importlib
import json
from pathlib import Path
import sys

import geopandas as gpd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

cc = importlib.import_module("steps.01_ingestion.consistency_check")

COPA_PATH = cc.COPA_PATH
ARBOLES_PATH = cc.ARBOLES_PATH
TILES_DIR = cc.TILES_DIR
REPORT_PATH = cc.OUTPUT_PATH

ARBOLES_ID_COL = cc.ARBOLES_ID_COL
_copa_id_col = cc._copa_id_col

from scripts.python.inspect_tree_helpers import (  # noqa: E402
    DEFAULT_BUFFER_M,
    DEFAULT_FIGURES_DIR,
    _empty_lidar_stats,
    _nearest_crown_info,
    _serialize_geometry,
    _serialize_properties,
    export_tree_figure as _export_tree_figure,
)
from scripts.python.inspect_tree_lidar import _compute_lidar_stats  # noqa: E402


def _load_report(report_path: Path) -> dict | None:
    if not report_path.exists():
        return None
    with open(report_path, encoding="utf-8") as fh:
        return json.load(fh)


def _report_id_list(report: dict, preferred_key: str, legacy_key: str) -> list[str]:
    recon = report.get("summary", {}).get("id_reconciliation", {})
    return [str(value) for value in recon.get(preferred_key, recon.get(legacy_key, []))]


def _extract_consistency_context(arbol_id: str, report: dict | None) -> dict:
    if report is None:
        return {
            "report_available": False,
            "tree_in_report": False,
            "tree_status": None,
            "flags": [],
            "dataset_status": None,
            "listed_in_copa_only_ids": False,
            "listed_in_arboles_only_ids": False,
            "entry": None,
        }

    dataset_status = report.get("status")
    if isinstance(dataset_status, dict):
        dataset_status = dataset_status.get("dataset", {}).get(
            "overall", dataset_status.get("overall")
        )

    entry = next(
        (item for item in report.get("per_crown", []) if str(item.get("arbol_id")) == arbol_id),
        None,
    )

    copa_only_ids = _report_id_list(report, "copa_only_ids", "copa_only")
    arboles_only_ids = _report_id_list(report, "arboles_only_ids", "arboles_only")

    return {
        "report_available": True,
        "tree_in_report": entry is not None,
        "tree_status": entry.get("status") if entry else None,
        "flags": entry.get("flags", []) if entry else [],
        "dataset_status": dataset_status,
        "listed_in_copa_only_ids": arbol_id in copa_only_ids,
        "listed_in_arboles_only_ids": arbol_id in arboles_only_ids,
        "entry": entry,
    }


def export_tree_figure(
    arbol_id: str,
    *,
    copa_path: Path = COPA_PATH,
    arboles_path: Path = ARBOLES_PATH,
    figure_path: Path | None = None,
    point_buffer_m: float = DEFAULT_BUFFER_M,
) -> dict:
    """Export a contextual PNG for a tree when at least one geometry is available."""
    copa = gpd.read_file(copa_path)
    arboles = gpd.read_file(arboles_path)
    copa_id_col = _copa_id_col(copa)
    return _export_tree_figure(
        str(arbol_id), copa=copa, arboles=arboles, copa_id_col=copa_id_col,
        figure_path=figure_path, point_buffer_m=point_buffer_m,
    )


def inspect_tree(
    arbol_id: str,
    copa_path: Path = COPA_PATH,
    arboles_path: Path = ARBOLES_PATH,
    tiles_dir: Path = TILES_DIR,
    report_path: Path = REPORT_PATH,
    point_buffer_m: float = DEFAULT_BUFFER_M,
) -> dict:
    """Return a consolidated view for a single tree ID across all sources."""
    arbol_id = str(arbol_id)
    copa = gpd.read_file(copa_path)
    arboles = gpd.read_file(arboles_path)
    copa_id_col = _copa_id_col(copa)

    arbol_match = arboles[arboles[ARBOLES_ID_COL].astype(str) == arbol_id]
    copa_match = copa[copa[copa_id_col].astype(str) == arbol_id]
    arbol_row = arbol_match.iloc[0] if not arbol_match.empty else None
    copa_row = copa_match.iloc[0] if not copa_match.empty else None

    if arbol_row is None and copa_row is None:
        raise ValueError(f"Tree ID {arbol_id} not found in Arboles or Copa")

    report = _load_report(report_path)
    consistency = _extract_consistency_context(arbol_id, report)
    copa_geometry = copa_row.geometry if copa_row is not None else None
    arbol_geometry = arbol_row.geometry if arbol_row is not None else None
    base_geometry = copa_geometry if copa_geometry is not None else arbol_geometry

    if base_geometry is None:
        lidar_stats = _empty_lidar_stats("missing_geometry")
    else:
        if copa_geometry is not None:
            search_geometry = base_geometry
            lidar_source = "crown_polygon"
            buffer_used_m = None
        else:
            search_geometry = base_geometry.buffer(point_buffer_m)
            lidar_source = "point_buffer"
            buffer_used_m = point_buffer_m
        lidar_stats = _compute_lidar_stats(search_geometry, tiles_dir)
        lidar_stats["source"] = lidar_source
        lidar_stats["buffer_used_m"] = buffer_used_m
        lidar_stats["search_geometry"] = _serialize_geometry(search_geometry)

    nearest_crown = None
    if arbol_geometry is not None and copa_row is None:
        nearest_crown = _nearest_crown_info(arbol_geometry, copa, arbol_id)

    return {
        "arbol_id": arbol_id,
        "found_in": {
            "arboles": arbol_row is not None,
            "copa": copa_row is not None,
            "consistency_report": consistency["tree_in_report"],
        },
        "arboles": {
            "properties": _serialize_properties(arbol_row) if arbol_row is not None else None,
            "geometry": _serialize_geometry(arbol_row.geometry) if arbol_row is not None else None,
        },
        "copa": {
            "properties": _serialize_properties(copa_row) if copa_row is not None else None,
            "geometry": _serialize_geometry(copa_row.geometry) if copa_row is not None else None,
        },
        "consistency": consistency,
        "lidar": lidar_stats,
        "nearest_crown": nearest_crown,
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inspect all available data for a tree ID")
    parser.add_argument("--arbol-id", default=None, help="Árbol de referencia ID (Copa/Arboles)")
    parser.add_argument("--tree-id", type=int, default=None,
                        help="Árbol segmentado: treeID global del pipeline")
    parser.add_argument("--no-fig", action="store_true",
                        help="Omitir generación de figura (solo modo --tree-id)")
    parser.add_argument("--copa-path", type=Path, default=COPA_PATH)
    parser.add_argument("--arboles-path", type=Path, default=ARBOLES_PATH)
    parser.add_argument("--tiles-dir", type=Path, default=TILES_DIR)
    parser.add_argument("--report-path", type=Path, default=REPORT_PATH)
    parser.add_argument("--point-buffer-m", type=float, default=DEFAULT_BUFFER_M,
                        help="Buffer radius in meters when the tree has no crown polygon")
    parser.add_argument("--export-figure", action="store_true",
                        help="Export a PNG figure for the inspected tree when geometry is available")
    parser.add_argument("--figure-path", type=Path, default=None,
                        help="Optional output PNG path")
    return parser


def main() -> None:
    args = _build_parser().parse_args()

    if args.tree_id is not None:
        from scripts.python.inspect_segmented_tree import inspect_segmented_tree  # noqa: PLC0415
        result = inspect_segmented_tree(
            tree_id=args.tree_id,
            export_figure=not args.no_fig,
            figure_path=args.figure_path,
        )
    elif args.arbol_id is not None:
        result = inspect_tree(
            arbol_id=args.arbol_id,
            copa_path=args.copa_path,
            arboles_path=args.arboles_path,
            tiles_dir=args.tiles_dir,
            report_path=args.report_path,
            point_buffer_m=args.point_buffer_m,
        )
        if args.export_figure:
            result["figure"] = export_tree_figure(
                arbol_id=args.arbol_id,
                copa_path=args.copa_path,
                arboles_path=args.arboles_path,
                figure_path=args.figure_path,
                point_buffer_m=args.point_buffer_m,
            )
    else:
        print("Error: se requiere --arbol-id o --tree-id", file=sys.stderr)
        _build_parser().print_help()
        sys.exit(1)

    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
