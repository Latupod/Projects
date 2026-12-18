"""Draw one oblique European wheel. The stator does not rotate; the rotor does."""

from __future__ import annotations

import cv2
import numpy as np

from roulette_pred.pockets import N_POCKETS, POCKET_WIDTH, pocket_color_bgr

CANON = 400
CX = CANON // 2
RIM_R = 176
# OpenCV's positive angle is counter-clockwise. Our angle grows toward +y (down),
# which is clockwise on the image, so the sprite rotation is negated.
ROTATION_SIGN = -1.0
SX = 1.0
SY = 0.78

_STATOR: np.ndarray | None = None
_ROTOR: np.ndarray | None = None
_MAP_X: np.ndarray | None = None
_MAP_Y: np.ndarray | None = None


def _stator() -> np.ndarray:
    global _STATOR
    if _STATOR is not None:
        return _STATOR
    img = np.zeros((CANON, CANON, 3), dtype=np.uint8)
    cv2.circle(img, (CX, CX), RIM_R + 14, (42, 58, 92), -1)
    cv2.circle(img, (CX, CX), int(RIM_R * 0.97), (18, 22, 30), 14)
    cv2.circle(img, (CX, CX), int(RIM_R * 0.30), (200, 205, 214), -1)
    for index in range(8):
        ang = index * np.pi / 4.0
        x = int(round(CX + RIM_R * 0.84 * np.cos(ang)))
        y = int(round(CX + RIM_R * 0.84 * np.sin(ang)))
        cv2.circle(img, (x, y), 5, (235, 235, 235), -1)
    cv2.circle(img, (CX, CX), RIM_R, (240, 240, 240), 4)
    _STATOR = img
    return img


def _rotor() -> np.ndarray:
    global _ROTOR
    if _ROTOR is not None:
        return _ROTOR
    img = np.zeros((CANON, CANON, 4), dtype=np.uint8)
    inner = RIM_R * 0.56
    outer = RIM_R * 0.78
    for pocket in range(N_POCKETS):
        a0 = (pocket - 0.5) * POCKET_WIDTH
        a1 = (pocket + 0.5) * POCKET_WIDTH
        angs = np.linspace(a0, a1, 6)
        outer_pts = np.stack([CX + outer * np.cos(angs), CX + outer * np.sin(angs)], axis=1)
        inner_pts = np.stack(
            [CX + inner * np.cos(angs[::-1]), CX + inner * np.sin(angs[::-1])],
            axis=1,
        )
        poly = np.vstack([outer_pts, inner_pts]).astype(np.int32)
        color = pocket_color_bgr(pocket) + (255,)
        cv2.fillPoly(img, [poly], color)
    x = int(round(CX + RIM_R * 0.67))
    y = int(round(CX))
    cv2.circle(img, (x, y), 8, (0, 255, 0, 255), -1)
    _ROTOR = img
    return img


def _maps() -> tuple[np.ndarray, np.ndarray]:
    global _MAP_X, _MAP_Y
    if _MAP_X is not None and _MAP_Y is not None:
        return _MAP_X, _MAP_Y
    ys, xs = np.indices((CANON, CANON))
    _MAP_X = (CX + (xs - CX) / SX).astype(np.float32)
    _MAP_Y = (CX + (ys - CX) / SY).astype(np.float32)
    return _MAP_X, _MAP_Y


def render_oblique(phi: float, theta: float, radius_frac: float, ball_on: bool) -> np.ndarray:
    rotor = _rotor()
    degrees = ROTATION_SIGN * float(np.degrees(phi))
    matrix = cv2.getRotationMatrix2D((CX, CX), degrees, 1.0)
    rotated = cv2.warpAffine(rotor, matrix, (CANON, CANON), flags=cv2.INTER_LINEAR)
    alpha = rotated[:, :, 3:4].astype(np.float32) / 255.0
    mixed = rotated[:, :, :3].astype(np.float32) * alpha + _stator().astype(np.float32) * (1.0 - alpha)
    frame = mixed.astype(np.uint8)
    # Keep the rim, diamonds, and turret fixed and sharp after the rotor composite.
    cv2.circle(frame, (CX, CX), int(RIM_R * 0.30), (200, 205, 214), -1)
    for index in range(8):
        ang = index * np.pi / 4.0
        x = int(round(CX + RIM_R * 0.84 * np.cos(ang)))
        y = int(round(CX + RIM_R * 0.84 * np.sin(ang)))
        cv2.circle(frame, (x, y), 5, (235, 235, 235), -1)
    cv2.circle(frame, (CX, CX), RIM_R, (240, 240, 240), 4)
    if ball_on and np.isfinite(theta):
        x = int(round(CX + RIM_R * radius_frac * np.cos(theta)))
        y = int(round(CX + RIM_R * radius_frac * np.sin(theta)))
        cv2.circle(frame, (x, y), 7, (245, 245, 250), -1)
    map_x, map_y = _maps()
    return cv2.remap(frame, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
