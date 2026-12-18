"""Fast checks for the physics, the bet math, and the ellipse convention."""

from __future__ import annotations

import csv
import tempfile
from pathlib import Path

import cv2
import numpy as np

from roulette_pred.eval.humans import score_sheet
from roulette_pred.eval.metrics import (
    aggregate,
    aggregate_sectors,
    score_distribution,
    score_ranked_numbers,
    score_sector,
)
from roulette_pred.perception.track import (
    AngleConvention,
    Crop,
    apply_crop,
    detect,
    draw_overlay,
    fit_wheel_ellipse,
)
from roulette_pred.physics.fit import fit_drag
from roulette_pred.physics.model import (
    G,
    DynamicsConfig,
    RigidState,
    _exit_time_tilt,
    exit_time,
    impact_from_state,
    omega_crit_level,
    time_to_crit_drag,
)
from roulette_pred.pockets import N_POCKETS, circular_pocket_distance, pocket_distribution, uniform_distribution
from roulette_pred.sectors import (
    N_SECTORS,
    SECTOR_COUNTS,
    SECTOR_OF_INDEX,
    sector_distribution,
    sector_of_index,
    uniform_sector_distribution,
)
from roulette_pred.schema import write_label
from roulette_pred.sim.render import render_oblique
from roulette_pred.sim.session import simulate_spin
from roulette_pred.windows import slice_window


def _wrap(angle: float) -> float:
    return float(np.angle(np.exp(1j * angle)))


def _check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def check_physics() -> None:
    cfg = DynamicsConfig()
    crit = omega_crit_level(cfg)
    radial = cfg.r_rim * crit**2 * np.cos(cfg.alpha) - G * np.sin(cfg.alpha)
    _check(abs(radial) < 1e-6, f"critical radial acceleration is {radial}")

    level = DynamicsConfig(use_drag=False)
    state = RigidState(0.0, 16.0, -3.3, 0.4, -4.0, 0.2)
    expected = (omega_crit_level(level) - 16.0) / -3.3
    got = exit_time(state, level)
    _check(got is not None and abs(got - expected) < 1e-6, f"level exit {got} != {expected}")

    drag = DynamicsConfig(use_drag=True, drag_a=2.0, drag_b=0.2, use_deflectors=False)
    drag_state = RigidState(0.2, 18.0, 0.0, 1.0, -4.5, 0.2)
    analytic = time_to_crit_drag(18.0, 2.0, 0.2, omega_crit_level(drag))
    _check(abs(exit_time(drag_state, drag) - analytic) < 1e-6, "drag exit time drifted")

    tilted = drag.copy()
    tilted.use_tilt = True
    tilted.tilt = 1e-4
    numeric = _exit_time_tilt(drag_state, tilted)
    _check(numeric is not None and abs(numeric - analytic) < 0.05, f"tiny tilt exit {numeric} vs {analytic}")
    tilted.tilt = 0.02
    shifted = _exit_time_tilt(drag_state, tilted)
    _check(shifted is not None and abs(shifted - analytic) > 0.01, "a 0.02 rad tilt did not move the exit")

    landed = impact_from_state(drag_state, drag)
    _check(landed.reached, "fall did not reach the deflector radius")
    discrete = drag.copy()
    discrete.use_deflectors = True
    discrete.deflector_angles = np.linspace(0.0, 2.0 * np.pi, 8, endpoint=False)
    hit = impact_from_state(drag_state, discrete)
    gaps = np.minimum(
        np.mod(hit.theta - discrete.deflector_angles, 2.0 * np.pi),
        np.mod(discrete.deflector_angles - hit.theta, 2.0 * np.pi),
    )
    _check(hit.reached and float(gaps.min()) < 1e-3, "discrete model did not land on a deflector")
    probs = pocket_distribution(1.0, 6.0)
    _check(abs(float(probs.sum()) - 1.0) < 1e-9, "distribution is not normalised")


def check_metrics() -> None:
    _check(circular_pocket_distance(0, 36) == 1, "wheel distance wraps")
    rows = [score_distribution(uniform_distribution(), pocket) for pocket in range(N_POCKETS)]
    summary = aggregate(rows, 0.0, np.random.default_rng(0))
    _check(abs(summary.profit_per_unit_straight + 1.0 / 37.0) < 1e-9, "straight chance return")
    _check(abs(summary.profit_per_unit_top3 + 1.0 / 37.0) < 1e-9, "top-3 chance return")
    _check(abs(summary.mean_points - 6.0 / 37.0) < 1e-9, "chance points")
    _check(abs(summary.log_loss - np.log(37.0)) < 1e-9, "uniform log loss")
    guessed = score_ranked_numbers([17, 32, 0], 17)
    _check(guessed.points == 3 and guessed.profit_straight == 35.0 and guessed.profit_top3 == 33.0, "human row")
    times = np.linspace(0.0, 0.8, 17)
    window = slice_window(times, times, times, np.full(17, 0.4), 0.0, 0.4)
    _check(window is not None and float(window[0].max()) <= 0.4 + 1e-9, "cutoff leak")
    _check(SECTOR_COUNTS == (10, 9, 9, 9), f"quadrant counts {SECTOR_COUNTS}")
    _check(set(SECTOR_OF_INDEX.tolist()) == {0, 1, 2, 3}, "quadrant map")
    _check(int(np.sum(np.bincount(SECTOR_OF_INDEX, minlength=N_SECTORS))) == N_POCKETS, "quadrant cover")
    _check(sector_of_index(0) == 0 and sector_of_index(9) == 0 and sector_of_index(10) == 1, "quadrant edges")
    _check(sector_of_index(18) == 1 and sector_of_index(19) == 2 and sector_of_index(28) == 3, "quadrant edges")
    sector_rows = [score_sector(uniform_sector_distribution(), pocket) for pocket in range(N_POCKETS)]
    sector_summary = aggregate_sectors(sector_rows, 0.0, np.random.default_rng(0))
    _check(abs(sector_summary.log_loss - np.log(4.0)) < 1e-9, "uniform sector log loss")
    _check(abs(sector_summary.profit_per_unit + 1.0 / 37.0) < 1e-9, "sector chance return")
    _check(abs(sector_summary.hit_rate - 10.0 / 37.0) < 1e-9, "uniform sector names quadrant 0")
    sure = np.array([1.0, 0.0, 0.0, 0.0])
    hit = score_sector(sure, 0)
    miss = score_sector(sure, 10)
    _check(hit.hit == 1 and hit.units == 10 and hit.profit == 26.0, "quadrant hit bet")
    _check(miss.hit == 0 and miss.profit == -10.0, "quadrant miss bet")
    peaked = sector_distribution(0.0, 4.0)
    _check(abs(float(peaked.sum()) - 1.0) < 1e-9 and int(np.argmax(peaked)) == 0, "sector kernel")


def check_drag_recovery() -> None:
    rng = np.random.default_rng(17)
    spins = []
    for index in range(6):
        spin = simulate_spin(rng, f"fit_{index:03d}", "memory")
        spin.theta = spin.theta_true.copy()
        spin.phi = spin.phi_true.copy()
        spins.append(spin)
    drag_a, drag_b = fit_drag(spins)
    print(f"  drag recovery a={drag_a:.3f} b={drag_b:.3f}", flush=True)
    _check(abs(drag_a - 2.0) < 0.7, f"drag a recovered as {drag_a}")
    _check(abs(drag_b - 0.2) < 0.1, f"drag b recovered as {drag_b}")


def check_perception(figures: Path) -> AngleConvention:
    figures.mkdir(parents=True, exist_ok=True)
    frame = render_oblique(2.0, 1.0, 0.93, True)
    ellipse = fit_wheel_ellipse(frame)
    _check(ellipse is not None, "ellipse fit failed on the synthetic wheel")
    identity = AngleConvention()
    seen = detect(frame, ellipse, identity, min_conf=5.0)
    _check(seen is not None and np.isfinite(seen.theta) and np.isfinite(seen.phi), "probe frame missed the ball or the 0")
    best = None
    for sign in (1.0, -1.0):
        off_theta = _wrap(1.0 - sign * seen.theta)
        off_phi = _wrap(2.0 - sign * seen.phi)
        disagree = abs(_wrap(off_theta - off_phi))
        if best is None or disagree < best[0]:
            best = (disagree, sign, float(off_theta + off_phi) / 2.0 if disagree < 1.0 else off_theta)
    _check(best is not None and best[0] < 0.2, f"ball and rotor angles disagree by {best}")
    convention = AngleConvention(sign=best[1], offset=best[2])
    held = render_oblique(0.4, 2.5, 0.93, True)
    held_ellipse = fit_wheel_ellipse(held)
    found = detect(held, held_ellipse, convention, min_conf=5.0)
    _check(found is not None, "held-out frame was not detected")
    theta_err = abs(_wrap(found.theta - 2.5))
    phi_err = abs(_wrap(found.phi - 0.4))
    print(f"  convention sign={convention.sign} offset={convention.offset:.3f} held errors {theta_err:.3f}, {phi_err:.3f}", flush=True)
    cv2.imwrite(str(figures / "probe_overlay.jpg"), draw_overlay(held, held_ellipse, found))
    _check(theta_err < 0.12 and phi_err < 0.12, f"held-out angle error {theta_err}, {phi_err}")
    return convention


def check_human_sheet() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write_label(
            root / "spin_000.json",
            {
                "spin_id": "spin_000",
                "source_url": "synthetic://sheet-check",
                "video": "memory",
                "fps": 60,
                "t_start": 0.3,
                "t_exit": 3.0,
                "t_rest": 4.0,
                "settled_number": 17,
                "settled_pocket_index": 8,
                "track_kept": True,
            },
        )
        sheet = root / "sheet.csv"
        with sheet.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=["participant_id", "skill", "spin_id", "cutoff", "rank1", "rank2", "rank3"],
            )
            writer.writeheader()
            writer.writerow(
                {
                    "participant_id": "p0",
                    "skill": "amateur",
                    "spin_id": "spin_000",
                    "cutoff": "pre_drop",
                    "rank1": 17,
                    "rank2": 32,
                    "rank3": 0,
                }
            )
        scored = score_sheet(sheet, root)
    _check(scored["amateur/pre_drop"]["mean_points"] == 3.0, "sheet scorer")


def run_checks(figures: Path) -> AngleConvention:
    print("physics checks", flush=True)
    check_physics()
    check_metrics()
    print("drag recovery", flush=True)
    check_drag_recovery()
    print("perception convention", flush=True)
    convention = check_perception(figures)
    check_human_sheet()
    _ = apply_crop(np.zeros((20, 20, 3), dtype=np.uint8), Crop())
    return convention
