import asyncio
import json
import logging
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

import pytest
from websockets.exceptions import ConnectionClosedError

from volatone.ingestion.bar_builder import BarBuilder
from volatone.ingestion.binance_parse import build_subscribe
from volatone.ingestion.stream_ingest import FeedConfig, WebSocketLike, run_feed


class _Stop(Exception):
    pass


class FakeSocket:
    def __init__(self, *events: str | bytes | BaseException) -> None:
        self._events: asyncio.Queue[str | bytes | BaseException] = asyncio.Queue()
        for event in events:
            self._events.put_nowait(event)
        self.sent: list[str] = []
        self.recv_started = asyncio.Event()

    async def send(self, message: str) -> None:
        self.sent.append(message)

    async def recv(self) -> str | bytes:
        self.recv_started.set()
        event = await self._events.get()
        if isinstance(event, BaseException):
            raise event
        return event


class FakeConnect:
    def __init__(self, *items: FakeSocket | BaseException) -> None:
        self._items = deque(items)
        self.urls: list[str] = []
        self.sockets: list[FakeSocket] = []

    def __call__(self, url: str) -> AbstractAsyncContextManager[WebSocketLike]:
        @asynccontextmanager
        async def session() -> AsyncIterator[WebSocketLike]:
            self.urls.append(url)
            item = self._items.popleft()
            if isinstance(item, BaseException):
                raise item
            self.sockets.append(item)
            yield item

        return session()


def _ack() -> str:
    return json.dumps({"result": None, "id": 1})


def _depth(best_bid: float, best_ask: float) -> str:
    return json.dumps(
        {
            "stream": "btcusdt@depth5@100ms",
            "data": {
                "lastUpdateId": 1,
                "bids": [[str(best_bid - index), "1"] for index in range(5)],
                "asks": [[str(best_ask + index), "1"] for index in range(5)],
            },
        }
    )


def _trade(trade_id: int) -> str:
    return json.dumps(
        {
            "stream": "btcusdt@trade",
            "data": {
                "e": "trade",
                "E": 1,
                "s": "BTCUSDT",
                "t": trade_id,
                "p": "101",
                "q": "0.5",
                "T": 1,
                "m": False,
                "M": True,
            },
        }
    )


def _closed() -> ConnectionClosedError:
    return ConnectionClosedError(None, None, None)


def _stop_after(
    delays: list[float],
    count: int,
) -> Callable[[float], Awaitable[None]]:
    async def sleep(delay: float) -> None:
        delays.append(delay)
        if len(delays) >= count:
            raise _Stop

    return sleep


def test_happy_path_aggregates_trades_and_uses_latest_depth() -> None:
    async def run() -> None:
        builder = BarBuilder()
        socket = FakeSocket(
            _ack(),
            _depth(100, 102),
            _trade(1),
            _trade(2),
            _trade(3),
            _depth(104, 106),
            _Stop(),
        )
        connect = FakeConnect(socket)

        with pytest.raises(_Stop):
            await run_feed(
                builder,
                connect=connect,
                rand=lambda: 1.0,
            )

        observation = builder.close_bar(1_000)
        assert observation is not None
        assert observation.trade_count == 3
        assert observation.mid == 105
        assert socket.sent == [build_subscribe("btcusdt")]

    asyncio.run(run())


def test_server_close_marks_gap_and_reconnects() -> None:
    async def run() -> None:
        builder = BarBuilder()
        first = FakeSocket(_ack(), _depth(100, 102), _closed())
        second = FakeSocket(_ack(), _depth(102, 104), _Stop())
        connect = FakeConnect(first, second)
        delays: list[float] = []

        async def sleep(delay: float) -> None:
            delays.append(delay)
            assert builder.close_bar(1_000) is None

        with pytest.raises(_Stop):
            await run_feed(
                builder,
                connect=connect,
                sleep=sleep,
                rand=lambda: 1.0,
            )

        recovered = builder.close_bar(2_000)
        assert recovered is not None
        assert recovered.after_gap is True
        assert len(connect.sockets) == 2
        assert all(socket.sent == [build_subscribe("btcusdt")] for socket in connect.sockets)
        assert delays == [0.5]

    asyncio.run(run())


def test_depth_stall_while_trades_continue_marks_gap_and_reconnects() -> None:
    async def run() -> None:
        builder = BarBuilder()
        builder.on_depth(100, 102, 3, 4)
        assert builder.close_bar(1_000) is not None
        builder.on_depth(100, 102, 3, 4)

        elapsed = 0.0

        def monotonic() -> float:
            nonlocal elapsed
            elapsed += 1.0
            return elapsed

        delays: list[float] = []
        first = FakeSocket(
            _ack(),
            *(_trade(index) for index in range(5)),
        )
        second = FakeSocket(
            _ack(),
            *(_trade(index) for index in range(5)),
        )
        connect = FakeConnect(first, second)

        async def sleep(delay: float) -> None:
            delays.append(delay)
            if len(delays) == 1:
                assert builder.close_bar(2_000) is None
            if len(delays) == 2:
                raise _Stop

        with pytest.raises(_Stop):
            await run_feed(
                builder,
                FeedConfig(depth_stale_timeout_s=5.0),
                connect=connect,
                sleep=sleep,
                rand=lambda: 1.0,
                monotonic=monotonic,
            )

        assert len(connect.sockets) == 2
        assert delays == [0.5, 1.0]

    asyncio.run(run())


def test_interleaved_depth_and_trades_do_not_reconnect() -> None:
    async def run() -> None:
        elapsed = 0.0

        def monotonic() -> float:
            nonlocal elapsed
            elapsed += 1.0
            return elapsed

        socket = FakeSocket(
            _ack(),
            _depth(100, 102),
            _trade(1),
            _depth(102, 104),
            _trade(2),
            _depth(104, 106),
            _Stop(),
        )
        connect = FakeConnect(socket)

        with pytest.raises(_Stop):
            await run_feed(
                BarBuilder(),
                connect=connect,
                monotonic=monotonic,
                rand=lambda: 1.0,
            )

        assert len(connect.sockets) == 1

    asyncio.run(run())


def test_timeout_uses_configured_deadline_and_reconnects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        timeouts: list[float] = []
        delays: list[float] = []

        async def immediate_wait_for(
            awaitable: Awaitable[str | bytes],
            timeout: float,
        ) -> str | bytes:
            timeouts.append(timeout)
            return await awaitable

        monkeypatch.setattr(asyncio, "wait_for", immediate_wait_for)

        connect = FakeConnect(FakeSocket(TimeoutError()), FakeSocket(_Stop()))
        with pytest.raises(_Stop):
            await run_feed(
                BarBuilder(),
                FeedConfig(stale_timeout_s=0.05),
                connect=connect,
                sleep=_stop_after(delays, 2),
                rand=lambda: 1.0,
            )

        assert timeouts == [0.05, 0.05]
        assert delays == [0.5]
        assert len(connect.sockets) == 2

    asyncio.run(run())


def test_invalid_json_and_unknown_messages_are_skipped() -> None:
    async def run() -> None:
        builder = BarBuilder()
        socket = FakeSocket("not json", json.dumps({"unknown": True}), _depth(100, 102), _Stop())

        with pytest.raises(_Stop):
            await run_feed(
                builder,
                connect=FakeConnect(socket),
                rand=lambda: 1.0,
            )

        observation = builder.close_bar(1_000)
        assert observation is not None
        assert observation.mid == 101

    asyncio.run(run())


def test_rejected_reply_logs_and_enters_backoff(caplog: pytest.LogCaptureFixture) -> None:
    async def run() -> None:
        delays: list[float] = []
        socket = FakeSocket(json.dumps({"id": 1, "status": 429}))

        with pytest.raises(_Stop):
            await run_feed(
                BarBuilder(),
                connect=FakeConnect(socket),
                sleep=_stop_after(delays, 1),
                rand=lambda: 1.0,
            )

        assert delays == [0.5]

    with caplog.at_level(logging.WARNING):
        asyncio.run(run())

    assert "subscription rejected" in caplog.text
    assert "429" in caplog.text


def test_crossed_book_is_logged_and_dropped(caplog: pytest.LogCaptureFixture) -> None:
    async def run() -> None:
        builder = BarBuilder()
        socket = FakeSocket(_depth(101, 100), _depth(100, 102), _Stop())

        with pytest.raises(_Stop):
            await run_feed(
                builder,
                connect=FakeConnect(socket),
                rand=lambda: 1.0,
            )

        observation = builder.close_bar(1_000)
        assert observation is not None
        assert observation.mid == 101

    with caplog.at_level(logging.WARNING):
        asyncio.run(run())

    assert "dropping invalid depth snapshot" in caplog.text


def test_backoff_caps_and_resets_only_after_accepted_depth() -> None:
    async def run() -> None:
        delays: list[float] = []
        connect = FakeConnect(
            OSError("connect failed"),
            OSError("connect failed"),
            OSError("connect failed"),
            FakeSocket(_ack(), _closed()),
            FakeSocket(_ack(), _depth(100, 102), _closed()),
        )

        with pytest.raises(_Stop):
            await run_feed(
                BarBuilder(),
                FeedConfig(backoff_max_s=3.0),
                connect=connect,
                sleep=_stop_after(delays, 5),
                rand=lambda: 1.0,
            )

        assert delays == [0.5, 1.0, 2.0, 3.0, 0.5]

    asyncio.run(run())


def test_cancellation_propagates() -> None:
    async def run() -> None:
        socket = FakeSocket()
        task = asyncio.create_task(
            run_feed(BarBuilder(), connect=FakeConnect(socket)),
        )

        await socket.recv_started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
