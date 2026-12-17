from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class EngineConfig:
    n_slots: int = 10
    start_slot: int = 5
    h_fast: float = 60.0
    h_slow: float = 1800.0
    h_count: float = 900.0
    h_obi: float = 5.0
    step_thresholds: tuple[float, float, float] = (0.25, 1.0, 2.0)
    intensity_clip_nats: float = math.log(8)
    regime_clip: float = 1.5
    pan_width: float = 0.8
    sigma_floor: float = 1e-8
    min_returns_z: int = 30
    min_returns_regime: int = 300
    min_counts: int = 120

    def __post_init__(self) -> None:
        if self.n_slots < 1:
            raise ValueError("n_slots must be >= 1")
        if not 0 <= self.start_slot < self.n_slots:
            raise ValueError("start_slot must be in [0, n_slots)")

        half_lives = (self.h_fast, self.h_slow, self.h_count, self.h_obi)
        if not all(math.isfinite(value) and value > 0 for value in half_lives):
            raise ValueError("half-lives must be finite and > 0")

        thresholds = self.step_thresholds
        if (
            len(thresholds) != 3
            or not all(math.isfinite(value) and value > 0 for value in thresholds)
            or not thresholds[0] < thresholds[1] < thresholds[2]
        ):
            raise ValueError("step_thresholds must be three finite, increasing positive values")

        if not math.isfinite(self.intensity_clip_nats) or self.intensity_clip_nats <= 0:
            raise ValueError("intensity_clip_nats must be finite and > 0")
        if not math.isfinite(self.regime_clip) or self.regime_clip <= 0:
            raise ValueError("regime_clip must be finite and > 0")
        if not math.isfinite(self.pan_width) or not 0 < self.pan_width <= 1:
            raise ValueError("pan_width must be finite and in (0, 1]")
        if not math.isfinite(self.sigma_floor) or self.sigma_floor <= 0:
            raise ValueError("sigma_floor must be finite and > 0")
        if self.min_returns_z < 0 or self.min_returns_regime < 0 or self.min_counts < 0:
            raise ValueError("minimum counts must be >= 0")

    @property
    def lam_fast(self) -> float:
        return math.pow(0.5, 1.0 / self.h_fast)

    @property
    def lam_slow(self) -> float:
        return math.pow(0.5, 1.0 / self.h_slow)

    @property
    def lam_count(self) -> float:
        return math.pow(0.5, 1.0 / self.h_count)

    @property
    def lam_obi(self) -> float:
        return math.pow(0.5, 1.0 / self.h_obi)
