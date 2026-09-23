#!/usr/bin/env python3
"""Genera holdout_assignments.csv desde fold_assignments.csv (fold 2 como test, resto train)."""
import argparse, pathlib, pandas as pd
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--fold-path", required=True, help="Entrada fold_assignments.csv")
    p.add_argument("--output-path", required=True, help="Salida holdout_assignments.csv")
    p.add_argument("--holdout-fold", type=int, default=2, help="Pliegue usado como test (default 2, Norte)")
    args = p.parse_args()
    fold = pd.read_csv(args.fold_path)
    if "fold" not in fold.columns and "fold_id" not in fold.columns:
        # Intenta detectar columna de pliegue
        for c in ["fold", "fold_id", "Fold"]:
            if c in fold.columns:
                fold_col = c
                break
        else:
            raise ValueError(f"No se encontró columna fold en {args.fold_path}, columnas: {list(fold.columns)}")
    else:
        fold_col = "fold" if "fold" in fold.columns else "fold_id"
    out = fold.copy()
    out["split"] = out[fold_col].apply(lambda x: "test" if int(x) == args.holdout_fold else "train")
    pathlib.Path(args.output_path).parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(args.output_path, index=False)
    print(f"Hold-out generado: {args.output_path} ({len(out)} filas, test={args.holdout_fold}, train={(out['split']=='train').sum()}, test={(out['split']=='test').sum()})")
if __name__ == "__main__":
    main()
