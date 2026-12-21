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

# Scale pitch names live in frontend/src/fixtures/engine-scale.json; backend owns slots only.