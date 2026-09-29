#!/usr/bin/env python3
"""Comparar modelos del consolidated_report: metrica media +- std por nivel."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import RPT  # noqa: E402

DEFAULT = RPT / "consolidated_report" / "consolidated_report.json"


def main():
    ap = argparse.ArgumentParser(description="Comparar modelos HU7/HU8")
    ap.add_argument("--report", default=str(DEFAULT))
    ap.add_argument("--level", choices=["grupo", "especie"], default="grupo")
    ap.add_argument("--metric", default="macro_f1",
                    choices=["macro_f1", "balanced_accuracy", "accuracy", "micro_f1"])
    args = ap.parse_args()

    p = Path(args.report)
    if not p.exists():
        sys.exit(f"error: no existe --report {p}")
    d = json.loads(p.read_text())
    models = d.get(f"models_{args.level}", {})
    if not models:
        sys.exit(f"error: sin models_{args.level} en {p}")

    rows = []
    for name, m in sorted(models.items()):
        mean = m.get(args.metric)
        std = m.get(f"{args.metric}_std")
        if mean is None:
            continue
        placeholder = mean == 0.0 and "pointnet" in name
        rows.append((name, mean, std, placeholder))
    if not rows:
        sys.exit(f"error: metrica {args.metric} ausente en models_{args.level}")
    rows.sort(key=lambda r: r[1], reverse=True)
    print(f"nivel={args.level} metrica={args.metric} (media +- std, CV espacial 3-fold)")
    for name, mean, std, placeholder in rows:
        s = f"{std:.3f}" if isinstance(std, (int, float)) else "—"
        tag = " (transitorio CPU, sin GPU)" if placeholder else ""
        print(f"  {name:15s} {mean:.3f} +- {s}{tag}")
    valid = [r for r in rows if not r[3]]
    if valid:
        print(f"mejor: {valid[0][0]}")


if __name__ == "__main__":
    main()
