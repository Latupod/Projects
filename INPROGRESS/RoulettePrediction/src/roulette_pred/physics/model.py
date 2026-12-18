"""Physics predictor: rim motion, then a fall, then a pocket or quadrant kernel.

A caller hands in the tracked angles up to one cutoff. Nothing after that
cutoff is read. The steps are:

1. Fit the ball and rotor state at the cutoff from the last half-second.

2. Stay on the rim until the ball is slow enough to leave. On a level table
   that speed is omega^2 = (g / r) tan(alpha), the Small and Tse condition.

3. Fall inward. Radius follows the Small and Tse radial law. The ball keeps
   the angular speed it had when it left the rim, slowed by the same drag
   law if drag is on.

4. gamma is the wheel angle under the ball when the radius reaches the
   deflector circle: (theta - phi) mod 2 pi. With discrete deflectors, the
   ball then slides on to the next diamond, and the rotor keeps turning.
   
5. A von Mises kernel around gamma becomes either 37 pocket probabilities
   or 4 quadrant probabilities. Those two kernels are fitted separately.
   The quadrant probabilities are not a sum of the pocket probabilities.

Flags on DynamicsConfig select the extensions. The level model leaves them
off: constant angular acceleration, no diamonds, no tilt. Drag replaces the
constant acceleration with -(a + b |omega|) sign(omega). Deflectors replace
the continuous landing with the next diamond. Tilt makes the exit speed
depend on where the ball is on the rim. Uncertainty draws nearby states
from the tracking fit and averages the resulting distributions.

Strzalko et al. discuss the fuller force balance. This module keeps the
Small and Tse radial law and adds only drag, diamonds, and tilt.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from roulette_pred.pockets import pocket_distribution, uniform_distribution
from roulette_pred.sectors import sector_distribution, uniform_sector_distribution

G = 9.81
FALL_DT = 0.002
TILT_DT = 0.001
MAX_RIM_S = 15.0
MAX_FALL_S = 3.0


@dataclass
class DynamicsConfig:
    # kappa spreads the pocket kernel. sector_kappa spreads the quadrant kernel.
    # They are fitted on different losses and must not be copied onto each other.
    use_drag: bool = False
    use_deflectors: bool = False
    use_tilt: bool = False
    n_uncertainty: int = 0
    cov_scale: float = 1.0
    kappa: float = 8.0
    sector_kappa: float = 2.0
    omega_crit_scale: float = 1.0
    drag_a: float = 1.0
    drag_b: float = 0.05
    tilt: float = 0.0
    tilt_phase: float = 0.0
    deflector_angles: np.ndarray = field(
        default_factory=lambda: np.linspace(0.0, 2.0 * np.pi, 8, endpoint=False)
    )
    r_rim: float = 0.40
    r_defl: float = 0.30
    alpha: float = float(np.deg2rad(18.0))

    def copy(self) -> DynamicsConfig:
        return replace(self, deflector_angles=np.array(self.deflector_angles, dtype=float))


@dataclass
class RigidState:
    # theta, omega, acc: ball angle, speed, and acceleration at the cutoff.
    # phi, phi_omega, phi_acc: the same three numbers for the rotor.
    theta: float
    omega: float
    acc: float
    phi: float
    phi_omega: float
    phi_acc: float


@dataclass
class Impact:
    # gamma is the prediction the kernels see. reached is false if the fall
    # never got to the deflector radius, and the caller then returns a uniform guess.
    reached: bool
    t_exit: float
    t_impact: float
    theta: float
    phi: float
    gamma: float


def omega_crit_level(cfg: DynamicsConfig) -> float:
    return float(
        cfg.omega_crit_scale * np.sqrt((G / cfg.r_rim) * np.tan(cfg.alpha))
    )


def omega_crit_at(cfg: DynamicsConfig, theta: float) -> float:
    # Tilt changes the local incline, so the exit speed depends on ball angle.
    if not cfg.use_tilt or abs(cfg.tilt) < 1e-12:
        return omega_crit_level(cfg)
    argument = cfg.alpha + cfg.tilt * np.cos(theta - cfg.tilt_phase)
    argument = float(np.clip(argument, 1e-3, np.pi / 2 - 1e-3))
    return float(cfg.omega_crit_scale * np.sqrt((G / cfg.r_rim) * np.tan(argument)))


def angular_acceleration(omega: float, acc_const: float, cfg: DynamicsConfig) -> float:
    if not cfg.use_drag:
        return float(acc_const)
    if omega == 0.0:
        return 0.0
    return float(-np.sign(omega) * (cfg.drag_a + cfg.drag_b * abs(omega)))


def _drag_motion(omega0: float, theta0: float, drag_a: float, drag_b: float, t: float) -> tuple[float, float]:
    sign = 1.0 if omega0 >= 0.0 else -1.0
    speed0 = abs(omega0)
    if drag_b < 1e-8:
        speed = speed0 - drag_a * t
        theta = theta0 + sign * (speed0 * t - 0.5 * drag_a * t * t)
        return sign * speed, theta
    speed = (speed0 + drag_a / drag_b) * np.exp(-drag_b * t) - drag_a / drag_b
    travelled = (speed0 + drag_a / drag_b) * (1.0 - np.exp(-drag_b * t)) / drag_b - (drag_a / drag_b) * t
    return float(sign * speed), float(theta0 + sign * travelled)


def time_to_crit_constant(omega: float, acc: float, omega_crit: float) -> float | None:
    if abs(omega) <= omega_crit:
        return 0.0
    if omega > 0.0:
        if acc >= -1e-8:
            return None
        return float((omega_crit - omega) / acc)
    if acc <= 1e-8:
        return None
    return float((-omega_crit - omega) / acc)


def time_to_crit_drag(omega: float, drag_a: float, drag_b: float, omega_crit: float) -> float | None:
    speed0 = abs(omega)
    if speed0 <= omega_crit:
        return 0.0
    if drag_a <= 0.0 and drag_b <= 0.0:
        return None
    if drag_b < 1e-8:
        return time_to_crit_constant(omega, -drag_a * np.sign(omega if omega != 0 else 1.0), omega_crit)
    return float((1.0 / drag_b) * np.log((drag_a + drag_b * speed0) / (drag_a + drag_b * omega_crit)))


def rim_state_at(state: RigidState, cfg: DynamicsConfig, t: float) -> RigidState:
    # The rotor is always a quadratic. The ball is a quadratic on the level
    # model, and the closed-form drag curve when drag is on and tilt is off.
    # Tilt keeps the constant-acceleration step and is integrated separately.
    phi = state.phi + state.phi_omega * t + 0.5 * state.phi_acc * t * t
    phi_omega = state.phi_omega + state.phi_acc * t
    if cfg.use_drag and not cfg.use_tilt:
        omega, theta = _drag_motion(state.omega, state.theta, cfg.drag_a, cfg.drag_b, t)
        acc = angular_acceleration(omega, state.acc, cfg)
    else:
        theta = state.theta + state.omega * t + 0.5 * state.acc * t * t
        omega = state.omega + state.acc * t
        acc = state.acc
    return RigidState(theta, omega, acc, phi, phi_omega, state.phi_acc)


def exit_time(state: RigidState, cfg: DynamicsConfig) -> float | None:
    if cfg.use_tilt and abs(cfg.tilt) > 1e-8:
        return _exit_time_tilt(state, cfg)
    crit = omega_crit_level(cfg)
    if cfg.use_drag:
        return time_to_crit_drag(state.omega, cfg.drag_a, cfg.drag_b, crit)
    return time_to_crit_constant(state.omega, state.acc, crit)


def _exit_time_tilt(state: RigidState, cfg: DynamicsConfig) -> float | None:
    theta = state.theta
    omega = state.omega
    steps = int(MAX_RIM_S / TILT_DT)
    for step in range(steps + 1):
        if abs(omega) <= omega_crit_at(cfg, theta):
            return float(step * TILT_DT)
        acc = angular_acceleration(omega, state.acc, cfg)
        omega = omega + acc * TILT_DT
        theta = theta + omega * TILT_DT
    return None


def _slide_to_deflector(
    theta: float,
    omega: float,
    phi: float,
    phi_omega: float,
    phi_acc: float,
    angles: np.ndarray,
) -> tuple[float, float, float]:
    # Carry the ball on to the next diamond. The rotor keeps turning during
    # the slide, and gamma is taken after the slide.
    if abs(omega) < 1e-4 or len(angles) == 0:
        return theta, phi, 0.0
    if omega >= 0.0:
        ahead = np.mod(angles - theta, 2.0 * np.pi)
    else:
        ahead = np.mod(theta - angles, 2.0 * np.pi)
    nearest = int(np.argmin(ahead))
    distance = float(ahead[nearest])
    dt = distance / abs(omega)
    theta = theta + np.sign(omega) * distance
    phi = phi + phi_omega * dt + 0.5 * phi_acc * dt * dt
    return float(theta), float(phi), float(dt)


def drag_theta_curve(
    omega0: float,
    theta0: float,
    drag_a: float,
    drag_b: float,
    times: np.ndarray,
) -> np.ndarray:
    """Unwrapped ball angle under speed-dependent drag, vectorised in time."""
    t = np.asarray(times, dtype=float)
    sign = 1.0 if omega0 >= 0.0 else -1.0
    speed0 = abs(float(omega0))
    if drag_b < 1e-8:
        travelled = speed0 * t - 0.5 * drag_a * t * t
    else:
        travelled = (speed0 + drag_a / drag_b) * (1.0 - np.exp(-drag_b * t)) / drag_b
        travelled = travelled - (drag_a / drag_b) * t
    return theta0 + sign * travelled


def _fall_loop(state: RigidState, cfg: DynamicsConfig, frame_dt: float | None = None):
    # Semi-implicit Euler from the rim down to r_defl. Horizontal angular
    # speed is kept and only slowed by drag. The ball is not allowed to
    # climb back outside the rim.
    r = cfg.r_rim
    vr = 0.0
    theta = state.theta
    omega = state.omega
    phi = state.phi
    phi_omega = state.phi_omega
    phi_acc = state.phi_acc
    t = 0.0
    reached = False
    samples: list[tuple[float, float, float, float]] = []
    next_sample = 0.0
    steps = int(MAX_FALL_S / FALL_DT)
    cos_a = float(np.cos(cfg.alpha))
    sin_a = float(np.sin(cfg.alpha))
    for _ in range(steps):
        if frame_dt is not None and t + 1e-12 >= next_sample:
            samples.append((t, theta, phi, r))
            next_sample += frame_dt
        if r <= cfg.r_defl:
            reached = True
            break
        acc = angular_acceleration(omega, state.acc, cfg)
        r_ddot = r * omega * omega * cos_a - G * sin_a
        omega = omega + acc * FALL_DT
        theta = theta + omega * FALL_DT
        vr = vr + r_ddot * FALL_DT
        r = r + vr * FALL_DT
        if r > cfg.r_rim:
            r = cfg.r_rim
            if vr > 0.0:
                vr = 0.0
        phi_omega = phi_omega + phi_acc * FALL_DT
        phi = phi + phi_omega * FALL_DT
        t += FALL_DT
    extra = 0.0
    if reached and cfg.use_deflectors:
        theta, phi, extra = _slide_to_deflector(
            theta, omega, phi, phi_omega, phi_acc, np.asarray(cfg.deflector_angles, dtype=float)
        )
        t_slide = t + extra
        if frame_dt is not None:
            while next_sample <= t_slide + 1e-12:
                frac = 0.0 if extra == 0 else min(1.0, (next_sample - (t_slide - extra)) / extra)
                samples.append((next_sample, theta, phi, cfg.r_defl))
                next_sample += frame_dt
                if frac >= 1.0 and next_sample > t_slide:
                    break
    # Wheel angle under the ball. Pocket 0 sits at gamma = 0.
    gamma = float(np.mod(theta - phi, 2.0 * np.pi))
    impact = Impact(reached, 0.0, t + extra, float(theta), float(phi), gamma)
    return impact, samples


def fall_from(state: RigidState, cfg: DynamicsConfig) -> Impact:
    impact, _samples = _fall_loop(state, cfg, frame_dt=None)
    return impact


def rollout_launch(
    state: RigidState,
    cfg: DynamicsConfig,
    frame_dt: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, Impact]:
    """Angles from the launch instant until the ball reaches a deflector."""
    t_exit = exit_time(state, cfg)
    if t_exit is None or t_exit > MAX_RIM_S:
        raise RuntimeError("the ball did not leave the rim")
    times: list[float] = []
    thetas: list[float] = []
    phis: list[float] = []
    radii: list[float] = []
    t = 0.0
    while t < t_exit - 1e-8:
        at = rim_state_at(state, cfg, t)
        times.append(t)
        thetas.append(at.theta)
        phis.append(at.phi)
        radii.append(cfg.r_rim)
        t += frame_dt
    at_exit = rim_state_at(state, cfg, t_exit)
    impact, samples = _fall_loop(at_exit, cfg, frame_dt=frame_dt)
    impact.t_exit = float(t_exit)
    impact.t_impact = float(t_exit + impact.t_impact)
    for rel_t, th, ph, radius in samples:
        times.append(t_exit + rel_t)
        thetas.append(th)
        phis.append(ph)
        radii.append(radius)
    return (
        np.asarray(times),
        np.asarray(thetas),
        np.asarray(phis),
        np.asarray(radii),
        impact,
    )


def impact_from_state(state: RigidState, cfg: DynamicsConfig) -> Impact:
    t_exit = exit_time(state, cfg)
    if t_exit is None or t_exit > MAX_RIM_S:
        return Impact(False, float("inf"), float("inf"), state.theta, state.phi, 0.0)
    at_exit = rim_state_at(state, cfg, t_exit) if t_exit > 0.0 else state
    if cfg.use_tilt and abs(cfg.tilt) > 1e-8 and t_exit > 0.0:
        at_exit = _state_after_tilt_rim(state, cfg, t_exit)
    landed = fall_from(at_exit, cfg)
    landed.t_exit = float(t_exit)
    landed.t_impact = float(t_exit + landed.t_impact)
    return landed


def _state_after_tilt_rim(state: RigidState, cfg: DynamicsConfig, t_exit: float) -> RigidState:
    theta = state.theta
    omega = state.omega
    steps = int(round(t_exit / TILT_DT))
    for _ in range(steps):
        acc = angular_acceleration(omega, state.acc, cfg)
        omega = omega + acc * TILT_DT
        theta = theta + omega * TILT_DT
    phi = state.phi + state.phi_omega * t_exit + 0.5 * state.phi_acc * t_exit * t_exit
    phi_omega = state.phi_omega + state.phi_acc * t_exit
    acc = angular_acceleration(omega, state.acc, cfg)
    return RigidState(theta, omega, acc, phi, phi_omega, state.phi_acc)


def _quad_fit(time: np.ndarray, values: np.ndarray) -> tuple[float, float, float, np.ndarray]:
    # Time is shifted so the last sample is t = 0. The constant term is then
    # the angle at the cutoff, the linear term is the speed, and twice the
    # quadratic term is the acceleration. The covariance is pushed through
    # that same map, from polynomial coefficients to (angle, speed, acc).
    x = np.asarray(time, dtype=float) - float(time[-1])
    y = np.asarray(values, dtype=float)
    coef = np.polyfit(x, y, 2)
    design = np.column_stack([x**2, x, np.ones_like(x)])
    residual = y - design @ coef
    dof = max(len(x) - 3, 1)
    variance = float(np.dot(residual, residual) / dof)
    gram = design.T @ design
    try:
        gram_inv = np.linalg.inv(gram)
    except np.linalg.LinAlgError:
        gram_inv = np.linalg.pinv(gram)
    cov_coef = variance * gram_inv
    jacobian = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [2.0, 0.0, 0.0]])
    cov = jacobian @ cov_coef @ jacobian.T
    y0 = float(coef[2])
    vel = float(coef[1])
    acc = float(2.0 * coef[0])
    return y0, vel, acc, cov


def estimate_state(time: np.ndarray, theta: np.ndarray, phi: np.ndarray) -> tuple[RigidState, np.ndarray]:
    finite = np.isfinite(time) & np.isfinite(theta) & np.isfinite(phi)
    time = np.asarray(time, dtype=float)[finite]
    theta = np.asarray(theta, dtype=float)[finite]
    phi = np.asarray(phi, dtype=float)[finite]
    if len(time) < 8:
        raise ValueError("need at least 8 tracked frames to estimate a state")
    # A quadratic over the whole rim is a bad local speed. Drag is not a parabola.
    # The state that gets integrated is the state at the cutoff, so fit the last half-second.
    if float(time[-1] - time[0]) > 0.55 and int(np.sum(time >= time[-1] - 0.50)) >= 8:
        recent = time >= time[-1] - 0.50
        time, theta, phi = time[recent], theta[recent], phi[recent]
    th, om, acc, cov_th = _quad_fit(time, theta)
    ph, pom, pacc, cov_ph = _quad_fit(time, phi)
    state = RigidState(th, om, acc, ph, pom, pacc)
    cov = np.zeros((6, 6), dtype=float)
    cov[:3, :3] = cov_th
    cov[3:, 3:] = cov_ph
    cov = 0.5 * (cov + cov.T) + np.eye(6) * 1e-12
    return state, cov


def _sample_states(
    state: RigidState,
    cov: np.ndarray,
    n: int,
    rng: np.random.Generator,
    cov_scale: float,
) -> list[RigidState]:
    mean = np.array(
        [state.theta, state.omega, state.acc, state.phi, state.phi_omega, state.phi_acc],
        dtype=float,
    )
    scaled = cov_scale * cov
    scaled = 0.5 * (scaled + scaled.T)
    eigenvalues, eigenvectors = np.linalg.eigh(scaled)
    eigenvalues = np.clip(eigenvalues, 1e-12, None)
    safe = eigenvectors @ np.diag(eigenvalues) @ eigenvectors.T
    draws = rng.multivariate_normal(mean, safe, size=n)
    return [
        RigidState(*[float(value) for value in draw])
        for draw in draws
    ]


def distribution_from_series(
    time: np.ndarray,
    theta: np.ndarray,
    phi: np.ndarray,
    cfg: DynamicsConfig,
    rng: np.random.Generator,
) -> np.ndarray:
    """37 probabilities from a series that already ends at the cutoff.

    One state gives one gamma and one pocket kernel. Uncertainty averages
    the kernels from several nearby states. A failed fit, or a fall that
    never reaches the deflector radius, returns the uniform 1/37.
    """
    try:
        state, cov = estimate_state(time, theta, phi)
    except ValueError:
        return uniform_distribution()
    if cfg.n_uncertainty <= 1:
        landed = impact_from_state(state, cfg)
        if not landed.reached:
            return uniform_distribution()
        return pocket_distribution(landed.gamma, cfg.kappa)
    states = _sample_states(state, cov, cfg.n_uncertainty, rng, cfg.cov_scale)
    parts = []
    for draw in states:
        landed = impact_from_state(draw, cfg)
        if landed.reached:
            parts.append(pocket_distribution(landed.gamma, cfg.kappa))
        else:
            parts.append(uniform_distribution())
    return np.mean(parts, axis=0)


def sector_distribution_from_series(
    time: np.ndarray,
    theta: np.ndarray,
    phi: np.ndarray,
    cfg: DynamicsConfig,
    rng: np.random.Generator,
) -> np.ndarray:
    """4 quadrant probabilities from the impact angle.

    Same gamma as the pocket model, then the quadrant kernel with its own
    sector_kappa. These probabilities are not a sum of the 37 pocket ones.
    """
    try:
        state, cov = estimate_state(time, theta, phi)
    except ValueError:
        return uniform_sector_distribution()
    if cfg.n_uncertainty <= 1:
        landed = impact_from_state(state, cfg)
        if not landed.reached:
            return uniform_sector_distribution()
        return sector_distribution(landed.gamma, cfg.sector_kappa)
    states = _sample_states(state, cov, cfg.n_uncertainty, rng, cfg.cov_scale)
    parts = []
    for draw in states:
        landed = impact_from_state(draw, cfg)
        if landed.reached:
            parts.append(sector_distribution(landed.gamma, cfg.sector_kappa))
        else:
            parts.append(uniform_sector_distribution())
    return np.mean(parts, axis=0)


def gamma_cloud(
    time: np.ndarray,
    theta: np.ndarray,
    phi: np.ndarray,
    cfg: DynamicsConfig,
    rng: np.random.Generator,
    n: int = 12,
) -> np.ndarray:
    """Impact angles from draws of the tracking covariance. Empty if none land."""
    try:
        state, cov = estimate_state(time, theta, phi)
    except ValueError:
        return np.array([])
    draws = _sample_states(state, cov, n, rng, cfg.cov_scale)
    gammas = []
    for draw in draws:
        landed = impact_from_state(draw, cfg)
        if landed.reached:
            gammas.append(landed.gamma)
    return np.asarray(gammas, dtype=float)


def gamma_from_series(
    time: np.ndarray,
    theta: np.ndarray,
    phi: np.ndarray,
    cfg: DynamicsConfig,
) -> tuple[float | None, RigidState | None, np.ndarray | None]:
    try:
        state, cov = estimate_state(time, theta, phi)
    except ValueError:
        return None, None, None
    landed = impact_from_state(state, cfg)
    if not landed.reached:
        return None, state, cov
    return landed.gamma, state, cov
