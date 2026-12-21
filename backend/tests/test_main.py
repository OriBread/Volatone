import asyncio
import logging

import pytest

from volatone.main import _log_task_failure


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
