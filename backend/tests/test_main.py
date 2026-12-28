import asyncio
import logging
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import cast

import pytest

from volatone.config import Settings
from volatone.engine.observation import Observation
from volatone.main import _log_task_failure, build_source


def test_log_task_failure_logs_exception(caplog: pytest.LogCaptureFixture) -> None:
    async def fail() -> None:
        raise RuntimeError("pipeline failed")

    async def run() -> None:
        task = asyncio.create_task(fail())
        with pytest.raises(RuntimeError, match="pipeline failed"):
            await task
        _log_task_failure(task)

    with caplog.at_level(logging.ERROR, logger="volatone.main"):
        asyncio.run(run())

    assert "pipeline crashed" in caplog.text
    assert "pipeline failed" in caplog.text


def test_log_task_failure_ignores_cancelled_task(
    caplog: pytest.LogCaptureFixture,
) -> None:
    async def wait_forever() -> None:
        await asyncio.Event().wait()

    async def run() -> None:
        task = asyncio.create_task(wait_forever())
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        _log_task_failure(task)

    with caplog.at_level(logging.ERROR, logger="volatone.main"):
        asyncio.run(run())

    assert not [record for record in caplog.records if record.name == "volatone.main"]


def test_build_source_binance_is_lazy() -> None:
    source = cast(
        AsyncGenerator[Observation, None],
        build_source(Settings(source="binance")),
    )
    asyncio.run(source.aclose())


def test_capture_wraps_source(tmp_path: Path) -> None:
    plain = build_source(Settings(source="mock"))
    captured = build_source(Settings(source="mock", capture_dir=tmp_path))
    assert captured is not plain

    async def close_sources() -> None:
        await cast(AsyncGenerator[Observation, None], plain).aclose()
        await cast(AsyncGenerator[Observation, None], captured).aclose()

    asyncio.run(close_sources())
