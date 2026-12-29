import asyncio
from collections.abc import AsyncGenerator

import pytest

from volatone.engine.observation import Observation
from volatone.ingestion import binance_source
from volatone.ingestion.bar_builder import BarBuilder
from volatone.ingestion.stream_ingest import FeedConfig


class FakeClock:
    def __init__(self) -> None:
        self.current_ms = 0

    def now_ms(self) -> int:
        return self.current_ms

    async def sleep(self, delay: float) -> None:
        self.current_ms += round(delay * 1_000)
        await asyncio.sleep(0)


def _as_generator(
    source: object,
) -> AsyncGenerator[Observation, None]:
    assert hasattr(source, "aclose")
    return source  # type: ignore[return-value]


def test_depth_then_idle_yields_observation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        builder = BarBuilder()
        clock = FakeClock()
        cancelled = asyncio.Event()

        async def fake_feed(builder: BarBuilder, cfg: FeedConfig) -> None:
            builder.on_depth(100, 102, 3, 4)
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        monkeypatch.setattr(binance_source, "run_feed", fake_feed)
        source = _as_generator(
            binance_source.binance_observations(
                builder,
                now_ms=clock.now_ms,
                sleep=clock.sleep,
            )
        )

        observation = await anext(source)
        assert observation.mid == 101
        await source.aclose()
        assert cancelled.is_set()

    asyncio.run(run())


def test_feed_failure_after_seeded_depth_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        clock = FakeClock()

        async def fake_feed(builder: BarBuilder, cfg: FeedConfig) -> None:
            builder.on_depth(100, 102, 3, 4)
            raise OSError("feed failed")

        monkeypatch.setattr(binance_source, "run_feed", fake_feed)
        source = binance_source.binance_observations(
            BarBuilder(),
            now_ms=clock.now_ms,
            sleep=clock.sleep,
        )

        with pytest.raises(RuntimeError, match="binance feed stopped") as error:
            await anext(source)

        assert isinstance(error.value.__cause__, OSError)

    asyncio.run(run())


def test_feed_failure_before_depth_raises_without_waiting_for_a_bar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        clock = FakeClock()

        async def fake_feed(builder: BarBuilder, cfg: FeedConfig) -> None:
            raise TypeError("feed failed")

        monkeypatch.setattr(binance_source, "run_feed", fake_feed)
        source = binance_source.binance_observations(
            BarBuilder(),
            now_ms=clock.now_ms,
            sleep=clock.sleep,
        )

        with pytest.raises(RuntimeError, match="binance feed stopped") as error:
            await asyncio.wait_for(anext(source), timeout=1)

        assert isinstance(error.value.__cause__, TypeError)

    asyncio.run(run())


def test_aclose_after_start_cancels_feed(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        clock = FakeClock()
        cancelled = asyncio.Event()

        async def fake_feed(builder: BarBuilder, cfg: FeedConfig) -> None:
            builder.on_depth(100, 102, 3, 4)
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        monkeypatch.setattr(binance_source, "run_feed", fake_feed)
        source = _as_generator(
            binance_source.binance_observations(
                BarBuilder(),
                now_ms=clock.now_ms,
                sleep=clock.sleep,
            )
        )

        await anext(source)
        await source.aclose()
        assert cancelled.is_set()

    asyncio.run(run())
