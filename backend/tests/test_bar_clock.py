import asyncio
import logging

import pytest

from tests.fakes import FakeClock
from volatone.ingestion.bar_builder import BarBuilder, bars


class _Stop(Exception):
    pass


def test_bars_sleeps_to_boundary_and_stamps_bucket_start() -> None:
    clock = FakeClock(start_ms=12_345)
    sleeps: list[float] = []
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)

    async def fake_sleep(delay_s: float) -> None:
        sleeps.append(delay_s)
        await clock.sleep(delay_s)

    async def get_first() -> object:
        stream = bars(builder, sleep=fake_sleep, now_ms=clock.now_ms)
        try:
            return await anext(stream)
        finally:
            await stream.aclose()

    observation = asyncio.run(get_first())

    assert sleeps[0] == pytest.approx(0.655)
    assert observation.timestamp_ms == 12_000


def test_bars_emits_consecutive_bucket_starts() -> None:
    clock = FakeClock(start_ms=12_345)
    sleeps: list[float] = []
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)

    async def fake_sleep(delay_s: float) -> None:
        sleeps.append(delay_s)
        await clock.sleep(delay_s)

    async def get_observations() -> list[object]:
        stream = bars(builder, sleep=fake_sleep, now_ms=clock.now_ms)
        try:
            return [await anext(stream) for _ in range(3)]
        finally:
            await stream.aclose()

    observations = asyncio.run(get_observations())

    assert [observation.timestamp_ms for observation in observations] == [
        12_000,
        13_000,
        14_000,
    ]
    assert sleeps[1:] == pytest.approx([1.0, 1.0])


def test_bars_keeps_sleeping_without_depth() -> None:
    clock = FakeClock(start_ms=12_345)
    sleeps: list[float] = []

    async def fake_sleep(delay_s: float) -> None:
        sleeps.append(delay_s)
        await clock.sleep(delay_s)
        if len(sleeps) == 3:
            raise _Stop

    async def consume() -> None:
        stream = bars(BarBuilder(), sleep=fake_sleep, now_ms=clock.now_ms)
        try:
            with pytest.raises(_Stop):
                await anext(stream)
        finally:
            await stream.aclose()

    asyncio.run(consume())

    assert len(sleeps) == 3


def test_trades_during_sleep_are_counted_in_the_current_bar() -> None:
    clock = FakeClock(start_ms=12_345)
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)
    sleep_count = 0

    async def fake_sleep(delay_s: float) -> None:
        nonlocal sleep_count
        sleep_count += 1
        await clock.sleep(delay_s)
        if sleep_count == 1:
            for _ in range(3):
                builder.on_trade()

    async def get_observations() -> list[object]:
        stream = bars(builder, sleep=fake_sleep, now_ms=clock.now_ms)
        try:
            return [await anext(stream) for _ in range(2)]
        finally:
            await stream.aclose()

    first, second = asyncio.run(get_observations())

    assert first.trade_count == 3
    assert second.trade_count == 0


def test_late_wake_warns_and_next_observation_marks_gap(
    caplog: pytest.LogCaptureFixture,
) -> None:
    clock = FakeClock(start_ms=12_345)
    builder = BarBuilder(interval_ms=1_000)
    builder.on_depth(100.0, 102.0, 5.0, 4.0)
    sleep_count = 0

    async def fake_sleep(delay_s: float) -> None:
        nonlocal sleep_count
        sleep_count += 1
        await clock.sleep(delay_s)
        if sleep_count == 1:
            clock.elapsed_ms += 2_500

    async def get_observations() -> list[object]:
        stream = bars(builder, sleep=fake_sleep, now_ms=clock.now_ms)
        try:
            return [await anext(stream) for _ in range(2)]
        finally:
            await stream.aclose()

    with caplog.at_level(logging.WARNING, logger="volatone.ingestion.bar_builder"):
        _, second = asyncio.run(get_observations())

    assert "bar timer woke 2500 ms late" in caplog.text
    assert second.after_gap is True


def test_bars_rejects_interval_that_rounds_below_one_millisecond() -> None:
    async def get_first() -> object:
        return await anext(bars(BarBuilder(), interval_s=0))

    with pytest.raises(ValueError):
        asyncio.run(get_first())
