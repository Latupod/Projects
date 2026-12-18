"""Train a pocket net or a quadrant net. The loss is cross-entropy either way.

ChannelNorm standardises each input channel on the training windows, then
the same mean and scale are applied at prediction time. CUDA is used only
when a matrix multiply actually runs on this machine. Otherwise training
stays on CPU. Softmax is applied in predict_proba, not inside the network.
"""

from __future__ import annotations

import numpy as np
import torch
from torch import nn


class ChannelNorm:
    def __init__(self) -> None:
        self.mean = None
        self.std = None

    def fit(self, batch: np.ndarray) -> None:
        axes = tuple(i for i in range(batch.ndim) if i != 1)
        self.mean = batch.mean(axis=axes, keepdims=True).astype(np.float32)
        self.std = batch.std(axis=axes, keepdims=True).astype(np.float32) + 1e-6

    def transform(self, batch: np.ndarray) -> np.ndarray:
        return (batch - self.mean) / self.std


def pick_device() -> torch.device:
    if not torch.cuda.is_available():
        return torch.device("cpu")
    try:
        trial = torch.zeros(4, 4, device="cuda")
        _ = trial @ trial
        torch.cuda.synchronize()
        return torch.device("cuda")
    except Exception as exc:
        print(f"CUDA reported but a kernel failed ({exc}). Training on CPU.", flush=True)
        return torch.device("cpu")


def train_classifier(
    model: nn.Module,
    features: np.ndarray,
    labels: np.ndarray,
    epochs: int,
    device: torch.device,
    seed: int = 17,
    lr: float = 1e-3,
) -> ChannelNorm:
    torch.manual_seed(seed)
    norm = ChannelNorm()
    norm.fit(features)
    model.to(device)
    model.train()
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = nn.CrossEntropyLoss()
    x = torch.tensor(norm.transform(features), dtype=torch.float32, device=device)
    y = torch.tensor(labels, dtype=torch.long, device=device)
    n = len(labels)
    rng = np.random.default_rng(seed)
    for _epoch in range(epochs):
        order = rng.permutation(n)
        for start in range(0, n, 64):
            batch = order[start : start + 64]
            opt.zero_grad()
            loss = loss_fn(model(x[batch]), y[batch])
            loss.backward()
            opt.step()
    model.eval()
    return norm


def predict_proba(model: nn.Module, norm: ChannelNorm, features: np.ndarray, device: torch.device) -> np.ndarray:
    model.eval()
    with torch.no_grad():
        tensor = torch.tensor(norm.transform(features), dtype=torch.float32, device=device)
        return torch.softmax(model(tensor), dim=-1).cpu().numpy()


def parameter_count(model: nn.Module) -> int:
    return int(sum(item.numel() for item in model.parameters()))
