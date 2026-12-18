"""Write hand labels in the shared spin schema.

A label is the settled pocket and three times. It is not a ball position
and it is not a trace of the wheel. The tracker reads those from the frames.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from roulette_pred.pockets import number_to_index
from roulette_pred.schema import write_label


def import_sheet(sheet: Path, out_dir: Path, video: str, source_url: str, fps: float) -> int:
    """Write one JSON per filled row. Blank rows are left for later."""
    written = 0
    with sheet.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            spin_id = (row.get("spin_id") or "").strip()
            if not spin_id:
                continue
            raw = [row.get("t_start_s", ""), row.get("t_exit_s", ""), row.get("t_rest_s", ""), row.get("settled_number", "")]
            if any(str(item).strip() == "" for item in raw):
                continue
            number = int(row["settled_number"])
            write_label(
                out_dir / f"{spin_id}.json",
                {
                    "spin_id": spin_id,
                    "source_url": source_url,
                    "video": video,
                    "fps": fps,
                    "t_start": float(row["t_start_s"]),
                    "t_exit": float(row["t_exit_s"]),
                    "t_rest": float(row["t_rest_s"]),
                    "settled_number": number,
                    "settled_pocket_index": number_to_index(number),
                    "track_kept": False,
                    "notes": "Hand label of the settled number and the three times.",
                },
            )
            written += 1
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description="Write a roulette spin label JSON.")
    parser.add_argument("--sheet", type=Path, help="CSV with spin_id, t_start_s, t_exit_s, t_rest_s, settled_number")
    parser.add_argument("--out-dir", type=Path, help="Directory for one JSON per spin when --sheet is set")
    parser.add_argument("--spin-id")
    parser.add_argument("--video", required=True)
    parser.add_argument("--source-url", required=True)
    parser.add_argument("--fps", type=float, required=True)
    parser.add_argument("--t-start", type=float)
    parser.add_argument("--t-exit", type=float)
    parser.add_argument("--t-rest", type=float)
    parser.add_argument("--number", type=int)
    parser.add_argument("--out")
    args = parser.parse_args()
    if args.sheet is not None:
        if args.out_dir is None:
            parser.error("--sheet needs --out-dir")
        count = import_sheet(args.sheet, args.out_dir, args.video, args.source_url, args.fps)
        print(f"wrote {count} labels to {args.out_dir}")
        return
    if not all(
        [
            args.spin_id,
            args.t_start is not None,
            args.t_exit is not None,
            args.t_rest is not None,
            args.number is not None,
            args.out,
        ]
    ):
        parser.error("one spin needs --spin-id, --t-start, --t-exit, --t-rest, --number, and --out")
    write_label(
        Path(args.out),
        {
            "spin_id": args.spin_id,
            "source_url": args.source_url,
            "video": args.video,
            "fps": args.fps,
            "t_start": args.t_start,
            "t_exit": args.t_exit,
            "t_rest": args.t_rest,
            "settled_number": args.number,
            "settled_pocket_index": number_to_index(args.number),
            "track_kept": True,
            "notes": "Hand label.",
        },
    )
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
