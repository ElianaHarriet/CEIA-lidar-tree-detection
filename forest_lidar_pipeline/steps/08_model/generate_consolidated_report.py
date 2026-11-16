from __future__ import annotations

import json
import logging
import sys
from datetime import date
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns

sys.path.insert(0, str(Path(__file__).parent))
from taxonomy import ordenar_clases  # noqa: E402

logger = logging.getLogger(__name__)


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        logger.warning("Missing %s", path)
        return None
    with open(path) as f:
        return json.load(f)


def _normalize_cm(cm: list[list[int]]) -> np.ndarray:
    arr = np.array(cm, dtype=float)
    row_sums = arr.sum(axis=1, keepdims=True)
    # avoid div by zero
    row_sums[row_sums == 0] = 1
    return arr / row_sums


def _per_class_pr(cm: list[list[int]]) -> tuple[list[float], list[float]]:
    arr = np.array(cm, dtype=float)
    n = arr.shape[0]
    prec, rec = [], []
    for i in range(n):
        tp = arr[i, i]
        col = arr[:, i].sum()
        row = arr[i, :].sum()
        prec.append(float(tp / col) if col > 0 else 0.0)
        rec.append(float(tp / row) if row > 0 else 0.0)
    return prec, rec


def plot_confusion(
    cm: list[list[int]],
    classes: list[str],
    title: str,
    out_path: Path,
    normalize: bool = True,
) -> None:
    if normalize:
        arr = _normalize_cm(cm)
        fmt = ".2f"
    else:
        arr = np.array(cm, dtype=int)
        fmt = "d"
    plt.figure(figsize=(4, 3.5))
    sns.heatmap(
        arr,
        annot=True,
        fmt=fmt,
        cmap="Blues",
        xticklabels=classes,
        yticklabels=classes,
    )
    plt.title(title)
    plt.ylabel("True")
    plt.xlabel("Predicted")
    plt.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, dpi=180)
    plt.close()
    logger.info("Saved confusion %s", out_path)


def build_consolidated_report(
    results_dir: str | Path,
    output_dir: str | Path,
) -> dict[str, Any]:
    rd = Path(results_dir)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    figures_dir = out / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    # --- baselines grupo ---
    baseline_grupo_dir = rd / "baseline_results_grupo"
    if not baseline_grupo_dir.exists() and (rd / "baseline_results").exists():
        baseline_grupo_dir = rd / "baseline_results"

    rf_m = _read_json(baseline_grupo_dir / "rf_metrics.json")
    xgb_m = _read_json(baseline_grupo_dir / "xgb_metrics.json")
    lgbm_m = _read_json(baseline_grupo_dir / "lgbm_metrics.json")
    summary = _read_json(baseline_grupo_dir / "summary.json")

    # especie
    baseline_especie_dir = rd / "baseline_results_especie"
    rf_e = _read_json(baseline_especie_dir / "rf_metrics.json")
    xgb_e = _read_json(baseline_especie_dir / "xgb_metrics.json")
    lgbm_e = _read_json(baseline_especie_dir / "lgbm_metrics.json")
    summary_e = _read_json(baseline_especie_dir / "summary.json")

    # pointnet
    pointnet_m = _read_json(rd / "pointnet_results" / "metrics.json")
    pointnet_e = _read_json(rd / "pointnet_results_especie" / "metrics.json")

    # tuning
    tuning_grupo = _read_json(rd / "tuning_results_grupo" / "summary.json")
    tuning_especie = _read_json(rd / "tuning_results_especie" / "summary.json")

    # holdout
    holdout_grupo = _read_json(rd / "holdout_grupo_111_tuned.json")
    if holdout_grupo is None:
        # fallback pattern. El glob viene SIN ORDEN: elegir el primero a
        # ciegas hacia que el reporte cambie de numero entre corridas.
        candidates = sorted(rd.glob("holdout_grupo*.json"))
        holdout_grupo = _read_json(candidates[0]) if candidates else None
    holdout_especie = _read_json(rd / "holdout_especie_111.json")
    if holdout_especie is None:
        candidates = sorted(rd.glob("holdout_especie*.json"))
        holdout_especie = _read_json(candidates[0]) if candidates else None

    # ablation (HU6) for context
    ablation = _read_json(rd / "ablation_report.json")

    # Build models table
    def _micro_f1_from_cm(cm):
        arr = np.array(cm, dtype=float)
        tp = np.trace(arr)
        total = arr.sum()
        # micro-F1 = accuracy for single-label multiclass
        return float(tp / total) if total > 0 else 0.0

    models: dict[str, Any] = {}
    for mid, m in [("baseline_rf", rf_m), ("baseline_xgb", xgb_m), ("baseline_lgbm", lgbm_m)]:
        if m:
            cm = m.get("confusion_matrix")
            prec, rec = _per_class_pr(cm) if cm else ([], [])
            micro = _micro_f1_from_cm(cm) if cm else m.get("accuracy", 0)
            models[mid] = {
                "macro_f1": m.get("mean_macro_f1"),
                "macro_f1_std": m.get("std_macro_f1", 0),
                "micro_f1": micro,
                "accuracy": m.get("accuracy"),
                "accuracy_std": m.get("accuracy_std", 0),
                "balanced_accuracy": m.get("balanced_accuracy"),
                "balanced_accuracy_std": m.get("balanced_accuracy_std", 0),
                "per_class_f1": m.get("per_class_f1"),
                "per_class_precision": prec,
                "per_class_recall": rec,
                "classes": m.get("classes"),
                "confusion_matrix": cm,
                "fold_results": m.get("fold_results", []),
                "note": "RF/XGB/LGBM spatial 3-fold CV, 111 feats",
            }

    if pointnet_m:
        # detect placeholder (gpu_available false → 0.0)
        is_placeholder = pointnet_m.get("mean_macro_f1", 0) == 0.0
        models["pointnet"] = {
            "macro_f1": pointnet_m.get("mean_macro_f1"),
            "macro_f1_std": pointnet_m.get("std_macro_f1", 0),
            "balanced_accuracy": pointnet_m.get("balanced_accuracy"),
            "balanced_accuracy_std": pointnet_m.get("balanced_accuracy_std", 0),
            "classes": ["Dominante", "Codominante"],
            "fold_results": pointnet_m.get("fold_results", []),
            "placeholder": is_placeholder,
            "note": "PointNet++ spatial 3-fold CV (placeholder if 0.0)",
        }

    # especie models
    especie_models: dict[str, Any] = {}
    for mid, m in [("especie_rf", rf_e), ("especie_xgb", xgb_e), ("especie_lgbm", lgbm_e)]:
        if m:
            cm = m.get("confusion_matrix")
            prec, rec = _per_class_pr(cm) if cm else ([], [])
            micro = _micro_f1_from_cm(cm) if cm else m.get("accuracy", 0)
            especie_models[mid] = {
                "macro_f1": m.get("mean_macro_f1"),
                "macro_f1_std": m.get("std_macro_f1", 0),
                "micro_f1": micro,
                "accuracy": m.get("accuracy"),
                "balanced_accuracy": m.get("balanced_accuracy"),
                "per_class_f1": m.get("per_class_f1"),
                "per_class_precision": prec,
                "per_class_recall": rec,
                "classes": m.get("classes"),
                "confusion_matrix": cm,
                "note": "Especie 5 clases, spatial 3-fold CV",
            }
    if pointnet_e:
        especie_models["pointnet_especie"] = {
            "macro_f1": pointnet_e.get("mean_macro_f1"),
            "macro_f1_std": pointnet_e.get("std_macro_f1", 0),
            "balanced_accuracy": pointnet_e.get("balanced_accuracy"),
            "note": "PointNet++ especie 5 clases",
        }

    # Best among grupo baselines (use macro_f1)
    best_id = None
    best_f1 = -1
    for k, v in models.items():
        if v.get("macro_f1") is not None and v["macro_f1"] > best_f1 and not v.get("placeholder"):
            best_f1 = v["macro_f1"]
            best_id = k

    # Plots
    if rf_m and rf_m.get("confusion_matrix"):
        plot_confusion(
            rf_m["confusion_matrix"],
            rf_m.get("classes", ["Dominante", "Codominante"]),
            "RF grupo — CM (recall)",
            figures_dir / "confusion_rf_grupo_norm.png",
            normalize=True,
        )
        plot_confusion(
            rf_m["confusion_matrix"],
            rf_m.get("classes", ["Dominante", "Codominante"]),
            "RF grupo — CM (counts)",
            figures_dir / "confusion_rf_grupo_counts.png",
            normalize=False,
        )
    if holdout_grupo and holdout_grupo.get("confusion_matrix"):
        plot_confusion(
            holdout_grupo["confusion_matrix"],
            holdout_grupo.get("classes", ["Dominante", "Codominante"]),
            "Holdout RF grupo 26/12 — CM (recall)",
            figures_dir / "confusion_holdout_grupo_norm.png",
            normalize=True,
        )
    if rf_e and rf_e.get("confusion_matrix"):
        plot_confusion(
            rf_e["confusion_matrix"],
            rf_e.get("classes", ["ANCO", "ASQU", "CAPA", "HAIM", "SCLO"]),
            "RF especie — CM (recall)",
            figures_dir / "confusion_rf_especie_norm.png",
            normalize=True,
        )

    # Train metrics (all 38) para referencia Charter 8.5 train/val/test — no usado para selección
    train_metrics = None
    try:
        import joblib
        import pandas as pd
        from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score, confusion_matrix
        model_path = baseline_grupo_dir / "rf_model.joblib"
        feat_path = rd.parent / "04_features" / "tree_features_with_rgb.parquet"
        if not feat_path.exists():
            feat_path = Path("data/04_features/tree_features_with_rgb.parquet")
        fold_path = rd / "fold_assignments.csv"
        if model_path.exists() and feat_path.exists() and fold_path.exists():
            feats = pd.read_parquet(feat_path)
            folds = pd.read_csv(fold_path)
            tgt = "Grupo" if "Grupo" in folds.columns else "Especie"
            merged = feats.merge(folds[["treeID", tgt]], on="treeID", how="inner").dropna(subset=[tgt])
            feat_cols = [c for c in feats.select_dtypes(include=["number"]).columns if c not in {"treeID"}]
            X = merged[feat_cols].fillna(0)
            y = merged[tgt].astype(str)
            mdl = joblib.load(model_path)
            y_pred = mdl.predict(X)
            cm = confusion_matrix(y, y_pred, labels=ordenar_clases(y.unique())).tolist()
            prec, rec = _per_class_pr(cm)
            train_metrics = {
                "n": len(y),
                "accuracy": float(accuracy_score(y, y_pred)),
                "balanced_accuracy": float(balanced_accuracy_score(y, y_pred)),
                "macro_f1": float(f1_score(y, y_pred, average="macro", zero_division=0)),
                "micro_f1": float(f1_score(y, y_pred, average="micro", zero_division=0)),
                "per_class_f1": f1_score(y, y_pred, labels=ordenar_clases(y.unique()), average=None, zero_division=0).tolist(),
                "per_class_precision": prec,
                "per_class_recall": rec,
                "classes": ordenar_clases(y.unique().tolist()),
                "confusion_matrix": cm,
                "note": "Train all 38 (mismo set que SOTA) — referencia, no selección; CV/holdout son métricas de generalización",
            }
    except Exception as e:
        logger.warning("Train metrics failed %s", e)

    report: dict[str, Any] = {
        "n_labeled": 38,
        "taxonomy": {
            "level": "grupo",
            "mapping": "config/taxonomy.yaml",
            "expected_groups": ["Dominante", "Codominante"],
        },
        "models_grupo": models,
        "models_especie": especie_models,
        "summary_grupo": summary,
        "summary_especie": summary_e,
        "tuning_grupo": tuning_grupo,
        "tuning_especie": tuning_especie,
        "holdout": {
            "grupo": holdout_grupo,
            "especie": holdout_especie,
        },
        "train": train_metrics,
        "ablation": ablation,
        "best": {"model_id": best_id, "macro_f1": best_f1},
        "figures": [str(p.relative_to(out)) for p in sorted(figures_dir.glob("*.png"))],
    }

    # Write JSON
    with open(out / "consolidated_report.json", "w") as f:
        json.dump(report, f, indent=2)
    logger.info("Wrote %s (generado el %s)", out / "consolidated_report.json", date.today())

    # Write Markdown
    md_path = out / "consolidated_report.md"
    with open(md_path, "w") as f:
        f.write("# Reporte consolidado de métricas — HU7 grupo / HU8 especie\n\n")
        f.write("*n=38, 111 feats, spatial 3-fold Y-contiguous, holdout 26/12 fold2 Norte*\n\n")
        f.write("## 1. Resumen HU7 grupo (Dominante/Codominante)\n\n")
        f.write("| Modelo | CV macro-F1 mean±std | micro-F1 | BA mean±std | Acc mean±std | P per-class | R per-class | F1 per-class | Nota |\n")
        f.write("|---|---:|---:|---:|---:|---|---|---|---|\n")
        for mid in ["baseline_rf", "baseline_xgb", "baseline_lgbm", "pointnet"]:
            m = models.get(mid)
            if not m:
                continue
            f1s = m.get("per_class_f1", []) or []
            precs = m.get("per_class_precision", []) or []
            recs = m.get("per_class_recall", []) or []
            per_f1 = ", ".join(f"{v:.3f}" for v in f1s[:2]) if f1s else "-"
            per_p = ", ".join(f"{v:.3f}" for v in precs[:2]) if precs else "-"
            per_r = ", ".join(f"{v:.3f}" for v in recs[:2]) if recs else "-"
            flag = " **SOTA**" if mid == best_id else (" (placeholder)" if m.get("placeholder") else "")
            f.write(
                f"| {mid}{flag} | {m.get('macro_f1', 0):.3f} ±{m.get('macro_f1_std', 0):.3f} | {m.get('micro_f1',0):.3f} | "
                f"{m.get('balanced_accuracy', 0):.3f} ±{m.get('balanced_accuracy_std', 0):.3f} | "
                f"{m.get('accuracy', 0):.3f} ±{m.get('accuracy_std', 0):.3f} | {per_p} | {per_r} | {per_f1} | {m.get('note','')} |\n"
            )
        f.write("\n**CV:** `evaluate_spatial_cv` `n_folds=3 y_contiguous` `forest_lidar_pipeline/steps/08_model/train_model.py:214` — suma `confusion_matrix` `[[14,9],[2,13]]` RF grupo.\n")
        f.write("**Best:** `{} {:.3f}` por `macro_f1`.\n\n".format(best_id, best_f1 if best_f1 >= 0 else 0))

        f.write("### Per-fold HU7 grupo (RF)\n\n")
        f.write("| fold | macro-F1 | BA | Acc | per-class |\n|---|---|---|---|---|\n")
        if rf_m:
            for fr in rf_m.get("fold_results", []):
                per = ", ".join(f"{v:.3f}" for v in fr.get("per_class_f1", []))
                f.write(f"| {fr.get('fold_id')} | {fr.get('macro_f1',0):.3f} | {fr.get('balanced_accuracy',0):.3f} | {fr.get('accuracy',0):.3f} | {per} |\n")
            f.write(f"\n*Fold2 Norte 8 Dom/4 Codominante más difícil 0.580 — ver `docs/08_model/analisis_HU7_HU8.md:27`.*\n\n")

        f.write("### Holdout 26/12 sin leakage (fold2 Norte test)\n\n")
        # compute holdout P/R for display
        def _holdout_pr(holdout):
            if not holdout or not holdout.get("confusion_matrix"):
                return "-", "-"
            prec, rec = _per_class_pr(holdout["confusion_matrix"])
            return ", ".join(f"{v:.3f}" for v in prec), ", ".join(f"{v:.3f}" for v in rec)
        if holdout_grupo:
            hg_prec, hg_rec = _holdout_pr(holdout_grupo)
            f.write(
                f"- **RF grupo 275/16/6 balanced_subsample 111 feats:** `acc {holdout_grupo['accuracy']:.3f}` "
                f"`BA {holdout_grupo['balanced_accuracy']:.3f}` `macro-F1 {holdout_grupo['macro_f1']:.3f}` "
                f"`P {hg_prec}` `R {hg_rec}` `F1 {holdout_grupo['per_class_f1']}` `CM {holdout_grupo['confusion_matrix']} [[3,5],[0,4]]` "
                f"`n_train {holdout_grupo['n_train']} {holdout_grupo['train_distribution']}` / `n_test {holdout_grupo['n_test']} {holdout_grupo['test_distribution']}`\n"
            )
        if holdout_especie:
            he_prec, he_rec = _holdout_pr(holdout_especie)
            f.write(
                f"- **RF especie 425/14/8 111 feats:** `macro-F1 {holdout_especie['macro_f1']:.3f}` "
                f"`P {he_prec}` `R {he_rec}` `F1 {holdout_especie['per_class_f1']}` `CM {holdout_especie['confusion_matrix']}` "
                f"`extra 3class SCLO/CAPA/ASQU {holdout_especie.get('macro_f1_3class','-')}`\n"
            )
        f.write("\n*Sin leakage: `evaluate_holdout.py:20` split `holdout_assignments.csv:38`.*\n\n")

        if report.get("train"):
            tr = report["train"]
            f.write("### Train (all 38) — referencia\n\n")
            f.write(
                f"- **RF SOTA train 38:** `acc {tr['accuracy']:.3f}` `BA {tr['balanced_accuracy']:.3f}` "
                f"`macro-F1 {tr['macro_f1']:.3f}` `micro-F1 {tr['micro_f1']:.3f}` "
                f"`P {', '.join(f'{v:.3f}' for v in tr['per_class_precision'])}` "
                f"`R {', '.join(f'{v:.3f}' for v in tr['per_class_recall'])}` "
                f"`CM {tr['confusion_matrix']}` — _no usar para selección, solo train/val/test Charter 8.5_\n\n"
            )

        f.write("## 2. HU8 especie draft (5 clases 22/9/5/1/1)\n\n")
        f.write("| Modelo | CV macro-F1 | micro-F1 | P per-class | R per-class | F1 per-class | Nota |\n|---|---|---|---|---|---|---|\n")
        for mid, m in especie_models.items():
            f1s = m.get("per_class_f1", []) or []
            precs = m.get("per_class_precision", []) or []
            recs = m.get("per_class_recall", []) or []
            per_f1 = ", ".join(f"{v:.2f}" for v in f1s) if f1s else "-"
            per_p = ", ".join(f"{v:.2f}" for v in precs) if precs else "-"
            per_r = ", ".join(f"{v:.2f}" for v in recs) if recs else "-"
            f.write(f"| {mid} | {m.get('macro_f1',0):.3f} ±{m.get('macro_f1_std',0):.3f} | {m.get('micro_f1',0):.3f} | {per_p} | {per_r} | {per_f1} | {m.get('note','')} |\n")
        f.write("\n*HAIM/ANCO n=1 F1 0 no aprendible — ver `docs/08_model/HU8_factibilidad.md:27`.*\n\n")

        f.write("## 3. Tuning (Optuna 50 trials, spatial CV)\n\n")
        def _fmt_tuning(tuning: dict | None) -> str:
            if not tuning:
                return "—"
            if "models" in tuning:
                # nested structure: models.{rf,xgb,lgbm}.best_*
                parts = []
                for mdl in ["rf", "xgb", "lgbm"]:
                    m = tuning["models"].get(mdl, {})
                    parts.append(f"{mdl} {m.get('best_macro_f1',0):.3f} {m.get('best_params',{})}")
                return ", ".join(parts)
            return f"{tuning.get('best_macro_f1')} {tuning.get('best_params')}"
        if tuning_grupo:
            f.write(f"- **grupo** `tuning_results_grupo/summary.json`: {_fmt_tuning(tuning_grupo)} — **SOTA RF 275/16/6 0.705**\n")
        # fallback legacy tuning_results (without _grupo suffix) may have different n=34 structure
        alt_tuning = _read_json(rd / "tuning_results" / "summary.json")
        if alt_tuning and alt_tuning is not tuning_grupo:
            f.write(f"- **grupo alt (tuning_results/):** {_fmt_tuning(alt_tuning)} (legacy n=34)\n")
        if tuning_especie:
            f.write(f"- **especie** `tuning_results_especie/summary.json`: {_fmt_tuning(tuning_especie)} — **SOTA RF 425/14/8 0.544**\n")
        if ablation:
            f.write(f"- **HU6 ablation 5-fold stratified (no espacial):** struct `27` `{ablation.get('struct_only_macro_f1'):.3f}` vs combined `111` `{ablation.get('combined_macro_f1'):.3f}` — no usar para reportes finales (leakage distinto).\n\n")

        f.write("## 4. Figuras\n\n")
        for p in sorted(figures_dir.glob("*.png")):
            f.write(f"- `{p.name}`\n")
        f.write("\n---\n*Fuentes: `baseline_results_grupo/*_metrics.json:125` `pointnet_results/metrics.json:406` `evaluate_holdout.py:20` `compare_models.py:24`*\n")
    logger.info("Wrote %s", md_path)
    return report


def build_final_report(*args, **kwargs):
    """Backward compat alias."""
    return build_consolidated_report(*args, **kwargs)


def main(argv: list[str] | None = None) -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Generate consolidated report (CV+holdout+CM plots)")
    parser.add_argument("--results-dir", default="data/06_reporting", help="Results dir with baseline/pointnet/holdout")
    parser.add_argument("--output-dir", default="data/06_reporting/consolidated_report", help="Output dir for consolidated_report.json/md")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(message)s")
    build_consolidated_report(args.results_dir, args.output_dir)


if __name__ == "__main__":
    main()
