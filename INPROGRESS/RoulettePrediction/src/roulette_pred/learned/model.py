"""Sequence model on the angle series. It never sees pixels.

The input is the tracked window up to the cutoff, resampled to 32 steps.
Each step has six channels: sin and cos of the ball angle, sin and cos of
the rotor angle, ball speed divided by 10, and radius divided by 0.40.
Sine and cosine keep a jump from 2 pi back to 0 from looking like a huge
change. The absolute angles are kept. Subtracting the last angle would
throw away where the ball and the rotor sit relative to the green 0.

Two convolutions of width 5 read a short stretch of that series. Average
pooling collapses time, and a linear layer emits one logit per class.
n_classes is 37 for the pocket model and 4 for the separate quadrant model.
The two networks are trained on their own labels. Softmax, applied later,
turns the logits into a distribution that sums to 1.
"""

from __future__ import annotations

import numpy as np
import torch
from torch import nn


class SequenceNet(nn.Module):
    def __init__(self, n_classes: int = 37) -> None:
        # Input shape is (batch, 6 channels, 32 steps).
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv1d(6, 16, kernel_size=5, padding=2),
            nn.ReLU(),
            nn.Conv1d(16, 32, kernel_size=5, padding=2),
            nn.ReLU(),
            nn.AdaptiveAvgPool1d(1),
        )
        self.fc = nn.Linear(32, n_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        hidden = self.conv(x).squeeze(-1)
        return self.fc(hidden)


def featurise(time: np.ndarray, theta: np.ndarray, phi: np.ndarray, radius: np.ndarray, length: int = 32) -> np.ndarray:
    # Resample onto a fixed grid so windows of different lengths share one
    # input size. Speed is the gradient of the resampled ball angle.
    time = np.asarray(time, dtype=float)
    theta = np.asarray(theta, dtype=float)
    phi = np.asarray(phi, dtype=float)
    radius = np.asarray(radius, dtype=float)
    if len(time) < 2 or float(time[-1]) <= float(time[0]):
        grid = np.linspace(0.0, 1.0, length)
        theta_g = np.full(length, float(theta[-1]) if len(theta) else 0.0)
        phi_g = np.full(length, float(phi[-1]) if len(phi) else 0.0)
        radius_g = np.full(length, 0.40)
        omega = np.zeros(length)
    else:
        grid = np.linspace(float(time[0]), float(time[-1]), length)
        theta_g = np.interp(grid, time, theta)
        phi_g = np.interp(grid, time, phi)
        safe_r = np.where(np.isfinite(radius), radius, 0.40)
        radius_g = np.interp(grid, time, safe_r)
        omega = np.gradient(theta_g, grid)
    features = np.stack(
        [
            np.sin(theta_g),
            np.cos(theta_g),
            np.sin(phi_g),
            np.cos(phi_g),
            omega / 10.0,
            radius_g / 0.40,
        ],
        axis=0,
    )
    return features.astype(np.float32)
