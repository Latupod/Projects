"""Track the ball and the green 0 on one fixed, possibly oblique, camera."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class Crop:
    top: float = 0.0
    bottom: float = 0.0
    left: float = 0.0
    right: float = 0.0


@dataclass
class AngleConvention:
    """Maps an ellipse parameter to the lab angle used by the renderer and the physics."""

    sign: float = 1.0
    offset: float = 0.0

    def apply(self, raw: float) -> float:
        return float(np.mod(self.sign * float(raw) + self.offset, 2.0 * np.pi))


@dataclass
class Detection:
    theta: float
    phi: float
    ball_conf: float
    zero_conf: float
    ball_xy: tuple[float, float] | None
    zero_xy: tuple[float, float] | None


def apply_crop(frame: np.ndarray, crop: Crop) -> np.ndarray:
    height, width = frame.shape[:2]
    y0 = int(round(height * crop.top))
    y1 = int(round(height * (1.0 - crop.bottom)))
    x0 = int(round(width * crop.left))
    x1 = int(round(width * (1.0 - crop.right)))
    y1 = max(y1, y0 + 2)
    x1 = max(x1, x0 + 2)
    return frame[y0:y1, x0:x1]


def fit_wheel_ellipse(frame: np.ndarray):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blur, 50, 150)
    bright = cv2.threshold(blur, 180, 255, cv2.THRESH_BINARY)[1]
    ellipse = _best_ellipse(edges, frame.shape) or _best_ellipse(bright, frame.shape)
    return ellipse


def _best_ellipse(mask: np.ndarray, shape: tuple[int, ...]):
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    height, width = shape[:2]
    best = None
    best_score = -1e18
    for contour in contours:
        if len(contour) < 50:
            continue
        ellipse = cv2.fitEllipse(contour)
        (cx, cy), (axis_a, axis_b), _ang = ellipse
        major = max(axis_a, axis_b)
        minor = min(axis_a, axis_b)
        if major < 0.35 * width or major > 0.98 * max(width, height):
            continue
        if minor <= 1 or minor / major < 0.45:
            continue
        if not (0 < cx < width and 0 < cy < height):
            continue
        penalty = abs(cx - width / 2) + abs(cy - height / 2)
        score = major - 0.35 * penalty
        if score > best_score:
            best_score = score
            best = ellipse
    return best


def ellipse_xy(ellipse, angles: np.ndarray, radius_frac: float) -> tuple[np.ndarray, np.ndarray]:
    """Pixel coordinates of ellipse-parameter `angles` at a fraction of the fitted axes."""
    (cx, cy), (axis_a, axis_b), ang = ellipse
    a = axis_a / 2.0 * radius_frac
    b = axis_b / 2.0 * radius_frac
    rot = np.deg2rad(ang)
    cos_t = np.cos(angles)
    sin_t = np.sin(angles)
    cos_r = np.cos(rot)
    sin_r = np.sin(rot)
    x = cx + a * cos_t * cos_r - b * sin_t * sin_r
    y = cy + a * cos_t * sin_r + b * sin_t * cos_r
    return x, y


def _sample_band(frame: np.ndarray, ellipse, r0: float, r1: float, n_ang: int = 720, n_rad: int = 6) -> np.ndarray:
    angles = np.linspace(0.0, 2.0 * np.pi, n_ang, endpoint=False)
    radii = np.linspace(r0, r1, n_rad)
    map_x = np.zeros((n_rad, n_ang), dtype=np.float32)
    map_y = np.zeros((n_rad, n_ang), dtype=np.float32)
    for row, radius in enumerate(radii):
        xs, ys = ellipse_xy(ellipse, angles, float(radius))
        map_x[row] = xs
        map_y[row] = ys
    return cv2.remap(frame, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)


def _parabolic_peak(score: np.ndarray) -> tuple[float | None, float]:
    if score.size == 0 or not np.isfinite(score).any():
        return None, 0.0
    index = int(np.nanargmax(score))
    peak = float(score[index])
    confidence = peak - float(np.nanmedian(score))
    prev_i = (index - 1) % len(score)
    next_i = (index + 1) % len(score)
    prev_v = float(score[prev_i])
    next_v = float(score[next_i])
    denom = prev_v - 2.0 * peak + next_v
    delta = 0.0 if abs(denom) < 1e-6 else 0.5 * (prev_v - next_v) / denom
    delta = float(np.clip(delta, -1.0, 1.0))
    angle = (index + delta) / len(score) * 2.0 * np.pi
    return float(np.mod(angle, 2.0 * np.pi)), confidence


def _peak_and_radius(band: np.ndarray, r0: float, r1: float) -> tuple[float | None, float, float]:
    """Return raw angle, confidence, and the radius fraction of the brightest sample."""
    score = band.max(axis=0).astype(float)
    angle, confidence = _parabolic_peak(score)
    if angle is None:
        return None, 0.0, 0.5 * (r0 + r1)
    column = int(np.nanargmax(score))
    row = int(np.nanargmax(band[:, column]))
    radius = float(np.linspace(r0, r1, band.shape[0])[row])
    return angle, confidence, radius


def detect(frame: np.ndarray, ellipse, convention: AngleConvention, min_conf: float = 30.0) -> Detection | None:
    # The fitted ellipse is the outer bowl. The ball sits near 0.86 of that radius,
    # inside the white rim, so the search stays off the rim and off the diamonds.
    ball_r0, ball_r1 = 0.82, 0.90
    ball_band = _sample_band(frame, ellipse, ball_r0, ball_r1)
    zero_band = _sample_band(frame, ellipse, 0.55, 0.76)
    ball_strength = ball_band.min(axis=2)
    raw_theta, ball_conf, ball_radius = _peak_and_radius(ball_strength, ball_r0, ball_r1)
    green = zero_band[:, :, 1].astype(float) - zero_band[:, :, [0, 2]].max(axis=2).astype(float)
    raw_phi, zero_conf, zero_radius = _peak_and_radius(green, 0.55, 0.76)
    if raw_theta is None or raw_phi is None:
        return None
    ball_xy = None
    zero_xy = None
    if ball_conf < min_conf:
        raw_theta = None
    else:
        xs, ys = ellipse_xy(ellipse, np.array([raw_theta]), ball_radius)
        ball_xy = (float(xs[0]), float(ys[0]))
    if zero_conf < min_conf:
        raw_phi = None
    else:
        xs, ys = ellipse_xy(ellipse, np.array([raw_phi]), zero_radius)
        zero_xy = (float(xs[0]), float(ys[0]))
    theta = convention.apply(raw_theta) if raw_theta is not None else float("nan")
    phi = convention.apply(raw_phi) if raw_phi is not None else float("nan")
    return Detection(theta, phi, ball_conf, zero_conf, ball_xy, zero_xy)


def diamond_angles(frame: np.ndarray, ellipse, convention: AngleConvention, n: int = 8) -> np.ndarray:
    band = _sample_band(frame, ellipse, 0.78, 0.90)
    score = band.mean(axis=2).max(axis=0).astype(float)
    smooth = np.convolve(np.r_[score[-2:], score, score[:2]], np.ones(5) / 5.0, mode="valid")
    chosen: list[int] = []
    separation = len(smooth) // (n * 2)
    for index in np.argsort(smooth)[::-1]:
        if all(min((int(index) - other) % len(smooth), (other - int(index)) % len(smooth)) >= separation for other in chosen):
            chosen.append(int(index))
        if len(chosen) == n:
            break
    raw = np.array(chosen, dtype=float) / len(smooth) * 2.0 * np.pi
    return np.sort(np.mod(convention.sign * raw + convention.offset, 2.0 * np.pi))


def suppress_jumps(values: np.ndarray, max_step: float = 0.55) -> np.ndarray:
    """Drop detections that move faster than the ball or the rotor can move.

    max_step is the limit for one frame. A short gap is allowed a proportional step
    so one bad frame does not make the next good frame look impossible.
    """
    out = np.array(values, dtype=float, copy=True)
    last = None
    last_index = None
    for index, value in enumerate(out):
        if not np.isfinite(value):
            continue
        if last is None:
            last = float(value)
            last_index = index
            continue
        frames = max(index - last_index, 1)
        delta = float(np.angle(np.exp(1j * (value - last))))
        if abs(delta) > max_step * frames:
            out[index] = np.nan
        else:
            last = float(value)
            last_index = index
    return out


def fill_short_gaps(values: np.ndarray, max_gap: int = 4) -> np.ndarray:
    out = np.array(values, dtype=float, copy=True)
    index = 0
    while index < len(out):
        if np.isfinite(out[index]):
            index += 1
            continue
        end = index
        while end < len(out) and not np.isfinite(out[end]):
            end += 1
        left = index - 1
        right = end
        if (
            end - index <= max_gap
            and left >= 0
            and right < len(out)
            and np.isfinite(out[left])
            and np.isfinite(out[right])
        ):
            out[index:end] = np.linspace(out[left], out[right], end - index + 2)[1:-1]
        index = end
    return out


def unwrap_finite(values: np.ndarray) -> np.ndarray:
    out = np.array(values, dtype=float, copy=True)
    finite = np.isfinite(out)
    if int(finite.sum()) == 0:
        return out
    out[finite] = np.unwrap(out[finite])
    return out


def draw_overlay(frame: np.ndarray, ellipse, detection: Detection | None) -> np.ndarray:
    vis = frame.copy()
    if ellipse is not None:
        cv2.ellipse(vis, ellipse, (255, 120, 0), 2)
    if detection is None:
        return vis
    if detection.ball_xy is not None:
        center = (int(round(detection.ball_xy[0])), int(round(detection.ball_xy[1])))
        cv2.circle(vis, center, 10, (0, 255, 255), 2)
    if detection.zero_xy is not None:
        center = (int(round(detection.zero_xy[0])), int(round(detection.zero_xy[1])))
        cv2.circle(vis, center, 8, (0, 255, 0), 2)
    return vis
