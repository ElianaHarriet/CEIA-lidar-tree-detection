from __future__ import annotations

import json
import logging
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.inspection import permutation_importance
from sklearn.metrics import f1_score

logger = logging.getLogger(__name__)


STRUCTURAL_FEATURES = [
    "height_m", "area_m2", "n_points", "crown_volume_m3",
    "point_density_2d", "point_density_3d",
    "h_p10", "h_p25", "h_p50", "h_p75", "h_p90", "h_p95",
    "h_mean", "h_std", "h_skew", "h_kurt", "h_cv",
    "hw_ratio", "crown_elongation", "crown_solidity",
    "crown_asymmetry", "crown_eccentricity",
    "intensity_mean", "intensity_std", "intensity_cv",
    "return_penetration_ratio", "mean_return_number",
]


def _feature_groups(cols: list[str]) -> dict[str, list[str]]:
    struct = [c for c in cols if c in STRUCTURAL_FEATURES]
    rgb = [c for c in cols if c not in STRUCTURAL_FEATURES]
    return {"structural": struct, "rgb": rgb}


def build_shap_grupo(
    feature_path: str | Path,
    fold_path: str | Path,
    holdout_path: str | Path,
    model_path: str | Path,
    output_dir: str | Path,
) -> dict:
    feature_path = Path(feature_path)
    fold_path = Path(fold_path)
    holdout_path = Path(holdout_path)
    model_path = Path(model_path)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    feats = pd.read_parquet(feature_path)
    fold_df = pd.read_csv(fold_path)
    holdout_df = pd.read_csv(holdout_path)

    # Resolve target Grupo
    # Use fold_df Grupo column; merge with feats to get labeled 38
    target_col = "Grupo"
    if "Grupo" not in fold_df.columns:
        raise ValueError("fold_assignments missing Grupo for SHAP grupo")

    # Feature columns numeric excluding treeID
    exclude = {"treeID"}
    feature_cols = [c for c in feats.select_dtypes(include=["number"]).columns if c not in exclude]
    # Drop qc_flag if numeric? keep only real features (exclude qc_flag which is not numeric? actually string)
    # feats select_dtypes number already excludes string qc_flag

    # Align labeled 38 via fold_df
    merged_all = feats.merge(fold_df[["treeID", target_col]], on="treeID", how="inner")
    merged_all = merged_all.dropna(subset=[target_col])
    X_all = merged_all[feature_cols].fillna(0)
    y_all = merged_all[target_col].astype(str)

    # Load persisted RF 275/16/6 trained on all 38
    model = joblib.load(model_path)
    logger.info("Loaded %s classes %s n_features %d", model_path, getattr(model, "classes_", "?"), len(feature_cols))

    # --- TreeSHAP ---
    # Use TreeExplainer with feature_perturbation interventional? default
    explainer = shap.TreeExplainer(model)
    shap_values = explainer.shap_values(X_all)
    # shap 0.51: for binary RF, shap_values is list[2] each (n, n_features) or (n, n_features, n_classes)
    # Normalize to (n, n_features) for positive class (Codominante).
    # El índice se resuelve por nombre y no por posición: con el rename el
    # orden alfabético cambió (Codominante < Dominante) y la clase 1 dejó de
    # ser la minoritaria.
    clases_modelo = [str(c) for c in getattr(model, "classes_", [])]
    pos_idx = clases_modelo.index("Codominante") if "Codominante" in clases_modelo else 0
    logger.info("SHAP clase positiva: %s (índice %d de %s)", "Codominante", pos_idx, clases_modelo)
    if isinstance(shap_values, list):
        sv = shap_values[pos_idx] if len(shap_values) > pos_idx else shap_values[0]
    elif isinstance(shap_values, np.ndarray) and shap_values.ndim == 3:
        sv = shap_values[:, :, pos_idx] if shap_values.shape[2] > pos_idx else shap_values[:, :, 0]
    else:
        sv = shap_values

    sv = np.array(sv)
    # sv shape (38, 111)
    mean_abs = np.abs(sv).mean(axis=0)
    shap_rank = pd.DataFrame({"feature": feature_cols, "mean_abs_shap": mean_abs}).sort_values("mean_abs_shap", ascending=False)
    shap_rank["rank"] = np.arange(1, len(shap_rank) + 1)

    # Save shap_values parquets (38 x n_features)
    shap_df = pd.DataFrame(sv, columns=feature_cols)
    shap_df.insert(0, "treeID", merged_all["treeID"].values)
    shap_df.insert(1, "y_true", y_all.values)
    shap_df.to_parquet(out / "shap_values.parquet", index=False)
    shap_rank.to_csv(out / "shap_rank.csv", index=False)
    logger.info("SHAP mean_abs top5: %s", shap_rank.head(5).to_dict(orient="records"))

    # Also save Gini importances for comparison (RF + XGB Charter 8.5)
    if hasattr(model, "feature_importances_"):
        gini = pd.DataFrame({"feature": feature_cols, "gini": model.feature_importances_}).sort_values("gini", ascending=False)
        gini["gini_rank"] = np.arange(1, len(gini) + 1)
        # merge with shap rank
        comp = shap_rank.merge(gini, on="feature", how="left")
        # try XGB importances as well
        xgb_path = Path(str(model_path).replace("rf_model.joblib", "xgb_model.joblib"))
        if xgb_path.exists():
            try:
                xgb_model = joblib.load(xgb_path)
                if hasattr(xgb_model, "feature_importances_"):
                    xgb_imp = pd.DataFrame({"feature": feature_cols, "xgb_gain": xgb_model.feature_importances_})
                    comp = comp.merge(xgb_imp, on="feature", how="left")
            except Exception as e:
                logger.warning("XGB imp failed %s", e)
        comp.to_csv(out / "importance_comparison.csv", index=False)

    # Group SHAP (structural vs RGB)
    groups = _feature_groups(feature_cols)
    shap_by_group = {}
    for gname, glist in groups.items():
        idx = [feature_cols.index(c) for c in glist if c in feature_cols]
        if idx:
            grp_mean = float(mean_abs[idx].sum())
            grp_mean_per_feat = float(mean_abs[idx].mean())
        else:
            grp_mean = 0.0
            grp_mean_per_feat = 0.0
        shap_by_group[gname] = {"n_features": len(idx), "sum_mean_abs_shap": grp_mean, "mean_per_feat": grp_mean_per_feat}
    with open(out / "shap_by_group.json", "w") as f:
        json.dump(shap_by_group, f, indent=2)

    # --- Permutation on holdout honest (train on 26, test on 12) ---
    # Re-train holdout model 275/16/6 on 26 train, evaluate permutation on test 12
    holdout_merged = feats.merge(holdout_df[["treeID", "split", target_col]], on="treeID", how="inner")
    holdout_merged = holdout_merged.dropna(subset=[target_col])
    train_df = holdout_merged[holdout_merged["split"] == "train"].reset_index(drop=True)
    test_df = holdout_merged[holdout_merged["split"] == "test"].reset_index(drop=True)
    X_train = train_df[feature_cols].fillna(0)
    y_train = train_df[target_col].astype(str)
    X_test = test_df[feature_cols].fillna(0)
    y_test = test_df[target_col].astype(str)

    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from train_model import train_rf as _train_rf

    perm_model = _train_rf(X_train, y_train, n_estimators=275, max_depth=16, min_samples_leaf=6, class_weight="balanced_subsample", random_state=42)
    perm_result = permutation_importance(perm_model, X_test, y_test, n_repeats=50, scoring="f1_macro", random_state=42, n_jobs=-1)
    perm_df = pd.DataFrame({"feature": feature_cols, "perm_mean": perm_result.importances_mean, "perm_std": perm_result.importances_std}).sort_values("perm_mean", ascending=False)
    perm_df["perm_rank"] = np.arange(1, len(perm_df) + 1)
    perm_df.to_csv(out / "permutation_importance.csv", index=False)

    # --- Plots ---
    # Bar top15 SHAP mean_abs
    top15 = shap_rank.head(15).iloc[::-1]  # reverse for barh
    plt.figure(figsize=(6, 5))
    plt.barh(top15["feature"], top15["mean_abs_shap"], color="#1f77b4")
    plt.xlabel("mean |SHAP| (Codominante)")
    plt.title("Impacto medio por variable")
    plt.tight_layout()
    p_bar = out / "shap_bar.png"
    plt.savefig(p_bar, dpi=180)
    plt.close()
    logger.info("Saved %s", p_bar)

    # Beeswarm summary — shap.summary_plot with show=False (per-class Codominante + Dominante Charter 8.5)
    plt.figure(figsize=(7, 5))
    try:
        shap.summary_plot(sv, X_all, feature_names=feature_cols, max_display=15, show=False)
        p_bee = out / "shap_beeswarm.png"
        plt.tight_layout()
        plt.savefig(p_bee, dpi=180, bbox_inches="tight")
        plt.close()
        logger.info("Saved %s", p_bee)
        # Per-class second: Dominante is -sv for binary
        plt.figure(figsize=(7, 5))
        shap.summary_plot(-sv, X_all, feature_names=feature_cols, max_display=15, show=False)
        p_bee2 = out / "shap_beeswarm_Dominante.png"
        plt.tight_layout()
        plt.savefig(p_bee2, dpi=180, bbox_inches="tight")
        plt.close()
        logger.info("Saved %s", p_bee2)
    except Exception as e:
        logger.warning("Beeswarm failed %s", e)
        plt.close()
        plt.figure(figsize=(6, 3))
        plt.text(0.5, 0.5, f"beeswarm failed: {e}", ha="center", fontsize=8)
        p_bee = out / "shap_beeswarm.png"
        plt.savefig(p_bee, dpi=180)
        plt.close()

    # Dependence top2
    top2 = shap_rank.head(2)["feature"].tolist()
    for feat in top2:
        plt.figure(figsize=(5, 4))
        try:
            shap.dependence_plot(feat, sv, X_all, feature_names=feature_cols, show=False, alpha=0.7)
            plt.title(f"Dependence {feat}")
            p_dep = out / f"shap_dependence_{feat}.png"
            plt.tight_layout()
            plt.savefig(p_dep, dpi=180, bbox_inches="tight")
            plt.close()
            logger.info("Saved %s", p_dep)
        except Exception as e:
            logger.warning("Dependence %s failed %s", feat, e)
            plt.close()

    # Alternative simple scatter dependence (SHAP vs feature value) for saturation_mean / height_m if not in top2
    for feat in ["saturation_mean", "height_m"]:
        if feat in feature_cols and feat not in top2:
            idx = feature_cols.index(feat)
            plt.figure(figsize=(5, 3.5))
            plt.scatter(X_all[feat], sv[:, idx], alpha=0.6, s=18, c=(y_all == "Codominante").map({True: "#d62728", False: "#1f77b4"}))
            plt.xlabel(feat)
            plt.ylabel("SHAP (Codominante)")
            plt.title(f"SHAP vs {feat}")
            p = out / f"shap_dependence_{feat}.png"
            plt.tight_layout()
            plt.savefig(p, dpi=180)
            plt.close()

    report = {
        "n_labeled": len(X_all),
        "n_features": len(feature_cols),
        "top5_shap": shap_rank.head(5).to_dict(orient="records"),
        "top5_perm": perm_df.head(5).to_dict(orient="records"),
        "shap_by_group": shap_by_group,
        "holdout_perm_f1": float(f1_score(y_test, perm_model.predict(X_test), average="macro", zero_division=0)),
    }
    with open(out / "shap_report.json", "w") as f:
        json.dump(report, f, indent=2)

    # Markdown — Charter 8.5 per-class
    md = out / "shap_report.md"
    with open(md, "w") as f:
        f.write("# SHAP grupo — Dominante/Codominante (RF 275/16/6, n=38)\n\n")
        f.write(f"*TreeSHAP RF `baseline_results_grupo/rf_model.joblib` (all 38) + Permutation 50× holdout 12 sin leakage + XGB Gini Charter 8.5*\n\n")
        f.write("## Top5 SHAP (mean |SHAP| Codominante — Dominante es opuesto)\n\n| rank | feature | mean|SHAP| | Gini RF | XGB gain | perm mean±std |\n|---|---|---|---:|---:|---:|---:|\n")
        comp_path = out / "importance_comparison.csv"
        if comp_path.exists():
            comp_df = pd.read_csv(comp_path)
            perm_map = perm_df.set_index("feature")["perm_mean"].to_dict()
            perm_std_map = perm_df.set_index("feature")["perm_std"].to_dict()
            for _, row in comp_df.head(5).iterrows():
                feat = row["feature"]
                f.write(f"| {int(row['rank'])} | {feat} | {row['mean_abs_shap']:.4f} | {row.get('gini',0):.4f} | {row.get('xgb_gain',0):.4f} | {perm_map.get(feat,0):.3f} ±{perm_std_map.get(feat,0):.3f} |\n")
        f.write("\n## SHAP por familia de features\n\n")
        for g, v in shap_by_group.items():
            f.write(f"- **{g}** {v['n_features']} feats: sum {v['sum_mean_abs_shap']:.3f} mean/feat {v['mean_per_feat']:.4f}\n")
        f.write(f"\n*Gini RF sesga continuas; SHAP corrige; XGB gain Charter 8.5 — comparar `shap_bar.png` `shap_beeswarm.png` `shap_beeswarm_Dominante.png` vs `permutation_importance.csv`.*\n")
        f.write("\n## Holdout permutation F1\n\n")
        f.write(f"`macro-F1 {report['holdout_perm_f1']:.3f}` en test 12 (re-train 26) — honesto sin ver test durante SHAP.\n")
        f.write("\n*Per-class: Codominante SHAP mostrado; Dominante es `-SHAP` (binary) — ver `shap_beeswarm_Dominante.png`.*\n")
    logger.info("Wrote %s", md)
    return report


def main(argv: list[str] | None = None) -> None:
    import argparse

    parser = argparse.ArgumentParser(description="SHAP grupo TreeSHAP top15 + permutation + by_group")
    parser.add_argument("--feature-path", default="data/04_features/tree_features_with_rgb.parquet")
    parser.add_argument("--fold-path", default="data/06_reporting/fold_assignments.csv")
    parser.add_argument("--holdout-path", default="data/06_reporting/holdout_assignments.csv")
    parser.add_argument("--model-path", default="data/06_reporting/baseline_results_grupo/rf_model.joblib")
    parser.add_argument("--output-dir", default="data/06_reporting/shap_grupo")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
    build_shap_grupo(args.feature_path, args.fold_path, args.holdout_path, args.model_path, args.output_dir)


if __name__ == "__main__":
    main()
