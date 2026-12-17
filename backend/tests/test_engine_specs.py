import random

import pytest

from volatone.engine.core import step
from volatone.engine.observation import Observation
from volatone.engine.params import EngineConfig
from volatone.engine.state import initial_state


@pytest.mark.xfail(strict=True, reason="P17: real step() not implemented")
def test_warm_up_holds_the_slot() -> None:
    cfg = EngineConfig()
    rng = random.Random(1234)
    mid = 65_000.0
    state = initial_state(cfg)

    for index in range(cfg.min_returns_z):
        mid += rng.uniform(-100.0, 100.0)
        obs = Observation(
            timestamp_ms=(index + 1) * 1_000,
            mid=mid,
            trade_count=5,
            bid_depth=0.0,
            ask_depth=0.0,
        )
        state, _ = step(state, obs, cfg)
        assert state.slot == cfg.start_slot


@pytest.mark.xfail(strict=True, reason="P17: real step() not implemented")
def test_flat_market_stays_put() -> None:
    cfg = EngineConfig()
    state = initial_state(cfg)

    for index in range(200):
        obs = Observation(
            timestamp_ms=(index + 1) * 1_000,
            mid=65_000.0,
            trade_count=5,
            bid_depth=0.0,
            ask_depth=0.0,
        )
        state, _ = step(state, obs, cfg)
        assert state.slot == cfg.start_slot


@pytest.mark.xfail(strict=True, reason="P17: real step() not implemented")
def test_gap_bar_does_not_move_the_slot() -> None:
    cfg = EngineConfig()
    state = initial_state(cfg)

    for index in range(100):
        obs = Observation(
            timestamp_ms=(index + 1) * 1_000,
            mid=65_000.0,
            trade_count=5,
            bid_depth=0.0,
            ask_depth=0.0,
        )
        state, _ = step(state, obs, cfg)

    previous_slot = state.slot
    gap_obs = Observation(
        timestamp_ms=101_000,
        mid=65_433.0,
        trade_count=5,
        bid_depth=0.0,
        ask_depth=0.0,
        after_gap=True,
    )
    state, _ = step(state, gap_obs, cfg)

    assert state.slot == previous_slot


@pytest.mark.xfail(strict=True, reason="P17: real step() not implemented")
def test_maximum_slot_step_is_three() -> None:
    cfg = EngineConfig()
    rng = random.Random(1234)
    mid = 65_000.0
    state = initial_state(cfg)
    previous_slot = state.slot

    for index in range(300):
        mid += rng.uniform(-100.0, 100.0)
        obs = Observation(
            timestamp_ms=(index + 1) * 1_000,
            mid=mid,
            trade_count=5,
            bid_depth=0.0,
            ask_depth=0.0,
        )
        state, _ = step(state, obs, cfg)

        assert 0 <= state.slot < cfg.n_slots
        distance = abs(state.slot - previous_slot)
        assert min(distance, cfg.n_slots - distance) <= 3
        previous_slot = state.slot
