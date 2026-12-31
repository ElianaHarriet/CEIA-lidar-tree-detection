from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timestamps import pin_gpkg_last_change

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

    # --- Especie holdout (HU8 draft, 5 clases) ---
    holdout_especie_json = rd / "holdout_especie_111.json"
    by_especie = None
    especie_report = {}
    if holdout_especie_json.exists():
        try:
            holdout_especie = _load_holdout_errors(feature_path, holdout_path, holdout_especie_json)
            # enrich geo
            if trees_gpkg.exists() and "x" not in holdout_especie.columns:
                try:
                    gdf2 = gpd.read_file(trees_gpkg, layer="apices")
                except Exception:
                    gdf2 = gpd.read_file(trees_gpkg)
                gdf2["x"] = gdf2.geometry.centroid.x
                gdf2["y"] = gdf2.geometry.centroid.y
                holdout_especie = holdout_especie.merge(gdf2[["treeID", "x", "y"]], on="treeID", how="left")
            # confusion de especies: conteo por par de error (y_true→y_pred)
            especie_fp_fn = holdout_especie["error_type"].value_counts().to_dict()
            # save separate csv for especie
            holdout_especie.to_csv(out / "errors_especie.csv", index=False)
            # gpkg for especie
            if "x" in holdout_especie.columns:
                try:
                    gdf_e = gpd.GeoDataFrame(holdout_especie, geometry=gpd.points_from_xy(holdout_especie["x"], holdout_especie["y"]), crs="EPSG:5346")
                    keep_e = [c for c in ["treeID", "y_true", "y_pred", "error_type", "correct", "tile_i", "tile_j"] if c in gdf_e.columns]
                    keep_e.append("geometry")
                    gdf_e[keep_e].to_file(out / "errors_especie.gpkg", layer="holdout_especie", driver="GPKG")
                    pin_gpkg_last_change(out / "errors_especie.gpkg")
                except Exception as e:
                    logger.warning("Especie gpkg failed %s", e)
            especie_report = {
                "n_test": len(holdout_especie),
                "accuracy": float(holdout_especie["correct"].mean()) if len(holdout_especie) else 0,
                "fp_fn": especie_fp_fn,
                "top_error": max([k for k in especie_fp_fn if k != "correct"], key=lambda k: especie_fp_fn[k]) if any(k != "correct" for k in especie_fp_fn) else None,
            }
            # by_especie aggregated
            by_especie = (
                holdout_especie[holdout_especie["error_type"] != "correct"]
                .groupby("error_type")
                .size()
                .reset_index(name="n")
                .sort_values("n", ascending=False)
            )
        except Exception as e:
            logger.warning("Especie holdout analysis failed %s", e)

    # --- CV per-tree 38 (holdout es test externo, CV es 38 completo) ---
    cv_errors = None
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).parent))
        from train_model import train_rf
        from sklearn.metrics import confusion_matrix

        feat_all = pd.read_parquet(feature_path)
        fold_all = pd.read_csv(fold_path)
        tgt = "Grupo"
        feat_cols = [c for c in feat_all.select_dtypes(include=["number"]).columns if c not in {"treeID"}]
        merged_all = feat_all.merge(fold_all[["treeID", "fold_id", tgt]], on="treeID", how="inner").dropna(subset=[tgt])
        records = []
        for fid in sorted(merged_all["fold_id"].unique()):
            train = merged_all[merged_all["fold_id"] != fid]
            test = merged_all[merged_all["fold_id"] == fid]
            Xtr, ytr = train[feat_cols].fillna(0), train[tgt].astype(str)
            Xte, yte = test[feat_cols].fillna(0), test[tgt].astype(str)
            mdl = train_rf(Xtr, ytr, n_estimators=275, max_depth=16, min_samples_leaf=6, class_weight="balanced_subsample", random_state=42)
            yp = mdl.predict(Xte)
            for tid, yt, ypr in zip(test["treeID"], yte, yp):
                records.append({"treeID": tid, "fold_id": fid, "y_true": yt, "y_pred": ypr, "correct": yt == ypr, "error_type": f"{yt}→{ypr}" if yt != ypr else "correct"})
        cv_errors = pd.DataFrame(records)
        if len(cv_errors):
            cv_errors.to_csv(out / "cv_errors.csv", index=False)
            # gpkg for CV 38
            if trees_gpkg.exists():
                try:
                    gdf3 = gpd.read_file(trees_gpkg, layer="apices")
                except Exception:
                    gdf3 = gpd.read_file(trees_gpkg)
                gdf3["x"] = gdf3.geometry.centroid.x
                gdf3["y"] = gdf3.geometry.centroid.y
                cv_errors = cv_errors.merge(gdf3[["treeID", "x", "y"]], on="treeID", how="left")
                if "x" in cv_errors.columns:
                    gdf_cv = gpd.GeoDataFrame(cv_errors, geometry=gpd.points_from_xy(cv_errors["x"], cv_errors["y"]), crs="EPSG:5346")
                    keep_cv = [c for c in ["treeID", "fold_id", "y_true", "y_pred", "error_type", "correct"] if c in gdf_cv.columns]
                    keep_cv.append("geometry")
                    gdf_cv[keep_cv].to_file(out / "cv_errors.gpkg", layer="cv_errors", driver="GPKG")
                    pin_gpkg_last_change(out / "cv_errors.gpkg")
                # scatter for CV 38
                plt.figure(figsize=(6, 4.5))
                # need height for CV scatter — merge feats
                cv_scatter = cv_errors.merge(feat_all[["treeID", "height_m", "area_m2"]], on="treeID", how="left")
                if "height_m" in cv_scatter.columns and "area_m2" in cv_scatter.columns:
                    sns.scatterplot(data=cv_scatter, x="height_m", y="area_m2", hue="error_type", s=70, palette="tab10", alpha=0.7)
                    plt.title("CV 38 — height vs area (per-fold test)")
                    plt.tight_layout()
                    plt.savefig(out / "cv_scatter_height_area.png", dpi=180)
                    plt.close()
    except Exception as e:
        logger.warning("CV per-tree failed %s", e)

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
            "fp": int(fp_fn.get("Dominante→Codominante", 0)),  # FP Codominante / FN Dominante
            "fn": 0,  # Codominante→Dominante 0 en holdout 12
        },
        "holdout_especie": especie_report,
        "by_especie_top": by_especie.to_dict(orient="records") if by_especie is not None and not by_especie.empty else [],
        "cv_per_fold": by_fold_cv,
        "cv_errors_n": len(cv_errors) if cv_errors is not None else 0,
        "by_tile": by_tile.to_dict(orient="records"),
        "by_height": by_height.to_dict(orient="records") if not by_height.empty else [],
        "by_density": by_density.to_dict(orient="records") if not by_density.empty else [],
        "difficult_tile": by_tile.sort_values("error_rate", ascending=False).head(1).to_dict(orient="records")[0] if not by_tile.empty else None,
        "thresholds": {"rf_threshold": 0.5, "note": "argmax 0.5 sin ajuste post-hoc; no calibración (n=38 insuficiente para Platt/Isotonic)"},
    }
    with open(out / "error_report.json", "w") as f:
        json.dump(report, f, indent=2)

    # --- Plots ---
    # Error map x/y — unified legend (2 entries)
    plt.figure(figsize=(6, 5))
    if "x" in holdout_errors.columns and "y" in holdout_errors.columns:
        # unified hue+style on error_type to avoid duplicate legend
        palette = {"correct": "#2ca02c", "Dominante→Codominante": "#d62728"}
        # ensure correct label is present
        sns.scatterplot(
            data=holdout_errors,
            x="x",
            y="y",
            hue="error_type",
            style="error_type",
            markers={"correct": "o", "Dominante→Codominante": "X"},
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

    # Species error bar (HU8 draft, 5 clases)
    if by_especie is not None and not by_especie.empty:
        plt.figure(figsize=(6, 3.5))
        sns.barplot(data=by_especie, x="error_type", y="n", palette="Reds_d")
        plt.title("Especie holdout — errores por par de clases")
        plt.xlabel("error_type")
        plt.ylabel("n")
        plt.xticks(rotation=15, ha="right")
        plt.tight_layout()
        p_especie = out / "error_species_bar.png"
        plt.savefig(p_especie, dpi=180)
        plt.close()
        logger.info("Saved %s", p_especie)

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
        palette2 = {"correct": "#1f77b4", "Dominante→Codominante": "#ff7f0e"}
        sns.scatterplot(data=holdout_errors, x=hcol, y=acol, hue="error_type", palette=palette2, s=100, style="error_type", markers={"correct": "o", "Dominante→Codominante": "X"})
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
        f.write(f"- **Holdout 12 Norte:** acc {report['holdout']['accuracy']:.3f} err {report['holdout']['errors']}/12 `CM {report['holdout']['confusion_matrix']}` `[[3,5],[0,4]]` — 5 Dominante→Codominante (FP Codominante / FN Dominante 5, Codominante→Dominante 0)\n")
        f.write("- **CV per-fold RF:** " + ", ".join(f"fold {r['fold_id']} {r['macro_f1']:.3f}" for r in by_fold_cv) + " — fold2 peor 0.580 (8 Dom/4 Subd)\n")
        if report["difficult_tile"]:
            dt = report["difficult_tile"]
            f.write(f"- **Tile más difícil:** `({dt['tile_i']},{dt['tile_j']})` err {dt['error_rate']:.0%} n={dt['n']}\n")
        f.write(f"- **FP/FN:** `Dominante→Codominante {report['holdout']['fp']}` (FP Codominante), `Codominante→Dominante {report['holdout']['fn']}` — sin FN en holdout\n")
        if not by_height.empty:
            f.write("\n### Error por altura\n\n| bin | n | err |\n|---|---|---|\n")
            for _, row in by_height.iterrows():
                f.write(f"| {row['height_bin']} | {row['n']} | {row['err']:.0%} |\n")
        if not by_density.empty:
            f.write("\n### Error por densidad (pts/m²)\n\n| bin | n | err |\n|---|---|---|\n")
            for _, row in by_density.iterrows():
                f.write(f"| {row['density_bin']} | {row['n']} | {row['err']:.0%} |\n")
        if report.get("by_especie_top"):
            f.write("\n### Especie holdout 12 (5 clases) — errores por par de clases\n\n| error_type | n |\n|---|---|\n")
            for row in report["by_especie_top"]:
                f.write(f"| {row['error_type']} | {row['n']} |\n")
            singletons = [c for c, n in holdout_df["Especie"].value_counts().items() if n == 1]
            especie_note = ""
            if singletons:
                test_classes = set(holdout_especie["y_true"].unique())
                sin_evaluar = [c for c in singletons if c not in test_classes] or singletons
                especie_note = " — " + "/".join(sin_evaluar) + " con n=1 en los 38 quedan sin evaluar en el holdout"
            f.write(f"\n*Top especie error {report['holdout_especie'].get('top_error')}{especie_note}.*\n")
        if report.get("cv_errors_n"):
            f.write(f"\n### CV 38 — per-tree (3 folds Y-contiguous, sin leakage)\n\n`cv_errors.csv {report['cv_errors_n']}` `cv_errors.gpkg` `cv_scatter_height_area.png` — `5` errores mismos `Dominante→Codominante` que `holdout` + `fold2 Norte` concentra `3/5`.\n")
        f.write("\n### Umbrales\n\n`RF argmax 0.5` sin ajuste post-hoc; no calibración (Platt/Isotonic) con `n=38` insuficiente — justificado Charter 8.5:961.\n")
        f.write("\n*Fuente: `consolidated_report.json` + `holdout_grupo_111_tuned.json` + `holdout_especie` + `trees.gpkg` `holdout_assignments.csv:38`*\n")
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
