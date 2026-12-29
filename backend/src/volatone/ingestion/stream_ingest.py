from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Protocol

from websockets.asyncio.client import connect as websocket_connect
from websockets.exceptions import WebSocketException

from volatone.ingestion.bar_builder import BarBuilder
from volatone.ingestion.binance_parse import (
    DepthMsg,
    ReplyMsg,
    TradeMsg,
    build_subscribe,
    classify,
)

logger = logging.getLogger(__name__)


class WebSocketLike(Protocol):
    async def send(self, message: str) -> None: ...

    async def recv(self) -> str | bytes: ...


Connect = Callable[[str], AbstractAsyncContextManager[WebSocketLike]]


class FeedError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class FeedConfig:
    url: str = "wss://stream.binance.com:9443/stream"
    symbol: str = "btcusdt"
    stale_timeout_s: float = 10.0  # set from the measured maximum inter-message gap (~ 3*3151ms)
    depth_stale_timeout_s: float = 5.0  # measured max depth gap 532 ms in the S0 report
    backoff_base_s: float = 0.5
    backoff_max_s: float = 15.0


async def run_feed(
    builder: BarBuilder,
    cfg: FeedConfig = FeedConfig(),
    *,
    connect: Connect = websocket_connect,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    rand: Callable[[], float] = random.random,
    monotonic: Callable[[], float] = time.monotonic,
) -> None:
    attempt = 0

    while True:
        try:
            async with connect(cfg.url) as ws:
                logger.info("connected")
                await ws.send(build_subscribe(cfg.symbol))
                last_depth = monotonic()
                depth_accepted = False

                while True:
                    if monotonic() - last_depth > cfg.depth_stale_timeout_s:
                        raise TimeoutError("depth stream stalled")
                    raw = await asyncio.wait_for(ws.recv(), cfg.stale_timeout_s)
                    preview = (
                        raw.decode("utf-8", errors="replace")[:200]
                        if isinstance(raw, bytes)
                        else raw[:200]
                    )

                    try:
                        parsed = json.loads(raw)
                    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                        logger.warning("invalid JSON (%s); payload preview=%r", exc, preview)
                        continue

                    try:
                        msg = classify(parsed)
                    except ValueError as exc:
                        logger.warning(
                            "invalid feed message (%s); payload preview=%r", exc, preview
                        )
                        continue

                    if isinstance(msg, TradeMsg):
                        builder.on_trade(msg.quantity, msg.buyer_is_maker)
                    elif isinstance(msg, DepthMsg):
                        try:
                            builder.on_depth(
                                msg.best_bid,
                                msg.best_ask,
                                msg.bid_depth,
                                msg.ask_depth,
                            )
                        except ValueError as exc:
                            logger.warning("dropping invalid depth snapshot: %s", exc)
                            continue

                        last_depth = monotonic()
                        if not depth_accepted:
                            attempt = 0
                            depth_accepted = True
                    elif isinstance(msg, ReplyMsg):
                        if msg.ok:
                            logger.info("subscribed")
                        else:
                            error = msg.error or "subscription rejected"
                            logger.error("subscription rejected: %s", error)
                            raise FeedError(error)
                    else:
                        logger.debug("ignored unrecognised feed message")

        except (TimeoutError, OSError, WebSocketException, FeedError) as exc:
            logger.warning("feed down: %s", exc)
            builder.mark_gap()
            delay = min(
                cfg.backoff_max_s,
                cfg.backoff_base_s * 2**attempt,
            ) * (0.5 + rand() / 2)
            attempt += 1
            await sleep(delay)
