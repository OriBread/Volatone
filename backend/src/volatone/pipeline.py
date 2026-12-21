import logging
from collections.abc import AsyncIterator
from typing import Any, Protocol

from volatone.engine.core import step
from volatone.engine.decision import NoteDecision
from volatone.engine.observation import Observation
from volatone.engine.params import EngineConfig
from volatone.engine.state import EngineState, initial_state
from volatone.schemas.events import NoteEvent, TickAndNote

logger = logging.getLogger(__name__)

class Broadcaster(Protocol):
    async def broadcast(self, message: dict[str, Any]) -> None: ...

def to_message(
    obs: Observation,
    decision: NoteDecision | None,
) -> TickAndNote:
    note = (
        None
        if decision is None
        else NoteEvent(
            slot=decision.slot,
            intensity=decision.intensity,
            regime=decision.regime,
            pan=decision.pan,
        )
    )
    return TickAndNote(
        timestamp_ms=obs.timestamp_ms,
        price=obs.mid,
        note=note,
    )

async def run_pipeline(
    source: AsyncIterator[Observation],
    broadcaster: Broadcaster,
    cfg: EngineConfig | None = None,
) -> None:
    cfg = cfg or EngineConfig()
    state: EngineState = initial_state(cfg)
    logger.info("pipeline started")

    async for obs in source:
        state, decision = step(state, obs, cfg)
        message = to_message(obs, decision).model_dump(mode="json")
        await broadcaster.broadcast(message)
    
    logger.warning("observation source ended")
