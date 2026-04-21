"""Cleanup stage: delete classified LAZ tiles after all downstream stages complete.

This stage runs ONLY after normalize_heights, generate_dtm and generate_dsm have
all finished, ensuring no consumer of classified_tiles is still running.

Controlled by params.yaml → pipeline.cleanup_intermediate.
Writes a sentinel report to data/06_reporting/cleanup_classified_report.json.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import yaml

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
logger = logging.getLogger(__name__)

CLASSIFIED_DIR = Path("data/04_features/classified_tiles")
PARAMS_PATH = Path("params.yaml")
OUTPUT_REPORT = Path("data/06_reporting/cleanup_classified_report.json")


def load_cleanup_param(params_path: Path = PARAMS_PATH) -> bool:
    if not params_path.exists():
        return False
    with params_path.open() as f:
        raw = yaml.safe_load(f) or {}
    return bool(raw.get("pipeline", {}).get("cleanup_intermediate", False))


def main() -> None:
    enabled = load_cleanup_param()
    deleted = 0

    if enabled and CLASSIFIED_DIR.exists():
        for laz in CLASSIFIED_DIR.glob("*.laz"):
            laz.unlink()
            deleted += 1
        logger.info("Cleanup: deleted %d classified LAZ tile(s) from %s", deleted, CLASSIFIED_DIR)
    else:
        logger.info("Cleanup: skipped (cleanup_intermediate=%s)", enabled)

    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_REPORT.open("w", encoding="utf-8") as f:
        json.dump({"cleanup_intermediate": enabled, "deleted_tiles": deleted}, f, indent=2)


if __name__ == "__main__":
    main()
