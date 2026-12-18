"""Per-spin label schema shared by hand labels and the synthetic session."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REQUIRED_FIELDS = (
    "spin_id",
    "source_url",
    "video",
    "fps",
    "t_start",
    "t_exit",
    "t_rest",
    "settled_number",
    "settled_pocket_index",
    "track_kept",
)


def validate_label(obj: dict[str, Any]) -> dict[str, Any]:
    missing = [key for key in REQUIRED_FIELDS if key not in obj]
    if missing:
        raise ValueError(f"label missing {missing}")
    if not (obj["t_start"] < obj["t_exit"] < obj["t_rest"]):
        raise ValueError(
            f"{obj['spin_id']}: times must increase t_start < t_exit < t_rest"
        )
    number = int(obj["settled_number"])
    if not 0 <= number <= 36:
        raise ValueError(f"{obj['spin_id']}: settled_number {number} is outside 0..36")
    index = int(obj["settled_pocket_index"])
    if not 0 <= index <= 36:
        raise ValueError(f"{obj['spin_id']}: pocket index {index} is outside 0..36")
    if float(obj["fps"]) <= 0:
        raise ValueError(f"{obj['spin_id']}: fps must be positive")
    obj["track_kept"] = bool(obj["track_kept"])
    return obj


def write_label(path: Path, obj: dict[str, Any]) -> None:
    validate_label(obj)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def read_label(path: Path) -> dict[str, Any]:
    return validate_label(json.loads(path.read_text(encoding="utf-8")))
