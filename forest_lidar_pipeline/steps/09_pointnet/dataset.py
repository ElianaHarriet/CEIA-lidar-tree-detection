from __future__ import annotations

import logging
from pathlib import Path

import laspy
import numpy as np
import pandas as pd
import torch
from torch.utils.data import Dataset

logger = logging.getLogger(__name__)


class TreePointCloudDataset(Dataset):
    def __init__(
        self,
        cloud_dir: str,
        fold_path: str,
        n_points: int = 2048,
        use_rgb: bool = False,
        transform=None,
        taxonomy_level: str = "grupo",
        target_col: str | None = None,
    ):
        self.n_points = n_points
        self.use_rgb = use_rgb
        self.transform = transform
        self.taxonomy_level = taxonomy_level

        folds = pd.read_csv(fold_path)
        # Resolve target column: Grupo (HU7) > Familia > Especie (HU8 draft)
        if target_col is None:
            lvl = (taxonomy_level or "grupo").lower()
            if lvl in ("grupo", "group", "habito") and "Grupo" in folds.columns and folds["Grupo"].notna().any():
                target_col = "Grupo"
            elif lvl in ("familia", "family") and "Familia" in folds.columns and folds["Familia"].notna().any():
                target_col = "Familia"
            else:
                target_col = "Especie"
        self._target_col = target_col
        labeled = folds[folds[target_col].notna()].copy()
        # drop empty strings
        labeled = labeled[labeled[target_col].astype(str).str.strip() != ""].copy()

        species_list = sorted(labeled[target_col].unique())
        self._species_to_idx = {s: i for i, s in enumerate(species_list)}
        self._idx_to_species = {i: s for s, i in self._species_to_idx.items()}

        cloud_dir = Path(cloud_dir)

        self.entries: list[dict] = []
        for _, row in labeled.iterrows():
            tid = int(row["treeID"])
            laz_path = cloud_dir / f"{tid}.laz"
            if not laz_path.exists():
                logger.warning("Missing LAZ for treeID %d at %s — skipping", tid, laz_path)
                continue
            self.entries.append({
                "treeID": tid,
                "species_idx": self._species_to_idx[row[target_col]],
                "fold_id": int(row["fold_id"]),
                "laz_path": str(laz_path),
            })
        self.entries.sort(key=lambda e: e["treeID"])

        if not self.entries:
            raise FileNotFoundError(
                f"No labeled tree clouds found in {cloud_dir}. "
                "Run the load_tree_clouds_labeled DVC stage first."
            )

    def __len__(self) -> int:
        return len(self.entries)

    def __getitem__(self, idx: int):
        entry = self.entries[idx]
        laz_path = entry["laz_path"]

        with laspy.open(laz_path) as f:
            points = f.read()

        coords = np.column_stack([
            np.asarray(points.X, dtype=np.float32),
            np.asarray(points.Y, dtype=np.float32),
            np.asarray(points.Z, dtype=np.float32),
        ])

        if self.use_rgb:
            rgb = np.column_stack([
                np.asarray(points.red, dtype=np.float32) / 65535.0,
                np.asarray(points.green, dtype=np.float32) / 65535.0,
                np.asarray(points.blue, dtype=np.float32) / 65535.0,
            ])
            coords = np.column_stack([coords, rgb])

        n_pts = coords.shape[0]
        if n_pts == 0:
            raise ValueError(
                f"Tree {entry['treeID']} at {laz_path} has 0 points. "
                "Cannot sample from empty point cloud."
            )

        # Normalize only spatial dimensions (XYZ), leave RGB as-is
        if self.use_rgb:
            xyz = coords[:, :3]
            rgb = coords[:, 3:]
            xyz = xyz - xyz.mean(axis=0, keepdims=True)
            dist = np.max(np.linalg.norm(xyz, axis=1))
            if dist > 0:
                xyz = xyz / dist
            coords = np.column_stack([xyz, rgb])
        else:
            coords = coords - coords.mean(axis=0, keepdims=True)
            dist = np.max(np.linalg.norm(coords[:, :3], axis=1))
            if dist > 0:
                coords = coords / dist

        if n_pts >= self.n_points:
            rng = np.random.RandomState(seed=entry["treeID"])
            chosen = rng.choice(n_pts, self.n_points, replace=False)
        else:
            rng = np.random.RandomState(seed=entry["treeID"])
            chosen = rng.choice(n_pts, self.n_points, replace=True)
        coords = coords[chosen]

        points_tensor = torch.from_numpy(coords)

        if self.transform:
            points_tensor = self.transform(points_tensor)

        return (
            points_tensor,
            entry["species_idx"],
            entry["fold_id"],
            entry["treeID"],
        )

    def get_fold(self, fold_id: int):
        train_indices = [
            i for i, e in enumerate(self.entries) if e["fold_id"] != fold_id
        ]
        val_indices = [
            i for i, e in enumerate(self.entries) if e["fold_id"] == fold_id
        ]

        if not train_indices or not val_indices:
            raise ValueError(
                f"Fold {fold_id} resulted in empty train or val set. "
                f"Train: {len(train_indices)}, Val: {len(val_indices)}"
            )

        val_species = [self.entries[i]["species_idx"] for i in val_indices]
        if len(set(val_species)) == 1:
            logger.warning(
                "Fold %d validation set has only one class (%d entries). "
                "Macro-F1 will be degenerate.",
                fold_id, len(val_indices),
            )

        train_ds = _Subset(self, train_indices)
        val_ds = _Subset(self, val_indices)
        return train_ds, val_ds

    @property
    def class_weights(self) -> torch.Tensor:
        species_counts = pd.Series([e["species_idx"] for e in self.entries]).value_counts()
        weights = 1.0 / species_counts
        weights = weights / weights.sum()
        full = torch.zeros(len(self._species_to_idx), dtype=torch.float32)
        for sp_idx, w in weights.items():
            full[sp_idx] = w
        return full

    @property
    def num_classes(self) -> int:
        return len(self._species_to_idx)

    @property
    def species_mapping(self) -> dict[str, int]:
        return dict(self._species_to_idx)


class _Subset(Dataset):
    def __init__(self, dataset: TreePointCloudDataset, indices: list[int]):
        self.dataset = dataset
        self.indices = indices

    def __len__(self) -> int:
        return len(self.indices)

    def __getitem__(self, idx: int):
        return self.dataset[self.indices[idx]]
