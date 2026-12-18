"""Fit wheel constants on calibration spins only. Test spins are not used.

The exit-speed scale matches the measured speed when the ball leaves the
rim to the level-table critical speed. Drag coefficients a and b are fitted
to the calibration rim tracks. Tilt is a regression of exit speed on ball
angle; a weak fit is stored as zero. Pocket kappa maximises the calibration
log likelihood of the true pocket. Sector kappa does the same for the true
quadrant, with the quadrant kernel. The two concentrations are separate.
"""

from __future__ import annotations

import numpy as np
from scipy.optimize import least_squares

from roulette_pred.physics.model import (
    G,
    DynamicsConfig,
    drag_theta_curve,
    omega_crit_level,
)
from roulette_pred.pockets import pocket_distribution
from roulette_pred.sectors import sector_distribution, sector_of_index


def local_omega(time: np.ndarray, theta: np.ndarray, t_query: float, lookback: float = 0.30) -> float:
    mask = (time >= t_query - lookback) & (time <= t_query + 1e-9) & np.isfinite(theta)
    if int(mask.sum()) < 6:
        raise ValueError("not enough frames to estimate exit speed")
    # Degree 2, evaluated at t_query. A straight line would report the average
    # speed over the window, which is faster than the speed at the exit.
    coef = np.polyfit(time[mask] - t_query, theta[mask], 2)
    return float(coef[1])


def fit_exit_scale(spins: list, cfg: DynamicsConfig) -> float:
    speeds = []
    for spin in spins:
        try:
            speeds.append(abs(local_omega(spin.time, spin.theta, spin.t_exit)))
        except ValueError:
            continue
    if len(speeds) < 4:
        return 1.0
    base = omega_crit_level(cfg.copy())
    # omega_crit_level uses cfg.omega_crit_scale, so divide it back out.
    unit = base / cfg.omega_crit_scale
    scale = float(np.median(speeds) / unit)
    return float(np.clip(scale, 0.7, 1.3))


def fit_drag(spins: list) -> tuple[float, float]:
    pieces: list[tuple[np.ndarray, np.ndarray, float, float]] = []
    for spin in spins:
        mask = (
            (spin.time >= spin.t_start)
            & (spin.time <= spin.t_exit)
            & np.isfinite(spin.theta)
        )
        t = np.asarray(spin.time[mask], dtype=float)
        theta = np.asarray(spin.theta[mask], dtype=float)
        if len(t) < 20:
            continue
        early = t <= t[0] + 0.40
        if int(early.sum()) < 8:
            continue
        coef = np.polyfit(t[early] - t[0], theta[early], 2)
        omega0 = float(coef[1])
        theta0 = float(coef[2])
        pieces.append((t - t[0], theta, omega0, theta0))
    if len(pieces) < 3:
        return 1.0, 0.05

    def residual(ab: np.ndarray) -> np.ndarray:
        drag_a, drag_b = float(ab[0]), float(ab[1])
        chunks = []
        for times, theta, omega0, theta0 in pieces:
            pred = drag_theta_curve(omega0, theta0, drag_a, drag_b, times)
            chunks.append(pred - theta)
        return np.concatenate(chunks)

    fitted = least_squares(residual, x0=np.array([1.0, 0.05]), bounds=([0.0, 0.0], [8.0, 1.5]))
    return float(fitted.x[0]), float(fitted.x[1])


def fit_tilt(spins: list, cfg: DynamicsConfig) -> tuple[float, float]:
    """Return (tilt radians, phase). A weak regression is treated as a level table."""
    cosines = []
    sines = []
    speeds = []
    for spin in spins:
        try:
            omega = local_omega(spin.time, spin.theta, spin.t_exit)
            theta = float(np.interp(spin.t_exit, spin.time, spin.theta))
        except ValueError:
            continue
        cosines.append(np.cos(theta))
        sines.append(np.sin(theta))
        speeds.append(omega * omega)
    if len(speeds) < 8:
        return 0.0, 0.0
    y = np.asarray(speeds, dtype=float)
    design = np.column_stack([np.ones(len(y)), np.asarray(cosines), np.asarray(sines)])
    coef, _, _, _ = np.linalg.lstsq(design, y, rcond=None)
    pred = design @ coef
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    ss_res = float(np.sum((y - pred) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    if r2 < 0.05:
        return 0.0, 0.0
    amplitude = float(np.hypot(coef[1], coef[2]))
    phase = float(np.atan2(coef[2], coef[1]))
    cos_a = float(np.cos(cfg.alpha))
    delta = amplitude * (cos_a**2) / ((cfg.omega_crit_scale**2) * (G / cfg.r_rim))
    return float(np.clip(delta, 0.0, 0.05)), phase


def fit_kappa(gammas: list[float | None], pocket_indices: list[int]) -> float:
    usable = [(g, idx) for g, idx in zip(gammas, pocket_indices) if g is not None]
    if len(usable) < 4:
        return 8.0
    grid = np.geomspace(0.4, 40.0, 32)
    best_k = float(grid[0])
    best_ll = -np.inf
    for kappa in grid:
        ll = 0.0
        for gamma, idx in usable:
            prob = float(pocket_distribution(gamma, float(kappa))[idx])
            ll += np.log(max(prob, 1e-12))
        if ll > best_ll:
            best_ll = ll
            best_k = float(kappa)
    return best_k


def fit_sector_kappa(gammas: list[float | None], pocket_indices: list[int]) -> float:
    """Fit the quadrant kernel on calibration spins. The pocket kappa is not reused."""
    usable = [(g, idx) for g, idx in zip(gammas, pocket_indices) if g is not None]
    if len(usable) < 4:
        return 2.0
    grid = np.geomspace(0.05, 20.0, 32)
    best_k = float(grid[0])
    best_ll = -np.inf
    for kappa in grid:
        ll = 0.0
        for gamma, idx in usable:
            prob = float(sector_distribution(gamma, float(kappa))[sector_of_index(idx)])
            ll += np.log(max(prob, 1e-12))
        if ll > best_ll:
            best_ll = ll
            best_k = float(kappa)
    return best_k
