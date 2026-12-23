# 8. Backend core implemented as a stateful engine fold with a _Functional Core, Imperative Shell_ architecture and an end-to-end wire contract across all project boundaries

Status: accepted

## Context

The first proof-of-concept engine was stateless and arbitrary: a loop that was contaminating the WS API file. The stream was a naive mock, with frontend-view psychoacoustic mappings also being arbitrary decisions. A proper implementation of the project goals requires an established, defensible, and clearly defined contract; persistent memory to capture microstructure features; and clear payload semantics for the frontend.

## Decision

The engine is a pure fold, `step(state, observation, config) -> (state, NoteDecision | None)`, with state threaded by the shell (`pipeline.py`). `Observation` (a 1-second bar: `timestamp_ms, mid, trade_count, bid_depth, ask_depth, after_gap`) is the input contract, and the wire message carries `NoteEvent` (`slot, intensity, regime, pan`) with `note: null` for silent bars. The backend owns slots; the browser owns *pitch*, *names*, *loudness*, *duration*, and *pan law*. The architecture is “functional core, imperative shell”; ports are value types, not abstract classes. `main.py` is the composition root. All wire contracts are to be redefined in accordance with the new semantics, with external API awareness.

## Consequences

Events are now replayable from stored Observations rather than notes; notes are lossy. The same engine can now run on mock, Gemini, and stored data. `/history/recent` no longer derives notes (stubbed until persistence); the wire format has changed, and `engine-scale.json` now only needs slot-count agreement. This overrides ADR 4’s `NoteEvent` message shape and naturally supersedes ADR 5.