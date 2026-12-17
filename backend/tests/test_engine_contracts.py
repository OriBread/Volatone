import dataclasses
import itertools
import json
import math
from pathlib import Path

import pytest

from volatone.engine.core import step
from volatone.engine.decision import NoteDecision
from volatone.engine.observation import Observation
from volatone.engine.params import EngineConfig
from volatone.engine.state import initial_state

SCALE_FIXTURE = json.loads(
    (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "src"
        / "fixtures"
        / "engine-scale.json"
    ).read_text()
)

def test_observation_valid_and_frozen() -> None:
    obs = Observation(
        timestamp_ms=1_000,
        mid=100.5,
        trade_count=3,
        bid_depth=5.0,
        ask_depth=7.0,
        after_gap=True,
    )

    assert obs.mid == 100.5
    assert obs.after_gap is True
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(obs, "timestamp_ms", 2_000)

def test_observation_rejects_invalid_values() -> None:
    with pytest.raises(ValueError):
        Observation(1_000, 0.0, 1, 1.0, 1.0)
    with pytest.raises(ValueError):
        Observation(1_000, math.nan, 1, 1.0, 1.0)
    with pytest.raises(ValueError):
        Observation(1_000, 100.0, -1, 1.0, 1.0)
    with pytest.raises(ValueError):
        Observation(1_000, 100.0, 1, -1.0, 1.0)
    with pytest.raises(ValueError):
        Observation(1_000, 100.0, 1, 1.0, -1.0)


def test_note_decision_valid_and_rejects_invalid_values() -> None:
    decision = NoteDecision(slot=2, intensity=0.5, regime=0.0, pan=-0.25)
    assert decision.slot == 2

    with pytest.raises(ValueError):
        NoteDecision(slot=2, intensity=1.1, regime=0.0, pan=0.0)
    with pytest.raises(ValueError):
        NoteDecision(slot=2, intensity=0.5, regime=0.0, pan=-1.1)
    with pytest.raises(ValueError):
        NoteDecision(slot=-1, intensity=0.5, regime=0.0, pan=0.0)
    with pytest.raises(ValueError):
        NoteDecision(slot=2, intensity=0.5, regime=math.nan, pan=0.0)


def test_engine_config_defaults_and_lam_fast() -> None:
    cfg = EngineConfig()

    assert cfg.n_slots == 10
    assert cfg.start_slot == 5
    assert cfg.h_fast == 60.0
    assert cfg.h_slow == 1800.0
    assert cfg.h_count == 900.0
    assert cfg.h_obi == 5.0
    assert cfg.step_thresholds == (0.25, 1.0, 2.0)
    assert cfg.intensity_clip_nats == math.log(8)
    assert cfg.regime_clip == 1.5
    assert cfg.pan_width == 0.8
    assert cfg.sigma_floor == 1e-8
    assert cfg.min_returns_z == 30
    assert cfg.min_returns_regime == 300
    assert cfg.min_counts == 120
    assert cfg.lam_fast == 0.5 ** (1 / 60)


def test_engine_config_rejects_invalid_values() -> None:
    with pytest.raises(ValueError):
        EngineConfig(start_slot=10)
    with pytest.raises(ValueError):
        EngineConfig(step_thresholds=(0.25, 0.25, 2.0))
    with pytest.raises(ValueError):
        EngineConfig(h_fast=0.0)


def test_initial_state_has_expected_values() -> None:
    state = initial_state(EngineConfig())

    assert state.slot == 5
    assert state.prev_mid is None
    assert state.n_returns == 0
    assert state.var_fast == 0.0
    assert state.var_slow == 0.0
    assert state.count_baseline == 0.0
    assert state.n_counts == 0
    assert state.obi_smooth == 0.0


def test_step_is_deterministic_and_does_not_mutate_input() -> None:
    cfg = EngineConfig()
    state = initial_state(cfg)
    original_state = state
    obs = Observation(1_000, 100.5, 7, 5.0, 3.0)

    result_one = step(state, obs, cfg)
    result_two = step(state, obs, cfg)

    assert result_one == result_two
    assert state == original_state


def test_step_output_ranges_over_observation_grid() -> None:
    cfg = EngineConfig()
    mids = (1.0, 64_999.5, 1e9)
    trade_counts = (0, 1, 7, 19, 20, 29, 30, 500)
    depths = ((0.0, 0.0), (5.0, 0.0), (0.0, 5.0), (3.0, 3.0))

    for mid, trade_count, depth_pair, after_gap in itertools.product(
        mids, trade_counts, depths, (False, True)
    ):
        bid_depth, ask_depth = depth_pair
        obs = Observation(
            timestamp_ms=1_000,
            mid=mid,
            trade_count=trade_count,
            bid_depth=bid_depth,
            ask_depth=ask_depth,
            after_gap=after_gap,
        )
        state, decision = step(initial_state(cfg), obs, cfg)

        assert 0 <= state.slot < cfg.n_slots
        assert state.prev_mid == obs.mid
        assert all(
            math.isfinite(value)
            for value in (
                state.var_fast,
                state.var_slow,
                state.count_baseline,
                state.obi_smooth,
            )
        )

        if trade_count == 0:
            assert decision is None
            continue

        assert decision is not None
        assert 0 <= decision.slot < cfg.n_slots
        assert 0.0 <= decision.intensity <= 1.0
        assert -cfg.regime_clip <= decision.regime <= cfg.regime_clip
        assert -1.0 <= decision.pan <= 1.0
        assert all(
            math.isfinite(value)
            for value in (decision.intensity, decision.regime, decision.pan)
        )

def test_silent_step_still_advances_state() -> None:
    cfg = EngineConfig()
    obs = Observation(1_000, 100.5, 0, 0.0, 0.0)

    state, decision = step(initial_state(cfg), obs, cfg)

    assert decision is None
    assert state.prev_mid == obs.mid


def test_scale_fixture_has_one_note_per_slot() -> None:
    notes = SCALE_FIXTURE["notes"]

    assert len(notes) == EngineConfig().n_slots