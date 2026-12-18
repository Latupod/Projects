"""Cutoff clocks. t_exit selects a frame; it is not a model feature."""

from __future__ import annotations

import numpy as np

CUTOFFS = ("early", "mid", "pre_drop")
PRE_DROP_LEAD_S = 0.25
MIN_FRAMES = 8


def cutoff_time(
    time: np.ndarray,
    theta: np.ndarray,
    t_start: float,
    t_exit: float,
    name: str,
) -> float | None:
    if name == "mid":
        return 0.5 * (t_start + t_exit)
    if name == "pre_drop":
        return t_exit - PRE_DROP_LEAD_S
    if name != "early":
        raise ValueError(name)
    finite = np.isfinite(time) & np.isfinite(theta) & (time >= t_start)
    if int(finite.sum()) < MIN_FRAMES:
        return None
    t = time[finite]
    th = theta[finite]
    th0 = float(np.interp(t_start, t, th))
    probe = t <= t_start + 0.15
    if int(probe.sum()) < 2:
        probe = np.ones(len(t), dtype=bool)
        probe[3:] = False
    direction = np.sign(float(np.mean(th[probe]) - th0))
    if direction == 0.0:
        direction = 1.0
    for instant, angle in zip(t, th):
        if direction * (float(angle) - th0) >= 2.0 * np.pi:
            if instant > t_start + 0.05:
                return float(instant)
    return None


def slice_window(
    time: np.ndarray,
    theta: np.ndarray,
    phi: np.ndarray,
    radius: np.ndarray,
    t_start: float,
    t_cut: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray] | None:
    # Keep frames from t_start through the cutoff. A sample after the cutoff
    # is an error, because that frame would leak the rest of the spin.
    mask = (
        (time >= t_start - 1e-9)
        & (time <= t_cut + 1e-9)
        & np.isfinite(theta)
        & np.isfinite(phi)
    )
    if int(mask.sum()) < MIN_FRAMES:
        return None
    if float(np.max(time[mask])) > t_cut + 1e-6:
        raise RuntimeError("window leaked past the cutoff")
    return time[mask], theta[mask], phi[mask], radius[mask]


def downsample(
    time: np.ndarray,
    theta: np.ndarray,
    phi: np.ndarray,
    radius: np.ndarray,
    stride: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    step = max(int(stride), 1)
    return time[::step], theta[::step], phi[::step], radius[::step]
