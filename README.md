# Volatone

> **Status:** **Active Work-in-Progress (Summer - Winter 2026)**
> This repository is an ongoing personal project focused on merging financial statistical properties, high-performance systems engineering and music theory. Under active construction (WIP 🙏)

Volatone is a real-time data translation framework designed to ingest high-frequency market data and algorithmically transform order book dynamics into live, multi-instrument musical compositions. Whilst music convention is shaped by history, culture and tradition, there are consistent enough psychoacoustic signals mappable to this domain space which I intend to explore.

Rather than simply mapping a lagging closing price to a basic sound graph, this project aims to sonify the underlying **market behaviour and liquidity depth.**, eventually extending to longer time horizons. The end goal is to interpret these financial microstructural patterns through the rulesets of harmonic music theory, and *(hopefully)* make some pleasant-sounding music from the madness.


## Architecture

```mermaid
flowchart LR
    X["Exchange feed (planned)<br/>VOLATONE_SOURCE=mock by default"] -- WebSocket --> B["Backend: FastAPI + engine<br/>Observation → step(state, obs, cfg) → NoteDecision or None"]
    B <-- "SQL (configured; live pipeline not wired to persistence)" --> D[(Postgres / TimescaleDB)]
    B -- "WebSocket: tick_and_note" --> U["Browser: React + Tone.js<br/>maps slot to pitch and renders sound"]
    C["S3 + CloudFront (planned)"] -- static app --> U
```

## Stack
| Area | Choice |
| --- | --- |
| Backend | Python 3.12, FastAPI, Pydantic |
| Frontend | React, TypeScript, Tailwind, Vite, Tone.js |
| Database | PostgreSQL (TimescaleDB) |
| Tooling | uv, ruff, mypy, pytest, ESLint, Prettier, Vitest |
| Delivery | Docker Compose, GitHub Actions, AWS (EC2, S3, CloudFront) |

## Quick start

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 22+, and Docker.

```bash
cp .env.example .env
make install
docker compose up -d db     # start the database
make dev-backend            # terminal 1: API on http://localhost:8000
make dev-frontend           # terminal 2: app on http://localhost:5173
```

Run `make help` for all commands. _API docs (TBD)_

### Sources

`VOLATONE_SOURCE` selects `mock` (default) or `binance`. Binance uses the combined `btcusdt@trade` and `btcusdt@depth5@100ms` streams (BTC/USDT).

Set `VOLATONE_CAPTURE_DIR` to a writable directory to save captures. 
Each `bars-YYYY-MM-DD-DD.jsonl` file contains one compact JSON object per line:
version 1 (`v: 1`), with `timestamp_ms`, `mid`, `trade_count`, `bid_depth`, `ask_depth`, and `after_gap`. Live captures may also include bid/ask prices, trade volume, and buy/sell counts.

Check a capture with `cd backend && uv run python scripts/check_capture.py /path/to/capture`.

If no stream message arrives within the 10-second stale timeout, the feed marks a 
gap, clears partial-bar data, and reconnects with jittered exponential backoff. 
AFter recovery, the first emitted bar has `after_gap: true`.
