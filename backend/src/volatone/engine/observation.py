from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Observation:
    timestamp_ms: int
    mid: float
    trade_count: int
    bid_depth: float
    ask_depth: float
    after_gap: bool = False

    def __post_init__(self) -> None:
        if not math.isfinite(self.mid) or self.mid <= 0:
            raise ValueError("mid must be finite and > 0")
        if self.trade_count < 0:
            raise ValueError("trade_count must be >= 0")
        if not math.isfinite(self.bid_depth) or self.bid_depth < 0:
            raise ValueError("bid_depth must be finite and >= 0")
        if not math.isfinite(self.ask_depth) or self.ask_depth < 0:
            raise ValueError("ask_depth must be finite and >= 0")
