from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress

from volatone.engine.observation import Observation
from volatone.ingestion.bar_builder import BarBuilder, _wall_clock_ms, bars
from volatone.ingestion.stream_ingest import FeedConfig, run_feed

logger = logging.getLogger(__name__)

_DEFAULT_FEED_CONFIG = FeedConfig()


async def binance_observations(
    builder: BarBuilder,
    cfg: FeedConfig = _DEFAULT_FEED_CONFIG,
    *,
    interval_s: float = 1.0,
    now_ms: Callable[[], int] = _wall_clock_ms,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> AsyncIterator[Observation]:
    feed = asyncio.create_task(run_feed(builder, cfg), name="binance-feed")
    feed_failure_reported = False

    try:
        async for obs in bars(
            builder,
            interval_s,
            now_ms=now_ms,
            sleep=sleep,
        ):
            if feed.done():
                try:
                    feed.result()
                except Exception as feed_error:
                    feed_failure_reported = True
                    raise RuntimeError("binance feed stopped") from feed_error
                raise RuntimeError("binance feed stopped")

            yield obs
    finally:
        feed.cancel()
        try:
            with suppress(asyncio.CancelledError):
                await feed
        except Exception as shutdown_error:
            if not feed_failure_reported:
                logger.warning(
                    "Binance feed failed during source shutdown: %s",
                    shutdown_error,
                )
                raise
