"""European wheel order and the 37-way distribution."""

from __future__ import annotations

import numpy as np

# Clockwise from the green 0, viewed from above.
EUROPEAN_CLOCKWISE_FROM_ZERO: tuple[int, ...] = (
    0, 32, 15, 19, 4, 21, 2, 25, 17, 34, 6, 27, 13, 36, 11, 30, 8, 23, 10, 5,
    24, 16, 33, 1, 20, 14, 31, 9, 22, 18, 29, 7, 28, 12, 35, 3, 26,
)

N_POCKETS = 37
POCKET_WIDTH = 2.0 * np.pi / N_POCKETS
POCKET_ANGLES = np.arange(N_POCKETS, dtype=float) * POCKET_WIDTH
INDEX_OF_NUMBER = {number: index for index, number in enumerate(EUROPEAN_CLOCKWISE_FROM_ZERO)}


def index_to_number(index: int) -> int:
    return EUROPEAN_CLOCKWISE_FROM_ZERO[int(index) % N_POCKETS]


def number_to_index(number: int) -> int:
    if number not in INDEX_OF_NUMBER:
        raise ValueError(f"not a European pocket number: {number}")
    return INDEX_OF_NUMBER[int(number)]


def angle_to_index(gamma: float) -> int:
    wrapped = float(np.mod(gamma, 2.0 * np.pi))
    return int(np.mod(np.rint(wrapped / POCKET_WIDTH), N_POCKETS))


def pocket_color_bgr(index: int) -> tuple[int, int, int]:
    """BGR colour of a wheel-order pocket. Index 1 is 32, which is red."""
    if int(index) % N_POCKETS == 0:
        return (0, 140, 0)
    if int(index) % 2 == 1:
        return (0, 0, 180)
    return (16, 16, 16)


def circular_pocket_distance(i: int, j: int) -> int:
    delta = abs(int(i) - int(j)) % N_POCKETS
    return min(delta, N_POCKETS - delta)


def rank_pockets(probs: np.ndarray) -> np.ndarray:
    """Highest probability first. Equal probabilities break to the lower index."""
    probs = np.asarray(probs, dtype=float)
    indices = np.arange(probs.shape[0])
    return np.lexsort((indices, -probs))


def top3(probs: np.ndarray) -> list[tuple[int, float]]:
    order = rank_pockets(probs)
    return [(int(i), float(probs[i])) for i in order[:3]]


def top3_numbers(probs: np.ndarray) -> list[tuple[int, float]]:
    return [(index_to_number(i), p) for i, p in top3(probs)]


def pocket_distribution(gamma: float, kappa: float) -> np.ndarray:
    """Von Mises kernel on pocket centres, normalised over the 37 pockets.

    gamma is the predicted wheel angle under the ball. kappa is the
    concentration: a large kappa puts most of the mass on the nearest
    pockets, and a kappa near the floor of the fit is almost flat. This
    kernel is the scatter from diamonds and frets that the integrator
    does not remove. It is fitted on calibration spins only.
    """
    kappa = float(max(kappa, 1e-6))
    delta = np.angle(np.exp(1j * (POCKET_ANGLES - float(gamma))))
    log_w = kappa * np.cos(delta)
    log_w -= log_w.max()
    weights = np.exp(log_w)
    return weights / weights.sum()


def uniform_distribution() -> np.ndarray:
    return np.full(N_POCKETS, 1.0 / N_POCKETS)
