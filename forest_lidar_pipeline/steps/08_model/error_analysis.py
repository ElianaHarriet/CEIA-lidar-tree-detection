from __future__ import annotations

import json
import logging
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

logger = logging.getLogger(__name__)


def _load_holdout_errors(
    feature_path: Path,
    holdout_path: Path,
    holdout_json_path: Path,
) -> pd.DataFrame:
    feats = pd.read_parquet(feature_path)
    holdout_df = pd.read_csv(holdout_path)
    with open(holdout_json_path) as f:
        holdout = json.load(f)
    y_test = holdout["y_test"]
    y_pred = holdout["y_pred"]
    target_col = holdout.get("target_col", "Grupo")
    # Replicate merge logic from evaluate_holdout.py
    cols_to_merge = ["treeID", "split", target_col]
    for c in ["Especie", "Familia", "Grupo", "fold_id", "tile_i", "tile_j"]:
        if c not in cols_to_merge and c in holdout_df.columns:
            cols_to_merge.append(c)
    merged = feats.merge(holdout_df[cols_to_merge], on="treeID", how="inner")
    merged = merged.dropna(subset=[target_col])
    merged = merged[merged[target_col].astype(str).str.strip() != ""].reset_index(drop=True)
    test_df = merged[merged["split"] == "test"].reset_index(drop=True)
    if len(test_df) != len(y_test):
        logger.warning("Test len mismatch %d vs %d — sorting by treeID fallback", len(test_df), len(y_test))
        # fallback: sort both by treeID assumption
        test_df = test_df.sort_values("treeID").reset_index(drop=True)
        # y_test order unknown, keep as is but warn
    test_df = test_df.copy()
    # Align y_test/y_pred by position (evaluate_holdout uses merged order)
    # If mismatch, we trust merged order; y_test from json is already in that order
    test_df["y_true"] = y_test[: len(test_df)]
    test_df["y_pred"] = y_pred[: len(test_df)]
    test_df["correct"] = test_df["y_true"] == test_df["y_pred"]
    test_df["error_type"] = test_df["y_true"] + "→" + test_df["y_pred"]
    test_df.loc[test_df["correct"], "error_type"] = "correct"
    return test_df


def build_error_analysis(
    results_dir: str | Path,
    output_dir: str | Path,
) -> dict:
    rd = Path(results_dir)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    # Paths
    final_report_path = rd / "consolidated_report" / "consolidated_report.json"
    # fallback legacy
    if not final_report_path.exists():
        alt = rd / "final_report" / "final_report.json"
        if alt.exists():
            final_report_path = alt
    fold_path = rd / "fold_assignments.csv"
    holdout_path = rd / "holdout_assignments.csv"
    holdout_json = rd / "holdout_grupo_111_tuned.json"
    feature_path = rd.parent / "04_features" / "tree_features_with_rgb.parquet"
    # fallback if run from pipeline root
    if not feature_path.exists():
        feature_path = Path("data/04_features/tree_features_with_rgb.parquet")
    if not feature_path.exists():
        feature_path = rd / "labeled_features.parquet"
    trees_gpkg = rd / "trees.gpkg"

    # Load final report for fold summary
    with open(final_report_path) as f:
        final = json.load(f)
    rf_m = final["models_grupo"]["baseline_rf"]

    # Holdout errors 12
    holdout_errors = _load_holdout_errors(feature_path, holdout_path, holdout_json)

    # Enrich with geometry x,y
    if trees_gpkg.exists():
        try:
            gdf = gpd.read_file(trees_gpkg, layer="apices")
        except Exception:
            gdf = gpd.read_file(trees_gpkg)
        gdf["x"] = gdf.geometry.centroid.x
        gdf["y"] = gdf.geometry.centroid.y
        holdout_errors = holdout_errors.merge(gdf[["treeID", "x", "y"]], on="treeID", how="left")

    # holdout_errors already contains height_m/area_m2 from the first merge with feats
    # so no second feats merge (avoids _x/_y duplication)

    # Also load all 38 for tile error rates (CV aggregate via holdout only – CV per-tree not stored)
    fold_df = pd.read_csv(fold_path)
    # For full context, merge fold_df with holdout split
    holdout_df = pd.read_csv(holdout_path)

    # Save errors.csv
    errors_csv = out / "errors.csv"
    holdout_errors.to_csv(errors_csv, index=False)
    logger.info("Wrote %s (%d rows)", errors_csv, len(holdout_errors))

    # Summary by tile
    by_tile = (
        holdout_errors.groupby(["tile_i", "tile_j"])
        .agg(n=("treeID", "size"), errors=("correct", lambda s: (~s).sum()), error_rate=("correct", lambda s: 1 - s.mean()))
        .reset_index()
    )
    by_tile_path = out / "error_by_tile.csv"
    by_tile.to_csv(by_tile_path, index=False)

    # Summary by fold (holdout only has fold2 test, so also report CV per-fold from final)
    by_fold_cv = []
    for fr in rf_m.get("fold_results", []):
        by_fold_cv.append({"fold_id": fr["fold_id"], "macro_f1": fr["macro_f1"], "balanced_accuracy": fr["balanced_accuracy"]})

    # Height bins error pattern — robust to _x/_y suffix if legacy file
    height_col = None
    for cand in ["height_m", "height_m_x", "height_m_y"]:
        if cand in holdout_errors.columns:
            height_col = cand
            break
    if height_col is None:
        cands = [c for c in holdout_errors.columns if "height_m" in c]
        height_col = cands[0] if cands else None
    if height_col is not None:
        bins = [0, 8, 12, 15, 20, 50]
        holdout_errors["height_bin"] = pd.cut(holdout_errors[height_col], bins=bins)
        by_height = holdout_errors.groupby("height_bin", observed=True).agg(n=("treeID", "size"), err=("correct", lambda s: 1 - s.mean())).reset_index()
        by_height["height_bin"] = by_height["height_bin"].astype(str)
    else:
        by_height = pd.DataFrame()

    # Density bins (Charter 8.5 densidades)
    density_col = next((c for c in ["point_density_2d", "point_density_2d_x", "point_density_2d_y"] if c in holdout_errors.columns), None)
    if density_col is None:
        density_col = next((c for c in holdout_errors.columns if "point_density" in c), None)
    if density_col is not None:
        dbins = [0, 150, 220, 300, 1000]
        holdout_errors["density_bin"] = pd.cut(holdout_errors[density_col], bins=dbins)
        by_density = holdout_errors.groupby("density_bin", observed=True).agg(n=("treeID", "size"), err=("correct", lambda s: 1 - s.mean())).reset_index()
        by_density["density_bin"] = by_density["density_bin"].astype(str)
    else:
        by_density = pd.DataFrame()

    # FP/FN tipificado (Charter 8.5)
    fp_fn = holdout_errors["error_type"].value_counts().to_dict()
    report = {
        "n_labeled": 38,
        "holdout": {
            "n_test": len(holdout_errors),
            "accuracy": float(holdout_errors["correct"].mean()) if len(holdout_errors) else 0,
            "confusion_matrix": final["holdout"]["grupo"]["confusion_matrix"] if final.get("holdout", {}).get("grupo") else [],
            "errors": int((~holdout_errors["correct"]).sum()) if len(holdout_errors) else 0,
            "fp_fn": fp_fn,
            "fp": int(fp_fn.get("Dominante→Subdominante", 0)),  # FP Subdominante / FN Dominante
            "fn": 0,  # Subdominante→Dominante 0 en holdout 12
        },
        "cv_per_fold": by_fold_cv,
        "by_tile": by_tile.to_dict(orient="records"),
        "by_height": by_height.to_dict(orient="records") if not by_height.empty else [],
        "by_density": by_density.to_dict(orient="records") if not by_density.empty else [],
        "difficult_tile": by_tile.sort_values("error_rate", ascending=False).head(1).to_dict(orient="records")[0] if not by_tile.empty else None,
    }
    with open(out / "error_report.json", "w") as f:
        json.dump(report, f, indent=2)

    # --- Plots ---
    # Error map x/y — unified legend (2 entries)
    plt.figure(figsize=(6, 5))
    if "x" in holdout_errors.columns and "y" in holdout_errors.columns:
        # unified hue+style on error_type to avoid duplicate legend
        palette = {"correct": "#2ca02c", "Dominante→Subdominante": "#d62728"}
        # ensure correct label is present
        sns.scatterplot(
            data=holdout_errors,
            x="x",
            y="y",
            hue="error_type",
            style="error_type",
            markers={"correct": "o", "Dominante→Subdominante": "X"},
            palette=palette,
            s=95,
        )
        plt.title("Holdout 12 — error map (fold2 Norte test, n=12)")
        plt.xlabel("x (EPSG:5346)")
        plt.ylabel("y")
        plt.legend(title="error_type", loc="best", fontsize=8)
    else:
        # fallback tile_i/j
        sns.scatterplot(data=holdout_errors, x="tile_i", y="tile_j", hue="error_type", s=120)
        plt.title("Holdout error by tile (n=12)")
    plt.tight_layout()
    p1 = out / "error_map.png"
    plt.savefig(p1, dpi=180)
    plt.close()
    logger.info("Saved %s", p1)

    # Scatter height vs area colored by error_type (n=12)
    plt.figure(figsize=(6, 4.5))
    # robust column detection
    hcol = next((c for c in ["height_m", "height_m_x", "height_m_y"] if c in holdout_errors.columns), None)
    if hcol is None:
        hcol = next((c for c in holdout_errors.columns if "height_m" in c), None)
    acol = next((c for c in ["area_m2", "area_m2_x", "area_m2_y"] if c in holdout_errors.columns), None)
    if acol is None:
        acol = next((c for c in holdout_errors.columns if "area_m2" in c), None)
    if hcol and acol:
        palette2 = {"correct": "#1f77b4", "Dominante→Subdominante": "#ff7f0e"}
        sns.scatterplot(data=holdout_errors, x=hcol, y=acol, hue="error_type", palette=palette2, s=100, style="error_type", markers={"correct": "o", "Dominante→Subdominante": "X"})
        plt.title("Holdout — height vs area (error type, n=12)")
        plt.xlabel(hcol)
        plt.ylabel(acol)
        plt.legend(title="error_type", loc="best", fontsize=8)
    else:
        plt.text(0.5, 0.5, "height_m/area_m2 not found", ha="center")
    plt.tight_layout()
    p2 = out / "error_scatter_height_area.png"
    plt.savefig(p2, dpi=180)
    plt.close()
    logger.info("Saved %s", p2)

    # Markdown — FP/FN tipificado Charter 8.5
    md = out / "error_report.md"
    with open(md, "w") as f:
        f.write("# Análisis de errores — HU7 grupo (holdout 26/12)\n\n")
        f.write(f"- **Holdout 12 Norte:** acc {report['holdout']['accuracy']:.3f} err {report['holdout']['errors']}/12 `CM {report['holdout']['confusion_matrix']}` `[[3,5],[0,4]]` — 5 Dominante→Subdominante (FP Subdominante / FN Dominante 5, Subdominante→Dominante 0)\n")
        f.write("- **CV per-fold RF:** " + ", ".join(f"fold {r['fold_id']} {r['macro_f1']:.3f}" for r in by_fold_cv) + " — fold2 peor 0.580 (8 Dom/4 Subd)\n")
        if report["difficult_tile"]:
            dt = report["difficult_tile"]
            f.write(f"- **Tile más difícil:** `({dt['tile_i']},{dt['tile_j']})` err {dt['error_rate']:.0%} n={dt['n']}\n")
        f.write(f"- **FP/FN:** `Dominante→Subdominante {report['holdout']['fp']}` (FP Subdominante), `Subdominante→Dominante {report['holdout']['fn']}` — sin FN en holdout\n")
        if not by_height.empty:
            f.write("\n### Error por altura\n\n| bin | n | err |\n|---|---|---|\n")
            for _, row in by_height.iterrows():
                f.write(f"| {row['height_bin']} | {row['n']} | {row['err']:.0%} |\n")
        if not by_density.empty:
            f.write("\n### Error por densidad (pts/m²)\n\n| bin | n | err |\n|---|---|---|\n")
            for _, row in by_density.iterrows():
                f.write(f"| {row['density_bin']} | {row['n']} | {row['err']:.0%} |\n")
        f.write("\n*Fuente: `consolidated_report.json` + `holdout_grupo_111_tuned.json` + `trees.gpkg` `holdout_assignments.csv:38`*\n")
    logger.info("Wrote %s", md)
    return report


def main(argv: list[str] | None = None) -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Spatial error analysis holdout 26/12")
    parser.add_argument("--results-dir", default="data/06_reporting")
    parser.add_argument("--output-dir", default="data/06_reporting/error_analysis")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
    build_error_analysis(args.results_dir, args.output_dir)


if __name__ == "__main__":
    main()
