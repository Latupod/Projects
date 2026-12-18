"""Hybrid head: physics features in, a class distribution out.

The angle series is not the input. The drag model, run on the cutoff window,
supplies six numbers:

- sin and cos of the mean impact angle from a small cloud of gamma samples
- the circular spread of that cloud, which is the physics uncertainty
- ball speed, rotor speed, and how far the ball speed sits above the exit speed

A two-layer net maps those six numbers to logits. n_classes is 37 for the
pocket head and 4 for the separate quadrant head. The quadrant head is
trained on quadrant labels. It is not a sum of the pocket head.

The hybrid sees the drag impact, including drag uncertainty. It does not
see the diamond landing used by the deflector model. Frames after the
cutoff never enter, because the physics features are computed from the
same truncated window as every other predictor.
"""

from __future__ import annotations

import numpy as np
import torch
from torch import nn

from roulette_pred.physics.model import estimate_state, gamma_cloud, omega_crit_level


class HybridNet(nn.Module):
    def __init__(self, n_classes: int = 37) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(6, 64),
            nn.ReLU(),
            nn.Linear(64, n_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def hybrid_features(time: np.ndarray, theta: np.ndarray, phi: np.ndarray, cfg, rng: np.random.Generator) -> np.ndarray:
    try:
        state, _cov = estimate_state(time, theta, phi)
    except ValueError:
        return np.zeros(6, dtype=np.float32)
    cloud = gamma_cloud(time, theta, phi, cfg, rng, n=12)
    if len(cloud) == 0:
        gamma = 0.0
        spread = 1.0
    else:
        # Mean direction of the sampled impact angles. A tight cloud has
        # resultant length near 1 and a small circular standard deviation.
        mean = np.mean(np.exp(1j * cloud))
        gamma = float(np.angle(mean))
        radius = float(np.clip(np.abs(mean), 1e-6, 1.0))
        spread = float(np.sqrt(max(-2.0 * np.log(radius), 0.0)))
    crit = omega_crit_level(cfg)
    return np.array(
        [
            np.sin(gamma),
            np.cos(gamma),
            spread,
            state.omega / 10.0,
            state.phi_omega / 10.0,
            (abs(state.omega) - crit) / 10.0,
        ],
        dtype=np.float32,
    )
