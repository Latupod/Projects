"""Score a volunteer sheet with the same points and bets as the models.

No volunteer results are invented. This module only scores a sheet you supply.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from roulette_pred.eval.metrics import aggregate, score_ranked_numbers
from roulette_pred.schema import read_label

import numpy as np


def score_sheet(sheet: Path, label_dir: Path) -> dict:
    labels = {item["spin_id"]: item for item in (read_label(path) for path in sorted(label_dir.glob("*.json")))}
    groups: dict[tuple[str, str], list] = defaultdict(list)
    with sheet.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if not row.get("participant_id"):
                continue
            label = labels[row["spin_id"]]
            ranks = [int(row["rank1"]), int(row["rank2"]), int(row["rank3"])]
            groups[(row["skill"], row["cutoff"])].append(
                score_ranked_numbers(ranks, int(label["settled_number"]))
            )
    rng = np.random.default_rng(0)
    return {
        f"{skill}/{cutoff}": aggregate(rows, 0.0, rng).as_dict()
        for (skill, cutoff), rows in sorted(groups.items())
    }


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: python -m roulette_pred.eval.humans SHEET.csv LABEL_DIR")
    print(json.dumps(score_sheet(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))


if __name__ == "__main__":
    main()
