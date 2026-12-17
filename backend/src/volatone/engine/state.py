from __future__ import annotations

from dataclasses import dataclass

from .params import EngineConfig


@dataclass(frozen=True)
class EngineState:
    slot: int
    prev_mid: float | None
    n_returns: int
    var_fast: float
    var_slow: float
    count_baseline: float
    n_counts: int
    obi_smooth: float


def initial_state(cfg: EngineConfig) -> EngineState:
    return EngineState(
        slot=cfg.start_slot,
        prev_mid=None,
        n_returns=0,
        var_fast=0.0,
        var_slow=0.0,
        count_baseline=0.0,
        n_counts=0,
        obi_smooth=0.0,
    )
