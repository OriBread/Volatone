import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest

from volatone.engine.core import step as real_step
from volatone.engine.decision import NoteDecision
from volatone.engine.observation import Observation
from volatone.engine.params import EngineConfig
from volatone.engine.state import EngineState
from volatone.pipeline import run_pipeline


class RecordingBroadcaster:
    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []

    async def broadcast(self, message: dict[str, Any]) -> None:
        self.messages.append(message)


def sample_observations() -> list[Observation]:
    return [
        Observation(1_000, 101.0, 3, 5.0, 4.0),
        Observation(2_000, 102.0, 0, 5.0, 4.0),
        Observation(3_000, 103.0, 8, 6.0, 3.0),
    ]


async def observation_source(
    observations: list[Observation],
) -> AsyncIterator[Observation]:
    for observation in observations:
        yield observation


def test_run_pipeline_broadcasts_messages_and_finishes() -> None:
    observations = sample_observations()
    broadcaster = RecordingBroadcaster()
    cfg = EngineConfig()

    asyncio.run(run_pipeline(observation_source(observations), broadcaster, cfg))

    assert len(broadcaster.messages) == 3
    for observation, message in zip(observations, broadcaster.messages, strict=True):
        assert message["type"] == "tick_and_note"
        assert message["price"] == observation.mid
        assert message["timestamp_ms"] == observation.timestamp_ms

        note = message["note"]
        if observation.trade_count == 0:
            assert note is None
            continue

        assert isinstance(note, dict)
        assert set(note) == {"slot", "intensity", "regime", "pan"}
        assert 0 <= note["slot"] < cfg.n_slots
        assert 0.0 <= note["intensity"] <= 1.0
        assert -cfg.regime_clip <= note["regime"] <= cfg.regime_clip
        assert -1.0 <= note["pan"] <= 1.0


def test_run_pipeline_threads_state_between_steps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_states: list[EngineState] = []
    returned_states: list[EngineState] = []

    def spy(
        state: EngineState,
        obs: Observation,
        cfg: EngineConfig,
    ) -> tuple[EngineState, NoteDecision | None]:
        seen_states.append(state)
        next_state, decision = real_step(state, obs, cfg)
        returned_states.append(next_state)
        return next_state, decision

    monkeypatch.setattr("volatone.pipeline.step", spy)

    async def run() -> None:
        await run_pipeline(observation_source(sample_observations()), RecordingBroadcaster())

    asyncio.run(run())

    assert len(seen_states) == 3
    assert seen_states[1] is returned_states[0]
