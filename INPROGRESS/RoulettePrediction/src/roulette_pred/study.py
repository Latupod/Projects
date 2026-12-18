"""Run the contract: track one session, fit on the early spins, score the later spins."""

from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np
import torch

from roulette_pred.eval.metrics import aggregate, aggregate_sectors, score_distribution, score_sector
from roulette_pred.hybrid.model import HybridNet, hybrid_features
from roulette_pred.learned.model import SequenceNet, featurise
from roulette_pred.learned.train import parameter_count, pick_device, predict_proba, train_classifier
from roulette_pred.perception.track import (
    AngleConvention,
    Crop,
    apply_crop,
    detect,
    diamond_angles,
    draw_overlay,
    fill_short_gaps,
    fit_wheel_ellipse,
    suppress_jumps,
    unwrap_finite,
)
from roulette_pred.physics.fit import fit_drag, fit_exit_scale, fit_kappa, fit_sector_kappa, fit_tilt
from roulette_pred.physics.model import (
    DynamicsConfig,
    distribution_from_series,
    gamma_from_series,
    sector_distribution_from_series,
)
from roulette_pred.pockets import N_POCKETS, top3_numbers, uniform_distribution
from roulette_pred.sectors import (
    N_SECTORS,
    rank_sectors,
    sector_frequency,
    sector_numbers,
    sector_of_index,
    uniform_sector_distribution,
)
from roulette_pred.schema import write_label
from roulette_pred.self_check import run_checks
from roulette_pred.sim.session import FPS, SOURCE_URL, smooth_noise, simulate_spin, shift_to_session, write_video
from roulette_pred.windows import CUTOFFS, cutoff_time, downsample, slice_window

N_SESSION = 40
N_AUGMENTED = 160
SESSION_SEED = 17


def _root() -> Path:
    return Path(__file__).resolve().parents[2]


def _jsonable(value):
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (np.floating, float)):
        if not np.isfinite(value):
            return None
        return float(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    return value


def _series(spin, which: str, stride: int = 1):
    if which == "tracked":
        theta, phi, radius = spin.theta, spin.phi, spin.r
    else:
        theta, phi, radius = spin.theta_true, spin.phi_true, spin.r_true
    packed = (spin.time, theta, phi, radius)
    if stride > 1:
        packed = downsample(*packed, stride)
    return packed


def window_of(spin, cutoff: str, which: str = "tracked", stride: int = 1):
    time, theta, phi, radius = _series(spin, which, stride)
    t_cut = cutoff_time(time, theta, spin.t_start, spin.t_exit, cutoff)
    if t_cut is None or not (spin.t_start < t_cut < spin.t_exit):
        return None
    return slice_window(time, theta, phi, radius, spin.t_start, t_cut)


def _rmse(spin) -> tuple[float, float]:
    mask = (
        (spin.time >= spin.t_start)
        & (spin.time <= spin.t_exit)
        & np.isfinite(spin.theta)
        & np.isfinite(spin.theta_true)
    )
    if int(mask.sum()) < 8:
        return float("nan"), float("nan")
    err_theta = np.angle(np.exp(1j * (spin.theta[mask] - spin.theta_true[mask])))
    err_phi = np.angle(np.exp(1j * (spin.phi[mask] - spin.phi_true[mask])))
    return float(np.sqrt(np.mean(err_theta**2))), float(np.sqrt(np.mean(err_phi**2)))


def _track_video(path: Path, spins: list, convention: AngleConvention, figures: Path) -> np.ndarray:
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise RuntimeError(f"could not read {path}")
    ok, first = capture.read()
    if not ok:
        raise RuntimeError("session video is empty")
    ellipse = fit_wheel_ellipse(first)
    if ellipse is None:
        raise RuntimeError("no wheel ellipse in the session video")
    total = sum(len(spin.time) for spin in spins)
    theta = np.full(total, np.nan)
    phi = np.full(total, np.nan)
    save_at = set()
    for spin in spins[:4]:
        save_at.add(spin.frame0 + int(round((spin.t_start - spin.time[0] + 0.3) * FPS)))
    index = 0
    frame = first
    diamonds = None
    while frame is not None:
        found = detect(frame, ellipse, convention)
        if found is not None:
            theta[index] = found.theta
            phi[index] = found.phi
            if index in save_at:
                cv2.imwrite(str(figures / f"overlay_{index:05d}.jpg"), draw_overlay(frame, ellipse, found))
        if index == 0:
            diamonds = diamond_angles(frame, ellipse, convention)
        index += 1
        ok, frame = capture.read()
        if not ok:
            break
    capture.release()
    if index != total:
        print(f"  video frames {index}, expected {total}", flush=True)
    for spin in spins:
        sl = slice(spin.frame0, spin.frame0 + len(spin.time))
        ball = fill_short_gaps(suppress_jumps(theta[sl]), max_gap=6)
        rotor = fill_short_gaps(suppress_jumps(phi[sl], max_step=0.4), max_gap=6)
        spin.theta = unwrap_finite(ball)
        spin.phi = unwrap_finite(rotor)
        spin.r = np.where(np.isfinite(spin.theta), 0.40, np.nan)
        rim = (spin.time >= spin.t_start) & (spin.time <= spin.t_exit)
        finite = rim & np.isfinite(spin.theta) & np.isfinite(spin.phi)
        jumps = np.diff(spin.theta[rim])
        kept = (
            int(rim.sum()) > 0
            and float(np.mean(finite[rim])) > 0.95
            and (len(jumps) == 0 or float(np.nanmax(np.abs(jumps))) < 0.9)
        )
        spin.track_kept = bool(kept)
    return diamonds if diamonds is not None else np.linspace(0.0, 2.0 * np.pi, 8, endpoint=False)


def _score_rows(predict, spins, cutoff: str, which: str = "tracked", stride: int = 1):
    rows = []
    elapsed = []
    for spin in spins:
        window = window_of(spin, cutoff, which, stride)
        if window is None:
            continue
        started = time.perf_counter()
        probs = predict(window)
        elapsed.append(time.perf_counter() - started)
        rows.append(score_distribution(probs, spin.settled_pocket_index))
    latency = float(1000.0 * np.mean(elapsed)) if elapsed else float("nan")
    return aggregate(rows, latency, np.random.default_rng(0))


def _constant_rows(probs: np.ndarray, spins):
    rows = [score_distribution(probs, spin.settled_pocket_index) for spin in spins]
    return aggregate(rows, 0.0, np.random.default_rng(0))


def _score_sector_rows(predict, spins, cutoff: str, which: str = "tracked", stride: int = 1):
    rows = []
    elapsed = []
    for spin in spins:
        window = window_of(spin, cutoff, which, stride)
        if window is None:
            continue
        started = time.perf_counter()
        probs = predict(window)
        elapsed.append(time.perf_counter() - started)
        rows.append(score_sector(probs, spin.settled_pocket_index))
    latency = float(1000.0 * np.mean(elapsed)) if elapsed else float("nan")
    return aggregate_sectors(rows, latency, np.random.default_rng(0))


def _constant_sector_rows(probs: np.ndarray, spins):
    rows = [score_sector(probs, spin.settled_pocket_index) for spin in spins]
    return aggregate_sectors(rows, 0.0, np.random.default_rng(0))


def _frequency(spins) -> np.ndarray:
    counts = np.zeros(N_POCKETS, dtype=float)
    for spin in spins:
        counts[spin.settled_pocket_index] += 1.0
    return (counts + 1.0) / (counts.sum() + N_POCKETS)


def _gammas(spins, cutoff: str, cfg: DynamicsConfig) -> list[float | None]:
    found = []
    for spin in spins:
        window = window_of(spin, cutoff)
        if window is None:
            found.append(None)
            continue
        gamma, _state, _cov = gamma_from_series(window[0], window[1], window[2], cfg)
        found.append(gamma)
    return found


def _fit_cov_scale(spins, cfg: DynamicsConfig, rng: np.random.Generator) -> float:
    best_scale, best_ll = 1.0, -np.inf
    for scale in (0.25, 1.0, 4.0, 16.0):
        trial = cfg.copy()
        trial.n_uncertainty = 16
        trial.cov_scale = scale
        total = 0.0
        n = 0
        for spin in spins:
            window = window_of(spin, "pre_drop")
            if window is None:
                continue
            probs = distribution_from_series(window[0], window[1], window[2], trial, rng)
            total += float(np.log(max(probs[spin.settled_pocket_index], 1e-12)))
            n += 1
        mean_ll = total / n if n else -np.inf
        if mean_ll > best_ll:
            best_ll = mean_ll
            best_scale = scale
    return best_scale


def _collect_sequence(spins, cutoffs=CUTOFFS, sectors: bool = False):
    features = []
    labels = []
    for spin in spins:
        for cutoff in cutoffs:
            window = window_of(spin, cutoff)
            if window is None:
                continue
            features.append(featurise(*window))
            labels.append(sector_of_label(spin) if sectors else spin.settled_pocket_index)
    if not features:
        raise RuntimeError("no training windows")
    return np.stack(features), np.asarray(labels, dtype=np.int64)


def sector_of_label(spin) -> int:
    return sector_of_index(spin.settled_pocket_index)


def _collect_hybrid(spins, cfg: DynamicsConfig, rng: np.random.Generator, cutoffs=CUTOFFS, sectors: bool = False):
    features = []
    labels = []
    for spin in spins:
        for cutoff in cutoffs:
            window = window_of(spin, cutoff)
            if window is None:
                continue
            features.append(hybrid_features(window[0], window[1], window[2], cfg, rng))
            labels.append(sector_of_label(spin) if sectors else spin.settled_pocket_index)
    return np.stack(features), np.asarray(labels, dtype=np.int64)


def _append_notebook(path: Path, body: str) -> None:
    start, end = "<!-- results:start -->", "<!-- results:end -->"
    block = f"{start}\n{body.rstrip()}\n{end}\n"
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if start in existing and end in existing:
        head, rest = existing.split(start, 1)
        _, tail = rest.split(end, 1)
        path.write_text(head + block + tail.lstrip("\n"), encoding="utf-8")
    else:
        path.write_text(existing.rstrip() + "\n\n" + block, encoding="utf-8")


def _markdown_table(results: dict) -> str:
    lines = [
        "## Results recorded by the study command",
        "",
        "Numbers below are from the synthetic one-wheel session, not from a public roulette video.",
        "Test spins are the later half of the tracked spins. Calibration is the earlier half.",
        "Headline return is profit per unit staked. Chance is -1/37 ≈ -0.027.",
        "",
    ]
    for cutoff, table in results["cutoffs"].items():
        lines.append(f"### {cutoff}")
        lines.append("")
        lines.append("| method | n | top-1 | top-3 | points | straight / unit | top-3 / unit | log loss | ms |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for name, row in table.items():
            if row["n"] == 0:
                continue
            lines.append(
                "| {name} | {n} | {top1:.3f} | {top3:.3f} | {points:.3f} | {straight:.3f} | {top3u:.3f} | {loss:.3f} | {ms:.2f} |".format(
                    name=name,
                    n=row["n"],
                    top1=row["top1_hit_rate"],
                    top3=row["top3_hit_rate"],
                    points=row["mean_points"],
                    straight=row["profit_per_unit_straight"],
                    top3u=row["profit_per_unit_top3"],
                    loss=row["log_loss"],
                    ms=row["latency_ms"],
                )
            )
        lines.append("")
        sector_table = results.get("sector_cutoffs", {}).get(cutoff, {})
        if sector_table:
            lines.append(f"### {cutoff}, quadrants")
            lines.append("")
            lines.append("Separate 4-way models. Hit rate, profit per unit staked on every pocket in the predicted quadrant, and sector log loss.")
            lines.append("")
            lines.append("| method | n | hit | profit / unit | log loss | ms |")
            lines.append("| --- | --- | --- | --- | --- | --- |")
            for name, row in sector_table.items():
                if row["n"] == 0:
                    continue
                lines.append(
                    "| {name} | {n} | {hit:.3f} | {unit:.3f} | {loss:.3f} | {ms:.2f} |".format(
                        name=name,
                        n=row["n"],
                        hit=row["hit_rate"],
                        unit=row["profit_per_unit"],
                        loss=row["log_loss"],
                        ms=row["latency_ms"],
                    )
                )
            lines.append("")
    lines.append("### Frame rate, pre-drop")
    lines.append("")
    lines.append("Straight profit per unit, then top-3 rate, mean pocket distance, and log loss.")
    lines.append("")
    for name, by_fps in results["frame_rate"].items():
        bits = ", ".join(
            f"{fps} fps {row['profit_per_unit_straight']:.3f}"
            f" (top3 {row['top3_hit_rate']:.2f}, distance {row['mean_circular_distance']:.2f},"
            f" log loss {row['log_loss']:.3f})"
            for fps, row in by_fps.items()
        )
        lines.append(f"- {name}: {bits}")
    lines.append("")
    lines.append("### Learned model, training-set size, pre-drop")
    lines.append("")
    for row in results["learning_curve"]:
        lines.append(
            f"- {row['n_train_spins']} spins: straight/unit {row['profit_per_unit_straight']:.3f},"
            f" top3 {row['top3_hit_rate']:.2f}, log loss {row['log_loss']:.3f}"
        )
    lines.append("")
    return "\n".join(lines)


def _inspect_still(figures: Path) -> str:
    candidates = [
        Path(r"C:\Users\nggro\.grok\agent-host-daemon\projects\C-LocalWork-PersonalProjectsGIT-Projects\assets\image-dda6bf2f-951b-4bde-b377-acd09a304aa4.jpg"),
    ]
    source = next((path for path in candidates if path.exists()), None)
    if source is None:
        return "The example still was not on disk, so it was not inspected."
    frame = cv2.imread(str(source))
    if frame is None:
        return "The example still could not be read."
    cropped = apply_crop(frame, Crop(top=0.05, bottom=0.18))
    ellipse = fit_wheel_ellipse(cropped)
    if ellipse is None:
        cv2.imwrite(str(figures / "sample_still_crop.jpg"), cropped)
        return "The example still was cropped, and no ellipse was accepted. The crop is in notebook/figures."
    found = detect(cropped, ellipse, AngleConvention(), min_conf=8.0)
    cv2.imwrite(str(figures / "sample_still_overlay.jpg"), draw_overlay(cropped, ellipse, found))
    return (
        "Example still: an ellipse and two peaks were drawn. Visual check shows the ellipse "
        "shifted off this wheel and the ball mark off the ball. The still is not scored. "
        "Overlay: notebook/figures/sample_still_overlay.jpg."
    )


def main() -> None:
    root = _root()
    figures = root / "notebook" / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    convention = run_checks(figures)

    print("simulating session", flush=True)
    rng = np.random.default_rng(SESSION_SEED)
    video_rel = "data/videos/session.mp4"
    spins = [simulate_spin(rng, f"spin_{index:03d}", video_rel) for index in range(N_SESSION)]
    shift_to_session(spins)
    video_path = write_video(root / video_rel, spins)
    for spin in spins:
        spin.video = str(video_path.relative_to(root)).replace("\\", "/")
    print(f"tracking {video_path.name}", flush=True)
    diamonds = _track_video(video_path, spins, convention, figures)
    kept = [spin for spin in spins if spin.track_kept]
    dropped = len(spins) - len(kept)
    rmses = [_rmse(spin) for spin in kept]
    rmse_theta = float(np.nanmean([item[0] for item in rmses])) if rmses else float("nan")
    rmse_phi = float(np.nanmean([item[1] for item in rmses])) if rmses else float("nan")
    print(f"  kept {len(kept)} dropped {dropped} rmse theta {rmse_theta:.4f} phi {rmse_phi:.4f}", flush=True)
    label_dir = root / "data" / "labels"
    for spin in spins:
        write_label(label_dir / f"{spin.spin_id}.json", spin.label_dict())
    if len(kept) < 16 or not np.isfinite(rmse_theta) or rmse_theta > 0.20 or rmse_phi > 0.20:
        raise SystemExit(
            f"tracker is not good enough to score (kept={len(kept)}, rmse theta={rmse_theta}, phi={rmse_phi}). "
            "Overlays are in notebook/figures."
        )

    kept.sort(key=lambda spin: spin.t_start)
    n_cal = len(kept) // 2
    cal, test = kept[:n_cal], kept[n_cal:]
    print(f"fit on {len(cal)} calibration spins, score {len(test)} test spins", flush=True)

    cfg = DynamicsConfig()
    cfg.omega_crit_scale = fit_exit_scale(cal, cfg)
    cfg.drag_a, cfg.drag_b = fit_drag(cal)
    tilt, tilt_phase = fit_tilt(cal, cfg)
    cfg.tilt = tilt
    cfg.tilt_phase = tilt_phase
    if len(diamonds) == 8:
        cfg.deflector_angles = np.asarray(diamonds, dtype=float)
    truth_angles = np.linspace(0.0, 2.0 * np.pi, 8, endpoint=False)
    deflector_err = []
    for angle in cfg.deflector_angles:
        gaps = np.minimum(
            np.mod(angle - truth_angles, 2.0 * np.pi),
            np.mod(truth_angles - angle, 2.0 * np.pi),
        )
        deflector_err.append(float(gaps.min()))
    print(
        f"  scale {cfg.omega_crit_scale:.3f} drag a {cfg.drag_a:.3f} b {cfg.drag_b:.3f} "
        f"tilt {cfg.tilt:.5f} deflector err {np.mean(deflector_err):.3f} rad",
        flush=True,
    )

    level = cfg.copy()
    level.use_drag = False
    drag = cfg.copy()
    drag.use_drag = True
    discrete = drag.copy()
    discrete.use_deflectors = True
    tilted = discrete.copy()
    tilted.use_tilt = True

    kappas: dict[str, dict[str, float]] = {}
    sector_kappas: dict[str, dict[str, float]] = {}
    cal_pockets = [spin.settled_pocket_index for spin in cal]
    for name, model_cfg in (("level", level), ("drag", drag), ("deflectors", discrete), ("tilt", tilted)):
        kappas[name] = {}
        sector_kappas[name] = {}
        for cutoff in CUTOFFS:
            gammas = _gammas(cal, cutoff, model_cfg)
            kappas[name][cutoff] = fit_kappa(gammas, cal_pockets)
            sector_kappas[name][cutoff] = fit_sector_kappa(gammas, cal_pockets)
    rng_fit = np.random.default_rng(19)
    cov_scale = _fit_cov_scale(cal, level, rng_fit)
    print(f"  uncertainty covariance scale {cov_scale}", flush=True)

    def physics_predict(model_cfg: DynamicsConfig, kappa: float, uncertainty: bool):
        ready = model_cfg.copy()
        ready.kappa = kappa
        ready.n_uncertainty = 16 if uncertainty else 0
        ready.cov_scale = cov_scale
        sampler = np.random.default_rng(23)

        def predict(window):
            return distribution_from_series(window[0], window[1], window[2], ready, sampler)

        return predict

    def physics_sector_predict(model_cfg: DynamicsConfig, sector_kappa: float, uncertainty: bool):
        ready = model_cfg.copy()
        ready.sector_kappa = sector_kappa
        ready.n_uncertainty = 16 if uncertainty else 0
        ready.cov_scale = cov_scale
        sampler = np.random.default_rng(23)

        def predict(window):
            return sector_distribution_from_series(window[0], window[1], window[2], ready, sampler)

        return predict

    print("scoring physics", flush=True)
    freq = _frequency(cal)
    sector_freq = sector_frequency(cal_pockets)
    results_cutoffs: dict[str, dict] = {}
    sector_cutoffs: dict[str, dict] = {}
    example = None
    for cutoff in CUTOFFS:
        table = {
            "uniform": _constant_rows(uniform_distribution(), test).as_dict(),
            "frequency": _constant_rows(freq, test).as_dict(),
        }
        specs = {
            "level": (level, False),
            "level_uncertainty": (level, True),
            "drag": (drag, False),
            "drag_uncertainty": (drag, True),
            "deflectors": (discrete, False),
            "tilt": (tilted, False),
        }
        for name, (model_cfg, uncertainty) in specs.items():
            family = "level" if name.startswith("level") else name.split("_")[0]
            if name.startswith("drag"):
                family = "drag"
            kappa = kappas[family][cutoff]
            summary = _score_rows(physics_predict(model_cfg, kappa, uncertainty), test, cutoff)
            table[name] = summary.as_dict()
        clean = level.copy()
        clean.kappa = kappas["level"][cutoff]
        table["level_on_clean_angles"] = _score_rows(
            physics_predict(clean, clean.kappa, False),
            test,
            cutoff,
            which="clean",
        ).as_dict()
        results_cutoffs[cutoff] = table
        sector_table = {
            "uniform": _constant_sector_rows(uniform_sector_distribution(), test).as_dict(),
            "frequency": _constant_sector_rows(sector_freq, test).as_dict(),
        }
        for name, (model_cfg, uncertainty) in specs.items():
            family = "level" if name.startswith("level") else name.split("_")[0]
            if name.startswith("drag"):
                family = "drag"
            sector_table[name] = _score_sector_rows(
                physics_sector_predict(model_cfg, sector_kappas[family][cutoff], uncertainty),
                test,
                cutoff,
            ).as_dict()
        sector_table["level_on_clean_angles"] = _score_sector_rows(
            physics_sector_predict(level, sector_kappas["level"][cutoff], False),
            test,
            cutoff,
            which="clean",
        ).as_dict()
        sector_cutoffs[cutoff] = sector_table
        if example is None:
            window = window_of(test[0], cutoff)
            if window is not None:
                probs = physics_predict(drag, kappas["drag"][cutoff], False)(window)
                sector_probs = physics_sector_predict(drag, sector_kappas["drag"][cutoff], False)(window)
                top_sector = int(rank_sectors(sector_probs)[0])
                example = {
                    "spin_id": test[0].spin_id,
                    "cutoff": cutoff,
                    "settled_number": test[0].settled_number,
                    "top3": top3_numbers(probs),
                    "sector": top_sector,
                    "sector_probability": float(sector_probs[top_sector]),
                    "sector_numbers": sector_numbers(top_sector),
                }

    print("frame-rate sweep", flush=True)
    frame_rate = {}
    for name, model_cfg, family in (
        ("level", level, "level"),
        ("drag", drag, "drag"),
        ("deflectors", discrete, "deflectors"),
    ):
        frame_rate[name] = {}
        for fps, stride in (("60", 1), ("30", 2), ("15", 4)):
            summary = _score_rows(
                physics_predict(model_cfg, kappas[family]["pre_drop"], False),
                test,
                "pre_drop",
                stride=stride,
            )
            frame_rate[name][fps] = summary.as_dict()

    print("augmented spins for the learned model", flush=True)
    aug_rng = np.random.default_rng(29)
    augmented = []
    for index in range(N_AUGMENTED):
        spin = simulate_spin(aug_rng, f"aug_{index:03d}", "memory")
        spin.theta = spin.theta_true.copy()
        spin.phi = spin.phi_true.copy()
        spin.r = spin.r_true.copy()
        finite_theta = np.isfinite(spin.theta)
        spin.theta[finite_theta] += smooth_noise(aug_rng, int(finite_theta.sum()), rmse_theta)
        spin.phi += smooth_noise(aug_rng, len(spin.phi), rmse_phi)
        spin.track_kept = True
        spin.notes = "Simulated companion spin with tracker-level noise. Not a labelled public video."
        augmented.append(spin)
    train_spins = list(cal) + augmented

    device = pick_device()
    print(f"training sequence model on {device}", flush=True)
    features, labels = _collect_sequence(train_spins)
    sequence = SequenceNet()
    sequence_norm = train_classifier(sequence, features, labels, epochs=30, device=device)
    model_dir = root / "notebook" / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    torch.save(sequence.state_dict(), model_dir / "sequence.pt")

    def sequence_predict(window, net=sequence, norm=sequence_norm):
        feat = featurise(*window)[None, ...]
        return predict_proba(net, norm, feat, device)[0]

    print("training hybrid head", flush=True)
    hybrid_cfg = drag.copy()
    hybrid_cfg.cov_scale = cov_scale
    hybrid_rng = np.random.default_rng(31)
    h_features, h_labels = _collect_hybrid(train_spins, hybrid_cfg, hybrid_rng)
    hybrid = HybridNet()
    hybrid_norm = train_classifier(hybrid, h_features, h_labels, epochs=30, device=device, seed=31)
    torch.save(hybrid.state_dict(), model_dir / "hybrid.pt")

    def hybrid_predict(window, net=hybrid, norm=hybrid_norm):
        feat = hybrid_features(window[0], window[1], window[2], hybrid_cfg, hybrid_rng)[None, ...]
        return predict_proba(net, norm, feat, device)[0]

    print("training sector sequence model", flush=True)
    sector_features, sector_labels = _collect_sequence(train_spins, sectors=True)
    sequence_sector = SequenceNet(n_classes=N_SECTORS)
    sequence_sector_norm = train_classifier(
        sequence_sector, sector_features, sector_labels, epochs=30, device=device, seed=41
    )
    torch.save(sequence_sector.state_dict(), model_dir / "sequence_sector.pt")

    def sequence_sector_predict(window, net=sequence_sector, norm=sequence_sector_norm):
        feat = featurise(*window)[None, ...]
        return predict_proba(net, norm, feat, device)[0]

    print("training sector hybrid head", flush=True)
    sector_hybrid_rng = np.random.default_rng(43)
    sh_features, sh_labels = _collect_hybrid(train_spins, hybrid_cfg, sector_hybrid_rng, sectors=True)
    hybrid_sector = HybridNet(n_classes=N_SECTORS)
    hybrid_sector_norm = train_classifier(
        hybrid_sector, sh_features, sh_labels, epochs=30, device=device, seed=43
    )
    torch.save(hybrid_sector.state_dict(), model_dir / "hybrid_sector.pt")

    def hybrid_sector_predict(window, net=hybrid_sector, norm=hybrid_sector_norm):
        feat = hybrid_features(window[0], window[1], window[2], hybrid_cfg, sector_hybrid_rng)[None, ...]
        return predict_proba(net, norm, feat, device)[0]

    for cutoff in CUTOFFS:
        results_cutoffs[cutoff]["learned"] = _score_rows(sequence_predict, test, cutoff).as_dict()
        results_cutoffs[cutoff]["hybrid"] = _score_rows(hybrid_predict, test, cutoff).as_dict()
        sector_cutoffs[cutoff]["learned"] = _score_sector_rows(sequence_sector_predict, test, cutoff).as_dict()
        sector_cutoffs[cutoff]["hybrid"] = _score_sector_rows(hybrid_sector_predict, test, cutoff).as_dict()

    print("learning curve", flush=True)
    curve = []
    for size in (20, 40, 80, 160):
        if size > len(train_spins):
            continue
        part_x, part_y = _collect_sequence(train_spins[:size])
        net = SequenceNet()
        norm = train_classifier(net, part_x, part_y, epochs=20, device=device, seed=size)
        summary = _score_rows(
            lambda window, net=net, norm=norm: predict_proba(net, norm, featurise(*window)[None, ...], device)[0],
            test,
            "pre_drop",
        )
        curve.append(
            {
                "n_train_spins": size,
                "profit_per_unit_straight": summary.profit_per_unit_straight,
                "log_loss": summary.log_loss,
                "top3_hit_rate": summary.top3_hit_rate,
            }
        )

    results = {
        "source_url": SOURCE_URL,
        "n_spins": len(spins),
        "n_kept": len(kept),
        "n_dropped": dropped,
        "n_calibration": len(cal),
        "n_test": len(test),
        "track_rmse_rad": {"theta": rmse_theta, "phi": rmse_phi},
        "fitted": {
            "omega_crit_scale": cfg.omega_crit_scale,
            "drag_a": cfg.drag_a,
            "drag_b": cfg.drag_b,
            "tilt": cfg.tilt,
            "tilt_phase": cfg.tilt_phase,
            "cov_scale": cov_scale,
            "kappa": kappas,
            "sector_kappa": sector_kappas,
            "deflector_mean_abs_error_rad": float(np.mean(deflector_err)),
        },
        "cutoffs": results_cutoffs,
        "sector_cutoffs": sector_cutoffs,
        "frame_rate": frame_rate,
        "learning_curve": curve,
        "parameter_counts": {
            "learned": parameter_count(sequence),
            "hybrid": parameter_count(hybrid),
            "learned_sector": parameter_count(sequence_sector),
            "hybrid_sector": parameter_count(hybrid_sector),
            "physics_scalars": 6 + len(cfg.deflector_angles),
        },
        "device": str(device),
        "example_top3": example,
        "still": _inspect_still(figures),
    }
    payload = _jsonable(results)
    (root / "notebook" / "results.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    _append_notebook(root / "notebook" / "2026-12-18.md", _markdown_table(payload))
    print("wrote notebook/results.json", flush=True)
    print(results["still"], flush=True)


if __name__ == "__main__":
    main()
