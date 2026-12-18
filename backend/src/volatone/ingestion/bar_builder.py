from __future__ import annotations

import asyncio
import math
import time
from collections.abc import AsyncIterator, Awaitable, Callable

from volatone.engine.observation import Observation

def _wall_clock_ms() -> int:
    return time.time_ns() // 1_000_000

class BarBuilder:
    def __init__(self) -> None:
        self._trade_count = 0
        self._depth: tuple[float, float, float, float] | None = None
        self._after_gap = False
    
    def on_trade(self) -> None:
        """Count one trade in the current bar."""
        self._trade_count += 1
    
    def on_depth(
        self,
        best_bid: float,
        best_ask: float,
        bid_depth: float,
        ask_depth: float,
    ) -> None:
        """Store the latest book snapshot after validating int."""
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
        self._after_gap = True

    def close_bar(self, bucket_start_ms: int) -> Observation | None:
        """Close the current bar, carrying depth forward when available."""
        if self._depth is None:
            self._trade_count = 0
            return None
        
        best_bid, best_ask, bid_depth, ask_depth = self._depth
        observation = Observation(
            timestamp_ms=bucket_start_ms,
            mid=(best_bid + best_ask) / 2,
            trade_count=self._trade_count,
            bid_depth=bid_depth,
            ask_depth=ask_depth,
            after_gap=self._after_gap,
        )
        self._trade_count = 0
        self._after_gap = False
        return observation

async def bars(
    builder: BarBuilder,
    interval_s: float = 1.0,
    *,
    now_ms: Callable[[], int] = _wall_clock_ms,
    sleep: Callable[[float]], Awaitable[None]] = asyncio.sleep,
) -> AsyncIterator[Observation]:
    """Timer flush."""
    # TODO(P16): Implement boundary-aligned timer flushing.
    raise NotImplementedError
    yield   # pragma: no cover