import dataclasses

from .decision import NoteDecision
from .observation import Observation
from .params import EngineConfig
from .state import EngineState

STUB_INTENSITY_MODULUS = 20
STUB_REGIME_MODULUS = 30


# TODO (P17): Replace placeholder mappings with the real engine behaviour.
def step(
    state: EngineState,
    obs: Observation,
    cfg: EngineConfig,
) -> tuple[EngineState, NoteDecision | None]:
    slot = int(obs.mid) % cfg.n_slots
    new_state = dataclasses.replace(state, slot=slot, prev_mid=obs.mid)

    # TODO(P17): Handle feed-gap recovery; after_gap is ignored by this stub.
    if obs.trade_count == 0:
        return new_state, None

    intensity = (obs.trade_count % STUB_INTENSITY_MODULUS) / 19
    regime = max(
        -cfg.regime_clip,
        min(cfg.regime_clip, ((obs.trade_count % STUB_REGIME_MODULUS) - 15) / 10),
    )
    total = obs.bid_depth + obs.ask_depth
    obi = 0.0 if total == 0 else (obs.bid_depth - obs.ask_depth) / total
    pan = -cfg.pan_width * obi

    return new_state, NoteDecision(slot, intensity, regime, pan)


# Scale Mapping
# (frontend/src/fixtures/engine-scale.json): backend/tests/test_engine.py asserts
# the match, and frontend/src/lib/layout.test.ts asserts each fixture pitch has a
# roll lane.

# EDIT FIXTURE FIRST before touching this to ensure notes don't get silently consumed
#  on the roll
PENTATONIC_NOTES = ["C4", "Eb4", "F4", "G4", "Bb4", "C5", "Eb5", "F5", "G5", "Bb5"]

FULL_SCALE = 0.002  # a 0.2% move between ticks = "maximum" (ARBITRARY)


# TODO(P15.3): delete old functions
def calculate_price_change(current_price: float, previous_price: float) -> float:
    """Returns normalised change: -1.0 (>= FULL_SCALE drop) to 1.0 (>= FULL_SCALE rise)."""
    if previous_price == 0:
        return 0.0
    change = (current_price - previous_price) / previous_price
    return max(-1.0, min(1.0, change / FULL_SCALE))


def generate_note_from_change(price_change: float, price: float) -> dict[str, str | int | float]:
    """
    Pure function: maps price change to a musical note.
    No framework imports therefore no side effects.
    """
    # -1.0 selects the lowest pitch.
    # 0.0 selects the middle of the scale.
    # 1.0 selects the highest pitch.
    idx = round((price_change + 1.0) / 2.0 * (len(PENTATONIC_NOTES) - 1))
    pitch = PENTATONIC_NOTES[idx]

    magnitude = abs(price_change)
    velocity = int(40 + magnitude * 87)
    velocity = max(40, min(127, velocity))  # [40, 127]

    duration_ms = int(500 - magnitude * 400)  # [100, 500]

    return {
        "pitch": pitch,
        "velocity": velocity,
        "duration_ms": duration_ms,
        "trigger_price": price,
    }
