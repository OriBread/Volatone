from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

from volatone.engine.observation import Observation

logger = logging.getLogger(__name__)
LATE_WARN_MS = 250


def _wall_clock_ms() -> int:
    return time.time_ns() // 1_000_000


@dataclass(frozen=True, slots=True)
class BarExtras:
    best_bid: float
    best_ask: float
    trade_volume: float
    buy_count: int
    sell_count: int


class BarBuilder:
    def __init__(self, interval_ms: int = 1000) -> None:
        if interval_ms <= 0:
            raise ValueError("interval_ms must be > 0")

        self._interval_ms = interval_ms
        self._trade_count = 0
        self._trade_volume = 0.0
        self._buy_count = 0
        self._sell_count = 0
        self._depth: tuple[float, float, float, float] | None = None
        self._after_gap = False
        self._last_bucket_ms: int | None = None
        self._last_extras: BarExtras | None = None

    @property
    def last_extras(self) -> BarExtras | None:
        return self._last_extras

    def on_trade(
        self,
        quantity: float = 0.0,
        buyer_is_maker: bool | None = None,
    ) -> None:
        """Counts fills, not orders"""
        if not math.isfinite(quantity) or quantity < 0:
            raise ValueError("trade quantity must be finite and >= 0")

        trade_volume = self._trade_volume + quantity
        if not math.isfinite(trade_volume):
            raise ValueError("trade volume must be finite")

        self._trade_count += 1
        self._trade_volume = trade_volume
        if buyer_is_maker is True:
            self._sell_count += 1
        elif buyer_is_maker is False:
            self._buy_count += 1

    def on_depth(
        self,
        best_bid: float,
        best_ask: float,
        bid_depth: float,
        ask_depth: float,
    ) -> None:
        """Store the latest book snapshot after validating values."""
        values = (best_bid, best_ask, bid_depth, ask_depth)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("book values must be finite")
        if best_bid <= 0 or best_ask <= 0:
            raise ValueError("prices must be > 0")
        if bid_depth < 0 or ask_depth < 0:
            raise ValueError("depths must be >= 0")
        if best_bid > best_ask:
            raise ValueError("best_bid must not exceed best_ask")

        self._depth = values

    def mark_gap(self) -> None:
        """Discard partial-bar data and flag the next emitted bar."""
        self._depth = None
        self._trade_count = 0
        self._trade_volume = 0.0
        self._buy_count = 0
        self._sell_count = 0
        self._after_gap = True

    def close_bar(self, bucket_start_ms: int) -> Observation | None:
        """Close the current bar, carrying depth forward when available."""
        self._last_extras = None

        if self._last_bucket_ms is not None and bucket_start_ms <= self._last_bucket_ms:
            self._trade_count = 0
            self._trade_volume = 0.0
            self._buy_count = 0
            self._sell_count = 0
            return None

        if self._depth is None:
            self._trade_count = 0
            self._trade_volume = 0.0
            self._buy_count = 0
            self._sell_count = 0
            return None

        best_bid, best_ask, bid_depth, ask_depth = self._depth
        skipped_bucket = (
            self._last_bucket_ms is not None
            and bucket_start_ms - self._last_bucket_ms > self._interval_ms
        )
        observation = Observation(
            timestamp_ms=bucket_start_ms,
            mid=(best_bid + best_ask) / 2,
            trade_count=self._trade_count,
            bid_depth=bid_depth,
            ask_depth=ask_depth,
            after_gap=self._after_gap or skipped_bucket,
        )
        self._last_extras = BarExtras(
            best_bid=best_bid,
            best_ask=best_ask,
            trade_volume=self._trade_volume,
            buy_count=self._buy_count,
            sell_count=self._sell_count,
        )
        self._last_bucket_ms = bucket_start_ms
        self._trade_count = 0
        self._trade_volume = 0.0
        self._buy_count = 0
        self._sell_count = 0
        self._after_gap = False
        return observation


async def bars(
    builder: BarBuilder,
    interval_s: float = 1.0,
    *,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    now_ms: Callable[[], int] = _wall_clock_ms,
) -> AsyncIterator[Observation]:
    """Timer flush."""
    interval_ms = round(interval_s * 1000)
    if interval_ms < 1:
        raise ValueError("interval_s must round to at least 1 ms")

    while True:
        now = now_ms()
        boundary = (now // interval_ms + 1) * interval_ms
        await sleep((boundary - now) / 1_000)

        woke = now_ms()
        lateness = woke - boundary
        if lateness > LATE_WARN_MS:
            logger.warning("bar timer woke %d ms late", lateness)

        observation = builder.close_bar(boundary - interval_ms)
        if observation is not None:
            yield observation
