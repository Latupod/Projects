"""Bets, points, and log loss from the 18 December 2026 contract."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from roulette_pred.pockets import (
    N_POCKETS,
    circular_pocket_distance,
    number_to_index,
    rank_pockets,
)
from roulette_pred.sectors import N_SECTORS, SECTOR_COUNTS, rank_sectors, sector_of_index

STRAIGHT_WIN = 35.0
STRAIGHT_LOSE = -1.0
TOP3_WIN = 33.0
TOP3_LOSE = -3.0
POINT_BY_RANK = (3, 2, 1)


@dataclass
class SpinScore:
    top1_hit: int
    top3_hit: int
    points: int
    profit_straight: float
    profit_top3: float
    log_loss: float
    p_true: float
    circular_distance: int


@dataclass
class AggregateScore:
    n: int
    top1_hit_rate: float
    top3_hit_rate: float
    mean_points: float
    profit_per_spin_straight: float
    profit_per_unit_straight: float
    profit_per_spin_top3: float
    profit_per_unit_top3: float
    log_loss: float
    mean_p_true: float
    mean_circular_distance: float
    profit_straight_ci95: tuple[float, float]
    profit_top3_unit_ci95: tuple[float, float]
    latency_ms: float

    def as_dict(self) -> dict[str, float | int | list[float]]:
        return {
            "n": self.n,
            "top1_hit_rate": self.top1_hit_rate,
            "top3_hit_rate": self.top3_hit_rate,
            "mean_points": self.mean_points,
            "profit_per_spin_straight": self.profit_per_spin_straight,
            "profit_per_unit_straight": self.profit_per_unit_straight,
            "profit_per_spin_top3": self.profit_per_spin_top3,
            "profit_per_unit_top3": self.profit_per_unit_top3,
            "log_loss": self.log_loss,
            "mean_p_true": self.mean_p_true,
            "mean_circular_distance": self.mean_circular_distance,
            "profit_straight_ci95": list(self.profit_straight_ci95),
            "profit_top3_unit_ci95": list(self.profit_top3_unit_ci95),
            "latency_ms": self.latency_ms,
        }


def score_distribution(probs: np.ndarray, true_index: int) -> SpinScore:
    probs = np.asarray(probs, dtype=float)
    if probs.shape != (N_POCKETS,):
        raise ValueError(f"expected {(N_POCKETS,)}, got {probs.shape}")
    probs = np.clip(probs, 0.0, None)
    total = float(probs.sum())
    if total <= 0:
        probs = np.full(N_POCKETS, 1.0 / N_POCKETS)
    else:
        probs = probs / total
    order = rank_pockets(probs)
    top1 = int(order[0])
    top3 = {int(i) for i in order[:3]}
    rank = int(np.where(order == int(true_index))[0][0])
    points = POINT_BY_RANK[rank] if rank < 3 else 0
    p_true = float(np.clip(probs[int(true_index)], 1e-12, 1.0))
    return SpinScore(
        top1_hit=int(top1 == int(true_index)),
        top3_hit=int(int(true_index) in top3),
        points=points,
        profit_straight=STRAIGHT_WIN if top1 == int(true_index) else STRAIGHT_LOSE,
        profit_top3=TOP3_WIN if int(true_index) in top3 else TOP3_LOSE,
        log_loss=float(-np.log(p_true)),
        p_true=p_true,
        circular_distance=circular_pocket_distance(top1, int(true_index)),
    )


def score_ranked_numbers(rank_numbers: list[int], true_number: int) -> SpinScore:
    """Score a human's ranked pocket numbers with the same bet and point rules."""
    if len(rank_numbers) != 3 or len(set(rank_numbers)) != 3:
        raise ValueError("a ranking needs three distinct pocket numbers")
    probs = np.full(N_POCKETS, 1e-6)
    for weight, number in zip((3.0, 2.0, 1.0), rank_numbers):
        probs[number_to_index(number)] = weight
    return score_distribution(probs, number_to_index(true_number))


def _ci95(values: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    if len(values) == 0:
        return (float("nan"), float("nan"))
    draws = rng.integers(0, len(values), size=(2000, len(values)))
    means = values[draws].mean(axis=1)
    return (float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975)))


def aggregate(rows: list[SpinScore], latency_ms: float, rng: np.random.Generator) -> AggregateScore:
    if not rows:
        empty = _ci95(np.array([]), rng)
        return AggregateScore(
            n=0,
            top1_hit_rate=float("nan"),
            top3_hit_rate=float("nan"),
            mean_points=float("nan"),
            profit_per_spin_straight=float("nan"),
            profit_per_unit_straight=float("nan"),
            profit_per_spin_top3=float("nan"),
            profit_per_unit_top3=float("nan"),
            log_loss=float("nan"),
            mean_p_true=float("nan"),
            mean_circular_distance=float("nan"),
            profit_straight_ci95=empty,
            profit_top3_unit_ci95=empty,
            latency_ms=latency_ms,
        )
    straight = np.array([row.profit_straight for row in rows], dtype=float)
    top3 = np.array([row.profit_top3 for row in rows], dtype=float)
    return AggregateScore(
        n=len(rows),
        top1_hit_rate=float(np.mean([row.top1_hit for row in rows])),
        top3_hit_rate=float(np.mean([row.top3_hit for row in rows])),
        mean_points=float(np.mean([row.points for row in rows])),
        profit_per_spin_straight=float(straight.mean()),
        profit_per_unit_straight=float(straight.mean()),
        profit_per_spin_top3=float(top3.mean()),
        profit_per_unit_top3=float(top3.mean() / 3.0),
        log_loss=float(np.mean([row.log_loss for row in rows])),
        mean_p_true=float(np.mean([row.p_true for row in rows])),
        mean_circular_distance=float(np.mean([row.circular_distance for row in rows])),
        profit_straight_ci95=_ci95(straight, rng),
        profit_top3_unit_ci95=_ci95(top3 / 3.0, rng),
        latency_ms=latency_ms,
    )


@dataclass
class SectorScore:
    hit: int
    profit: float
    units: int
    log_loss: float
    p_true: float
    predicted: int
    true_sector: int


@dataclass
class SectorAggregate:
    n: int
    hit_rate: float
    profit_per_spin: float
    profit_per_unit: float
    log_loss: float
    mean_p_true: float
    profit_unit_ci95: tuple[float, float]
    latency_ms: float

    def as_dict(self) -> dict[str, float | int | list[float]]:
        return {
            "n": self.n,
            "hit_rate": self.hit_rate,
            "profit_per_spin": self.profit_per_spin,
            "profit_per_unit": self.profit_per_unit,
            "log_loss": self.log_loss,
            "mean_p_true": self.mean_p_true,
            "profit_unit_ci95": list(self.profit_unit_ci95),
            "latency_ms": self.latency_ms,
        }


def score_sector(probs: np.ndarray, true_index: int) -> SectorScore:
    """Stake 1 on every pocket in the top quadrant. The 37 pocket probabilities are not used."""
    probs = np.asarray(probs, dtype=float)
    if probs.shape != (N_SECTORS,):
        raise ValueError(f"expected {(N_SECTORS,)}, got {probs.shape}")
    probs = np.clip(probs, 0.0, None)
    total = float(probs.sum())
    if total <= 0:
        probs = uniform_sector_fallback()
    else:
        probs = probs / total
    predicted = int(rank_sectors(probs)[0])
    true_sector = sector_of_index(true_index)
    units = int(SECTOR_COUNTS[predicted])
    hit = predicted == true_sector
    # One winning straight-up pays 35 and the other stakes in the quadrant are lost.
    profit = float(36 - units) if hit else float(-units)
    p_true = float(np.clip(probs[true_sector], 1e-12, 1.0))
    return SectorScore(
        hit=int(hit),
        profit=profit,
        units=units,
        log_loss=float(-np.log(p_true)),
        p_true=p_true,
        predicted=predicted,
        true_sector=true_sector,
    )


def uniform_sector_fallback() -> np.ndarray:
    return np.full(N_SECTORS, 1.0 / N_SECTORS)


def _ci95_unit_ratio(profits: np.ndarray, units: np.ndarray, rng: np.random.Generator) -> tuple[float, float]:
    if len(profits) == 0:
        return (float("nan"), float("nan"))
    draws = rng.integers(0, len(profits), size=(2000, len(profits)))
    ratios = profits[draws].sum(axis=1) / units[draws].sum(axis=1)
    return (float(np.quantile(ratios, 0.025)), float(np.quantile(ratios, 0.975)))


def aggregate_sectors(rows: list[SectorScore], latency_ms: float, rng: np.random.Generator) -> SectorAggregate:
    if not rows:
        return SectorAggregate(
            n=0,
            hit_rate=float("nan"),
            profit_per_spin=float("nan"),
            profit_per_unit=float("nan"),
            log_loss=float("nan"),
            mean_p_true=float("nan"),
            profit_unit_ci95=_ci95_unit_ratio(np.array([]), np.array([]), rng),
            latency_ms=latency_ms,
        )
    profits = np.array([row.profit for row in rows], dtype=float)
    units = np.array([row.units for row in rows], dtype=float)
    return SectorAggregate(
        n=len(rows),
        hit_rate=float(np.mean([row.hit for row in rows])),
        profit_per_spin=float(profits.mean()),
        profit_per_unit=float(profits.sum() / units.sum()),
        log_loss=float(np.mean([row.log_loss for row in rows])),
        mean_p_true=float(np.mean([row.p_true for row in rows])),
        profit_unit_ci95=_ci95_unit_ratio(profits, units, rng),
        latency_ms=latency_ms,
    )
