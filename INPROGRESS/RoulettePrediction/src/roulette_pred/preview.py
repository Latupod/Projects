"""Draw the tracker on a real video so the marks can be checked by eye.

The orange ellipse is the fitted wheel. A yellow ring is the ball. A green
ring is the green 0. A missing ring means that detection was below the
confidence cutoff. The scoreboard is not part of the wheel, so the default
crop drops the left panel of this session.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np

from roulette_pred.perception.track import AngleConvention, detect, draw_overlay, fit_wheel_ellipse

DEFAULT_VIDEO = "data/videos/60spins1.mp4"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _resolve(path: str) -> Path:
    """Find a project file even when the command is started from another folder."""
    given = Path(path)
    if given.is_file():
        return given.resolve()
    rooted = _project_root() / given
    if rooted.is_file():
        return rooted.resolve()
    return given.resolve()


def _annotate(frame: np.ndarray, ellipse, detection, second: float) -> np.ndarray:
    vis = draw_overlay(frame, ellipse, detection)
    ball = "ball --" if detection is None or detection.ball_xy is None else f"ball {detection.ball_conf:.0f}"
    zero = "zero --" if detection is None or detection.zero_xy is None else f"zero {detection.zero_conf:.0f}"
    cv2.putText(vis, f"t={second:.2f}s  {ball}  {zero}", (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    return vis


def main() -> None:
    parser = argparse.ArgumentParser(description="Write tracker overlays for a video.")
    parser.add_argument("--video", default=DEFAULT_VIDEO)
    parser.add_argument("--out", default="notebook/figures/preview")
    parser.add_argument("--start", type=float, default=8.0, help="First second to sample.")
    parser.add_argument("--seconds", type=float, default=4.0, help="Length of the preview clip.")
    parser.add_argument("--every", type=int, default=5, help="Keep one frame out of this many.")
    parser.add_argument("--crop-left", type=float, default=0.36, help="Fraction of the frame to drop on the left.")
    parser.add_argument("--min-conf", type=float, default=30.0)
    args = parser.parse_args()

    video = _resolve(args.video)
    out = _resolve(args.out) if Path(args.out).is_absolute() else _project_root() / args.out
    if not video.is_file():
        raise SystemExit(
            f"could not find {args.video}\nlooked for {video}\n"
            f"project folder is {_project_root()}"
        )
    out.mkdir(parents=True, exist_ok=True)
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise SystemExit(f"found {video} but OpenCV could not read it")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 50.0)
    capture.set(cv2.CAP_PROP_POS_MSEC, args.start * 1000.0)
    ok, first = capture.read()
    if not ok:
        raise SystemExit("no frame at the start time")
    x0 = int(round(first.shape[1] * args.crop_left))
    wheel = first[:, x0:]
    ellipse = fit_wheel_ellipse(wheel)
    if ellipse is None:
        raise SystemExit("no ellipse was accepted on the first frame")

    frames = []
    index = 0
    frame = first
    convention = AngleConvention()
    while frame is not None and index / fps <= args.seconds + 1e-6:
        if index % max(args.every, 1) == 0:
            crop = frame[:, x0:]
            found = detect(crop, ellipse, convention, min_conf=args.min_conf)
            marked = _annotate(crop, ellipse, found, args.start + index / fps)
            frames.append(marked)
            stamp = f"{args.start + index / fps:07.2f}".replace(".", "p")
            cv2.imwrite(str(out / f"t_{stamp}.jpg"), marked)
        index += 1
        ok, frame = capture.read()
        if not ok:
            break
    capture.release()
    if not frames:
        raise SystemExit("no frames were written")
    clip = out / "preview.mp4"
    height, width = frames[0].shape[:2]
    writer = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"mp4v"), max(fps / args.every, 1.0), (width, height))
    for marked in frames:
        writer.write(marked)
    writer.release()
    print(f"wrote {len(frames)} frames to {out}")
    print(f"clip {clip}")
    print(f"sampled from t={args.start:.2f}s for {args.seconds:.2f}s, every {args.every} frames")


if __name__ == "__main__":
    main()
