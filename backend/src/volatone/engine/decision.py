from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class NoteDecision:
    slot: int
    intensity: float
    regime: float
    pan: float

    def __post_init__(self) -> None:
        if self.slot < 0:
            raise ValueError("slot must be >= 0")
        if not math.isfinite(self.intensity) or not 0 <= self.intensity <= 1:
            raise ValueError("intensity must be finite and in [0, 1]")
        if not math.isfinite(self.regime):
            raise ValueError("regime must be finite")
        if not math.isfinite(self.pan) or not -1 <= self.pan <= 1:
            raise ValueError("pan must be finite and in [-1, 1]")
