from __future__ import annotations

import asyncio
import math
import random
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

from volatone.engine.observation import Observation

def _wall_clock_ms() -> int:
    return time.time_ns() // 1_000_000

@dataclass(frozen=True, slots=True)
class MockProfile:
    start_mid: float = 65_000.0
    interval_s: float = 1.0
    cycle_typical_s: float = 45.0
    cycle_high_s: float = 7.5
    cycle_low_s: float = 7.5
    sigma_typical: float = 1.0e-4
    sigma_high: float = 4.0e-4
    sigma_low: float = 3.0e-5
    rate_typical: float = 8.0
    rate_high: float = 25.0
    rate_low: float = 2.0
    zero_trade_prob: float = 0.02
    depth_mean: float = 5.0
    imbalance_persistence: float = 0.95
    gap_prob_per_bar: float = 1 / 300
    gap_min_bars: int = 5
    gap_max_bars: int = 15

    def __post_init__(self) -> None:
        positive_values = (
            self.start_mid,
            self.interval_s,
            self.cycle_typical_s,
            self.cycle_high_s,
            self.cycle_low_s,
        )
        if not all(math.isfinite(value) and value > 0 for value in positive_values):
            raise ValueError("start_mid, interval, and cycle durations must be finite and > 0")

        nonnegative_values = (
            self.sigma_typical,
            self.sigma_high,
            self.sigma_low,
            self.rate_typical,
            self.rate_high,
            self.rate_low,
            self.depth_mean,
        )
        if not all(math.isfinite(value) and value >= 0 for value in nonnegative_values):
            raise ValueError("sigmas, rates, and depth_mean must be finite and >= 0")

        probabilities = (self.zero_trade_prob, self.gap_prob_per_bar)
        if not all(math.isfinite(value) and 0 <= value <= 1 for value in probabilities):
            raise ValueError("probabilities must be finite and in [0, 1]")

        if not math.isfinite(self.imbalance_persistence) or not (
            0 <= self.imbalance_persistence <= 1
        ):
            raise ValueError("imbalance_persistence must be finite and in [0, 1]")

        if self.gap_min_bars < 1 or self.gap_max_bars < self.gap_min_bars:
            raise ValueError("gap lengths must satisfy 1 <= gap_min_bars <= gap_max_bars")

        if self.interval_s * 1000 < 1:
            raise ValueError("interval_s must be at least one millisecond")


def _poisson(rng: random.Random, lam: float) -> int:
    if lam == 0:
        return 0

    limit = math.exp(-lam)
    product = 1.0
    count = 0
    while product > limit:
        count += 1
        product *= rng.random()
    return count - 1


def _regime(profile: MockProfile, bar_index: int) -> tuple[float, float]:
    cycle_s = profile.cycle_typical_s + profile.cycle_high_s + profile.cycle_low_s
    position_s = (bar_index * profile.interval_s) % cycle_s

    if position_s < profile.cycle_typical_s:
        return profile.sigma_typical, profile.rate_typical
    if position_s < profile.cycle_typical_s + profile.cycle_high_s:
        return profile.sigma_high, profile.rate_high
    return profile.sigma_low, profile.rate_low


async def mock_observations(
    profile: MockProfile = MockProfile(),
    *,
    seed: int | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    now_ms: Callable[[], int] = _wall_clock_ms,
) -> AsyncIterator[Observation]:
    rng = random.Random(seed)
    interval_ms = round(profile.interval_s * 1000)
    mid = profile.start_mid
    imbalance = 0.0
    bar_index = 0
    after_gap = False

    while True:
        sigma, rate = _regime(profile, bar_index)

        if not after_gap and rng.random() < profile.gap_prob_per_bar:
            gap_bars = rng.randint(profile.gap_min_bars, profile.gap_max_bars)
            for _ in range(gap_bars):
                await sleep(profile.interval_s)
            mid *= math.exp(rng.gauss(0.0 sigma * math.sqrt(gap_bars)))
            bar_index += gap_bars
            afer_gap = True
            continue

        await sleep(profile.interval_s)
        mid *= math.exp(rng.gauss(0.0, sigma))

        if rng.random() < profile.zero_trade_prob:
            trade_count = 0
        else:
            trade_count = _poisson(rng, rate)

        rho = profile.imbalance_persistence
        imbalance = rho * imbalance + math.sqrt(1.0 - rho**2) * rng.gauss(0.0, 0.5)
        imbalance = max(-0.9, min(0.9, imbalance))

        total_depth = 2.0 * profile.depth_mean * math.exp(rng.gauss(0.0, 0.2))
        bid_depth = total_depth * (1.0 + imbalance) / 2.0
        ask_depth = total_depth * (1.0 - imbalance) / 2.0

        timestamp_ms = (now_ms() // interval_ms) * interval_ms
        yield Observation(
            timestamp_ms=timestamp_ms,
            mid=mid,
            trade_count=trade_count,
            bid_depth=bid_depth,
            ask_depth=ask_depth,
            after_gap=after_gap,
        )

        after_gap = False
        bar_index += 1