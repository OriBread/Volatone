from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import suppress
from typing import cast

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

    bar_iter = cast(
        AsyncGenerator[Observation, None],
        bars(builder, interval_s, now_ms=now_ms, sleep=sleep),
    )
    next_bar: asyncio.Future[Observation] | None = None
    try:
        while True:
            # race the WS reader (run_feed) and the flush timer (bars);
            # suspend until either finishes and then return control immediately
            # compare aganst post-hoc polling which checks feed.done() only after a bar arrival
            # (stale, delayed fault detection)
            next_bar = asyncio.ensure_future(anext(bar_iter))
            await asyncio.wait({next_bar, feed}, return_when=asyncio.FIRST_COMPLETED)

            if feed.done():
                if not feed.cancelled():
                    feed_error = feed.exception()
                    if feed_error is not None:
                        feed_failure_reported = True
                        raise RuntimeError("binance feed stopped") from feed_error
                raise RuntimeError("binance feed stopped")

            yield next_bar.result()
    finally:
        if next_bar is not None:
            if not next_bar.done():
                next_bar.cancel()
                with suppress(asyncio.CancelledError):
                    await next_bar
            await bar_iter.aclose()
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
