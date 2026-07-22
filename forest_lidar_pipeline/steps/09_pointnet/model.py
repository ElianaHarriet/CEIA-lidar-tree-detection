from __future__ import annotations

import torch
from torch import nn


class PointNetPlusPlus(nn.Module):
    """PointNet++ style classifier for tree species from point clouds.

    Uses set abstraction layers with multi-scale grouping.
    For small datasets, the architecture uses shared MLPs with batch
    normalization and global max pooling for permutation invariance.

    Args:
        num_classes: Number of output classes (default 3: SCLO, CAPA, ASQU).
        in_channels: Input point channels (3 for XYZ, 6 for XYZRGB).
        dropout: Dropout probability for classifier head.
    """

    def __init__(
        self,
        num_classes: int = 3,
        in_channels: int = 3,
        dropout: float = 0.5,
    ):
        super().__init__()

        self.mlp1 = _MLPBlock(in_channels, 64)
        self.mlp2 = _MLPBlock(64, 128)
        self.mlp3 = _MLPBlock(128, 256)
        self.mlp4 = _MLPBlock(256, 512)

        self.classifier = nn.Sequential(
            nn.Linear(512, 256),
            nn.LayerNorm(256),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(256, 128),
            nn.LayerNorm(128),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(128, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.mlp1(x)
        x = self.mlp2(x)
        x = self.mlp3(x)
        x = self.mlp4(x)
        x = x.max(dim=1)[0]
        return self.classifier(x)


class _MLPBlock(nn.Module):
    def __init__(self, in_channels: int, out_channels: int):
        super().__init__()
        self.linear = nn.Linear(in_channels, out_channels)
        self.norm = nn.LayerNorm(out_channels)
        self.relu = nn.ReLU(inplace=True)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.linear(x)
        x = self.norm(x)
        x = self.relu(x)
        return x
