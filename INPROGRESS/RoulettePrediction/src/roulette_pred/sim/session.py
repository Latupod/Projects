"""Build one reproducible European-wheel session and render it to a video file."""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

from roulette_pred.physics.model import DynamicsConfig, RigidState, rollout_launch
from roulette_pred.pockets import POCKET_ANGLES, index_to_number
from roulette_pred.sim.render import CANON, render_oblique

FPS = 60.0
PRE_S = 0.35
SETTLE_S = 0.45
HOLD_S = 0.25
SOURCE_URL = "synthetic://one-wheel-session/seed-17"
TRUE_KAPPA = 8.0


def truth_config() -> DynamicsConfig:
    return DynamicsConfig(
        use_drag=True,
        use_deflectors=True,
        use_tilt=False,
        drag_a=2.0,
        drag_b=0.2,
        omega_crit_scale=1.0,
        deflector_angles=np.linspace(0.0, 2.0 * np.pi, 8, endpoint=False),
    )


@dataclass
class Spin:
    spin_id: str
    source_url: str
    video: str
    fps: float
    t_start: float
    t_exit: float
    t_rest: float
    settled_number: int
    settled_pocket_index: int
    track_kept: bool
    time: np.ndarray
    theta_true: np.ndarray
    phi_true: np.ndarray
    r_true: np.ndarray
    ball_on: np.ndarray
    theta: np.ndarray = field(default_factory=lambda: np.array([]))
    phi: np.ndarray = field(default_factory=lambda: np.array([]))
    r: np.ndarray = field(default_factory=lambda: np.array([]))
    frame0: int = 0
    notes: str = "Ground truth from the local synthetic session, same schema as a hand label."

    def label_dict(self) -> dict:
        return {
            "spin_id": self.spin_id,
            "source_url": self.source_url,
            "video": self.video,
            "fps": self.fps,
            "t_start": self.t_start,
            "t_exit": self.t_exit,
            "t_rest": self.t_rest,
            "settled_number": self.settled_number,
            "settled_pocket_index": self.settled_pocket_index,
            "track_kept": self.track_kept,
            "notes": self.notes,
        }


def _visual_frac(radius_m: float) -> float:
    if not np.isfinite(radius_m):
        return 0.93
    return float(np.clip(0.93 * (radius_m / 0.40), 0.55, 0.97))


def _try_launch(rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, object, RigidState]:
    cfg = truth_config()
    state = RigidState(
        theta=float(rng.uniform(0.0, 2.0 * np.pi)),
        omega=float(rng.uniform(14.0, 22.0)),
        acc=0.0,
        phi=float(rng.uniform(0.0, 2.0 * np.pi)),
        phi_omega=float(rng.uniform(-6.0, -3.0)),
        phi_acc=0.2,
    )
    rel_t, theta, phi, radius, impact = rollout_launch(state, cfg, 1.0 / FPS)
    return rel_t, theta, phi, radius, impact, state


def simulate_spin(rng: np.random.Generator, spin_id: str, video: str) -> Spin:
    impact = None
    rel_t = theta = phi = radius = state = None
    for _ in range(8):
        rel_t, theta, phi, radius, impact, state = _try_launch(rng)
        if impact.reached and impact.t_impact > impact.t_exit:
            break
    else:
        raise RuntimeError(f"{spin_id} never produced a completed fall")

    offset = float(rng.vonmises(0.0, TRUE_KAPPA))
    pocket = int(np.mod(np.rint(np.mod(impact.gamma + offset, 2.0 * np.pi) / (2.0 * np.pi / 37.0)), 37))
    pre_n = int(round(PRE_S * FPS))
    settle_n = int(round(SETTLE_S * FPS))
    hold_n = int(round(HOLD_S * FPS))

    thetas: list[float] = []
    phis: list[float] = []
    radii: list[float] = []
    ball: list[bool] = []

    for index in range(pre_n):
        tau = (index - pre_n) / FPS
        phis.append(state.phi + state.phi_omega * tau + 0.5 * state.phi_acc * tau * tau)
        thetas.append(np.nan)
        radii.append(np.nan)
        ball.append(False)

    for th, ph, rad in zip(theta, phi, radius):
        thetas.append(float(th))
        phis.append(float(ph))
        radii.append(float(rad))
        ball.append(True)

    phi_speed = float(state.phi_omega)
    if len(phi) >= 2:
        phi_speed = float((phi[-1] - phi[-2]) * FPS)
    theta_speed = float(state.omega)
    if len(theta) >= 2:
        theta_speed = float((theta[-1] - theta[-2]) * FPS)
    phi_now = float(phi[-1])
    theta_now = float(theta[-1])
    pocket_gamma = float(POCKET_ANGLES[pocket])

    for index in range(1, settle_n + 1):
        step = index / FPS
        phi_now_i = phi_now + phi_speed * step
        target = phi_now_i + pocket_gamma
        # Shortest-angle blend from the impact angle toward the pocket.
        blend = index / settle_n
        delta = float(np.angle(np.exp(1j * (target - theta_now))))
        thetas.append(theta_now + blend * delta + theta_speed * step * (1.0 - blend) * 0.0)
        phis.append(phi_now_i)
        radii.append(float(0.30 + blend * (0.40 * 0.68 / 0.93 - 0.30)))
        ball.append(True)

    phi_hold = phis[-1]
    theta_hold = phi_hold + pocket_gamma
    for index in range(1, hold_n + 1):
        phi_hold = phi_hold + phi_speed / FPS
        theta_hold = phi_hold + pocket_gamma
        phis.append(phi_hold)
        thetas.append(theta_hold)
        radii.append(0.40 * 0.68 / 0.93)
        ball.append(True)

    n = len(thetas)
    time = np.arange(n, dtype=float) / FPS
    t_start = pre_n / FPS
    t_exit = t_start + float(impact.t_exit)
    t_rest = (pre_n + len(theta) + settle_n) / FPS
    if not (t_start < t_exit < t_rest < time[-1] + 1e-9):
        raise RuntimeError(f"{spin_id} clock is inconsistent: {t_start}, {t_exit}, {t_rest}, {time[-1]}")
    return Spin(
        spin_id=spin_id,
        source_url=SOURCE_URL,
        video=video,
        fps=FPS,
        t_start=t_start,
        t_exit=t_exit,
        t_rest=t_rest,
        settled_number=index_to_number(pocket),
        settled_pocket_index=pocket,
        track_kept=False,
        time=time,
        theta_true=np.asarray(thetas, dtype=float),
        phi_true=np.asarray(phis, dtype=float),
        r_true=np.asarray(radii, dtype=float),
        ball_on=np.asarray(ball, dtype=bool),
    )


def shift_to_session(spins: list[Spin]) -> None:
    cursor = 0
    for spin in spins:
        spin.frame0 = cursor
        spin.time = spin.time + cursor / FPS
        spin.t_start += cursor / FPS
        spin.t_exit += cursor / FPS
        spin.t_rest += cursor / FPS
        cursor += len(spin.time)


def write_video(path, spins: list[Spin]):
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (CANON, CANON))
    actual = path
    if not writer.isOpened():
        actual = path.with_suffix(".avi")
        writer = cv2.VideoWriter(str(actual), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (CANON, CANON))
        if not writer.isOpened():
            raise RuntimeError("could not open a video writer")
    for spin_index, spin in enumerate(spins):
        for theta, phi, radius, on in zip(spin.theta_true, spin.phi_true, spin.r_true, spin.ball_on):
            frame = render_oblique(
                float(phi) if np.isfinite(phi) else 0.0,
                float(theta) if np.isfinite(theta) else 0.0,
                _visual_frac(float(radius) if np.isfinite(radius) else 0.40),
                bool(on) and np.isfinite(theta),
            )
            writer.write(frame)
        print(f"  rendered {spin.spin_id} ({spin_index + 1}/{len(spins)})", flush=True)
    writer.release()
    return actual


def smooth_noise(rng: np.random.Generator, n: int, sigma: float) -> np.ndarray:
    if sigma <= 0 or n == 0:
        return np.zeros(n)
    white = rng.normal(0.0, 1.0, size=n)
    kernel = np.array([1.0, 2.0, 3.0, 2.0, 1.0])
    kernel /= kernel.sum()
    coloured = np.convolve(white, kernel, mode="same")
    scale = sigma / (float(np.std(coloured)) + 1e-8)
    return coloured * scale
