from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any, Callable

import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset

sys.path.insert(0, str(Path(__file__).parent))
import utils  # noqa: E402

EarlyStopping = utils.EarlyStopping
compute_metrics = utils.compute_metrics

logger = logging.getLogger(__name__)


def train_epoch(
    model: nn.Module,
    loader: DataLoader,
    optimizer: torch.optim.Optimizer,
    criterion: nn.Module,
    device: torch.device = torch.device("cpu"),
) -> float:
    model.train()
    total_loss = 0.0
    n_batches = 0
    for batch in loader:
        points, species_idx = batch[0].to(device), batch[1].to(device)
        optimizer.zero_grad()
        out = model(points)
        loss = criterion(out, species_idx)
        loss.backward()
        optimizer.step()
        total_loss += loss.item()
        n_batches += 1
    return total_loss / n_batches if n_batches > 0 else 0.0


def validate(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    num_classes: int,
    device: torch.device = torch.device("cpu"),
) -> dict[str, Any]:
    model.eval()
    all_preds: list[torch.Tensor] = []
    all_targets: list[torch.Tensor] = []
    total_loss = 0.0
    n_batches = 0
    with torch.no_grad():
        for batch in loader:
            points, species_idx = batch[0].to(device), batch[1].to(device)
            out = model(points)
            loss = criterion(out, species_idx)
            preds = out.argmax(dim=1)
            all_preds.append(preds.cpu())
            all_targets.append(species_idx.cpu())
            total_loss += loss.item()
            n_batches += 1
    y_pred = torch.cat(all_preds)
    y_true = torch.cat(all_targets)
    metrics = compute_metrics(y_pred, y_true, num_classes=num_classes)
    metrics["loss"] = total_loss / n_batches if n_batches > 0 else 0.0
    return metrics


def train_with_spatial_cv(
    model_fn: Callable[[], nn.Module],
    dataset: Dataset,
    n_folds: int = 3,
    epochs: int = 50,
    batch_size: int = 8,
    lr: float = 0.001,
    weight_decay: float = 1e-4,
    patience: int = 10,
    device: torch.device = torch.device("cpu"),
) -> dict[str, Any]:
    fold_results: list[dict[str, Any]] = []

    for fold_id in range(n_folds):
        logger.info("=== Fold %d/%d ===", fold_id + 1, n_folds)

        train_subset, val_subset = dataset.get_fold(fold_id)
        train_loader = DataLoader(
            train_subset, batch_size=batch_size, shuffle=True
        )
        val_loader = DataLoader(
            val_subset, batch_size=batch_size, shuffle=False
        )

        model = model_fn().to(device)
        optimizer = torch.optim.Adam(
            model.parameters(), lr=lr, weight_decay=weight_decay
        )
        criterion = nn.CrossEntropyLoss(weight=dataset.class_weights.to(device))
        early_stopping = EarlyStopping(patience=patience)

        best_val_f1 = 0.0
        for epoch in range(epochs):
            train_loss = train_epoch(model, train_loader, optimizer, criterion, device)
            val_metrics = validate(model, val_loader, criterion, dataset.num_classes, device)
            val_f1 = val_metrics["macro_f1"]

            if val_f1 > best_val_f1:
                best_val_f1 = val_f1

            if not early_stopping.step(val_f1):
                logger.info(
                    "Early stopping at epoch %d (val macro-F1: %.4f)",
                    epoch + 1, val_f1,
                )
                break

            if (epoch + 1) % 10 == 0:
                logger.info(
                    "Epoch %d/%d — train loss: %.4f — val macro-F1: %.4f",
                    epoch + 1, epochs, train_loss, val_f1,
                )

        val_metrics = validate(model, val_loader, criterion, dataset.num_classes, device)
        fold_results.append({
            "fold_id": fold_id,
            "val_metrics": val_metrics,
            "best_val_f1": best_val_f1,
        })
        logger.info("Fold %d best val macro-F1: %.4f", fold_id, best_val_f1)

    f1_scores = [fr["best_val_f1"] for fr in fold_results]
    return {
        "fold_results": fold_results,
        "mean_macro_f1": float(sum(f1_scores) / len(f1_scores)),
        "std_macro_f1": float(
            (sum((f - sum(f1_scores) / len(f1_scores)) ** 2 for f in f1_scores)
             / len(f1_scores)) ** 0.5
        ),
    }
