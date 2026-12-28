# 9. Ingestion source (gemini replaced with binance) uses a bar flush mechanism to deliver time-bucketed aggregated observations to core. Engine state is rebuilt using stored Observations.

Status: accepted

## Context

The MVP core logic for the financial microstructure utilises EWMA half-lives. These half-lives are measured in bars, and so bars mus be evenly spaced. Binance depth snapshots carry no documented exchange timestamp, so event-time bucketing is impossible for the depth side. Events (ontrade) arrive irregularly, including long silences in a connected stream.

## Decision

Time bars are processed from a wall-clock timer. A "bar builder" is populated by the source stream, with bars() flushing results as Observations to the core engine; achieved by sleeping to the next boundary and stamping the bar with its bucket start. On empty bars (from timeouts/disconnects), it carries the last depth forward so the core logic stays robust against incoming data silences. Gaps are signalled by `mark_gap` (feed down) and by timestamp jumps (local stalls); both set `after_gap`. A stale socket (no message for `stale_timeout_s`) is treated as a feed drop.

## Consequences

Bar membership near a boundary depends on arrival jitter, so bars cannot be rebuilt exactly from raw mesages. This is why Observations, not raw messages or notes, are captured (JSONL) and are the replay source. The system depends on a sane local clock.
