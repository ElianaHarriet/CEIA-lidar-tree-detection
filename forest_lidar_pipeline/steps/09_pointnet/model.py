from __future__ import annotations

import torch
from torch import nn


class PointNetPlusPlus(nn.Module):
    """PointNet-style classifier for tree species from point clouds.

    Uses per-point shared MLPs with LayerNorm, global max pooling for
    permutation invariance, and a classifier head with dropout.

    Note: This is a PointNet-style architecture (per-point MLP + global pooling),
    not a full PointNet++ with set abstraction / FPS / ball-query grouping.

    Args:
        num_classes: Number of output classes.
        in_channels: Input point channels (3 for XYZ, 6 for XYZRGB).
        hidden_channels: List of MLP channel sizes (default: [64, 128, 256, 512]).
        dropout: Dropout probability for classifier head.
    """

    def __init__(
        self,
        num_classes: int = 3,
        in_channels: int = 3,
        hidden_channels: list[int] | None = None,
        dropout: float = 0.5,
    ):
        super().__init__()

        if hidden_channels is None:
            hidden_channels = [64, 128, 256, 512]

        self.mlp_blocks = nn.ModuleList()
        prev_ch = in_channels
        for ch in hidden_channels:
            self.mlp_blocks.append(_MLPBlock(prev_ch, ch))
            prev_ch = ch

        h_last = hidden_channels[-1] if hidden_channels else in_channels
        h_clf = max(128, h_last // 2)
        self.classifier = nn.Sequential(
            nn.Linear(h_last, h_clf),
            nn.LayerNorm(h_clf),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(h_clf, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        for block in self.mlp_blocks:
            x = block(x)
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
