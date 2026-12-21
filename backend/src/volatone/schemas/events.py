from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from volatone.engine.params import EngineConfig

_CFG = EngineConfig()


class NoteEvent(BaseModel):
    """What the engine decided for one bar. The browser decides how it sounds."""

    model_config = ConfigDict(frozen=True)

    slot: int = Field(
        ge=0,
        le=_CFG.n_slots - 1,
        description="Scale slot; the browser maps slot to pitch",
    )
    intensity: float = Field(
        ge=0.0,
        le=1.0,
        description="Relative trading activity, 0 to 1",
    )
    regime: float = Field(
        ge=-_CFG.regime_clip,
        le=_CFG.regime_clip,
        description="Volatility regime",
    )
    pan: float = Field(
        ge=-1.0,
        le=1.0,
        description="Stereo position; bids left (negative)",
    )


class TickAndNote(BaseModel):
    """One message per bar. note is None for a silent (zero-trade) bar."""

    model_config = ConfigDict(frozen=True)

    type: Literal["tick_and_note"] = "tick_and_note"
    timestamp_ms: int = Field(description="Bar bucket start, Unix epoch ms")
    price: float = Field(gt=0, description="Mid price at bar close")
    note: NoteEvent | None
