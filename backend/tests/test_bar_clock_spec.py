import asyncio

import pytest

from volatone.engine.observation import Observation
from volatone.ingestion.bar_builder import BarBuilder, bars


@pytest.mark.xfail(strict=True, reason="P16: bars() timer not implemented")
def test_bars_sleeps_to_boundary_and_stamps_bucket_start() -> None:
    now = 12_345
    sleeps: list[float] = []
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)

    def now_ms() -> int:
        return now

    async def fake_sleep(delay_s: float) -> None:
        nonlocal now
        sleeps.append(delay_s)
        now += round(delay_s * 1_000)

    async def first_observation() -> Observation:
        stream = bars(builder, now_ms=now_ms, sleep=fake_sleep)
        return await anext(stream)

    observation = asyncio.run(first_observation())

    assert sleeps[0] == pytest.approx(0.655)
    assert observation.timestamp_ms == 12_000
