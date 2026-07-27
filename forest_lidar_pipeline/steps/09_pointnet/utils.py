from __future__ import annotations

import torch


def compute_metrics(
    y_pred: torch.Tensor,
    y_true: torch.Tensor,
    num_classes: int,
) -> dict:
    y_pred = y_pred.detach().cpu()
    y_true = y_true.detach().cpu()

    correct = (y_pred == y_true).sum().item()
    total = len(y_true)
    accuracy = correct / total if total > 0 else 0.0

    conf = torch.zeros(num_classes, num_classes, dtype=torch.int64)
    for t, p in zip(y_true, y_pred):
        conf[t, p] += 1

    per_class_f1 = []
    for c in range(num_classes):
        tp = conf[c, c].item()
        fp = conf[:, c].sum().item() - tp
        fn = conf[c, :].sum().item() - tp
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0
        per_class_f1.append(f1)

    macro_f1 = sum(per_class_f1) / num_classes if num_classes > 0 else 0.0

    per_class_recall = []
    for c in range(num_classes):
        tp = conf[c, c].item()
        fn = conf[c, :].sum().item() - tp
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        per_class_recall.append(recall)
    balanced_accuracy = sum(per_class_recall) / num_classes if num_classes > 0 else 0.0

    return {
        "macro_f1": float(macro_f1),
        "accuracy": float(accuracy),
        "balanced_accuracy": float(balanced_accuracy),
        "per_class_f1": per_class_f1,
        "confusion_matrix": conf.numpy(),
    }


class EarlyStopping:
    def __init__(self, patience: int = 10, min_delta: float = 1e-6):
        self.patience = patience
        self.min_delta = min_delta
        self.counter = 0
        self.best_score: float | None = None

    def step(self, score: float) -> bool:
        if self.best_score is None or score > self.best_score + self.min_delta:
            self.best_score = score
            self.counter = 0
            return True
        self.counter += 1
        return self.counter < self.patience



