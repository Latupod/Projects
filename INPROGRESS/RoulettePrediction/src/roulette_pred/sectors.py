"""Four wheel quadrants. A separate prediction from the 37 pocket probabilities.

Boundaries sit at the green 0 and every quarter turn. A pocket belongs to
the quadrant that contains its centre, which gives 10, 9, 9, and 9 pockets.
The quadrant kernel is a von Mises on the four arc midpoints. It is not
built by adding the pocket probabilities that fall in each quadrant.
"""

from __future__ import annotations

import numpy as np

from roulette_pred.pockets import EUROPEAN_CLOCKWISE_FROM_ZERO, N_POCKETS, POCKET_ANGLES

N_SECTORS = 4
SECTOR_WIDTH = 2.0 * np.pi / N_SECTORS
# Midpoint of each quadrant arc, measured from the green 0.
SECTOR_CENTRES = (np.arange(N_SECTORS, dtype=float) + 0.5) * SECTOR_WIDTH


def sector_of_index(index: int) -> int:
    """Quadrant whose arc contains the pocket centre. Boundaries sit on the green 0."""
    angle = float(POCKET_ANGLES[int(index) % N_POCKETS])
    return int(np.mod(np.floor(angle / SECTOR_WIDTH), N_SECTORS))


SECTOR_OF_INDEX = np.array([sector_of_index(i) for i in range(N_POCKETS)], dtype=int)
SECTOR_COUNTS = tuple(int(np.sum(SECTOR_OF_INDEX == sector)) for sector in range(N_SECTORS))


def sector_indices(sector: int) -> np.ndarray:
    return np.flatnonzero(SECTOR_OF_INDEX == int(sector))


def sector_numbers(sector: int) -> list[int]:
    return [int(EUROPEAN_CLOCKWISE_FROM_ZERO[i]) for i in sector_indices(sector)]


def rank_sectors(probs: np.ndarray) -> np.ndarray:
    """Highest probability first. Equal probabilities break to the lower quadrant index."""
    probs = np.asarray(probs, dtype=float)
    indices = np.arange(probs.shape[0])
    return np.lexsort((indices, -probs))


def sector_distribution(gamma: float, kappa: float) -> np.ndarray:
    """Von Mises kernel on the four quadrant centres, normalised over the quadrants."""
    kappa = float(max(kappa, 1e-6))
    delta = np.angle(np.exp(1j * (SECTOR_CENTRES - float(gamma))))
    log_w = kappa * np.cos(delta)
    log_w -= log_w.max()
    weights = np.exp(log_w)
    return weights / weights.sum()


def uniform_sector_distribution() -> np.ndarray:
    return np.full(N_SECTORS, 1.0 / N_SECTORS)


def sector_frequency(pocket_indices: list[int]) -> np.ndarray:
    """Laplace quadrant frequencies from calibration pockets only."""
    counts = np.zeros(N_SECTORS, dtype=float)
    for index in pocket_indices:
        counts[sector_of_index(index)] += 1.0
    return (counts + 1.0) / (counts.sum() + N_SECTORS)
