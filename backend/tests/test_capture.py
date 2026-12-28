import asyncio
import json
import logging
from collections.abc import AsyncGenerator, AsyncIterator
from pathlib import Path
from typing import Any, cast

import pytest

from volatone.engine.observation import Observation
from volatone.ingestion.bar_builder import BarExtras
from volatone.ingestion.capture import (
    CAPTURE_VERSION,
    ObservationWriter,
    read_capture,
    read_capture_rows,
    summarise,
    tee_to_capture,
)


def observation(timestamp_ms: int, trade_count: int = 0) -> Observation:
    return Observation(
        timestamp_ms=timestamp_ms,
        mid=100.0,
        trade_count=trade_count,
        bid_depth=5.0,
        ask_depth=4.0,
    )


def capture_row(timestamp_ms: int, trade_count: int = 0) -> dict[str, Any]:
    return {
        "v": CAPTURE_VERSION,
        "timestamp_ms": timestamp_ms,
        "mid": 100.0,
        "trade_count": trade_count,
        "bid_depth": 5.0,
        "ask_depth": 4.0,
        "after_gap": False,
    }


def test_round_trip_and_optional_extras(tmp_path: Path) -> None:
    observations = [
        observation(1_704_067_200_000),
        observation(1_704_067_201_000, trade_count=2),
        observation(1_704_067_202_000),
    ]
    extras = BarExtras(
        best_bid=99.0,
        best_ask=101.0,
        trade_volume=3.0,
        buy_count=1,
        sell_count=1,
    )
    writer = ObservationWriter(tmp_path)
    writer.append(observations[0])
    writer.append(observations[1], extras)
    writer.append(observations[2])
    writer.close()

    path = tmp_path / "bars-2024-01-01.jsonl"
    assert list(read_capture(path)) == observations

    rows = list(read_capture_rows(path))
    extra_keys = {"best_bid", "best_ask", "trade_volume", "buy_count", "sell_count"}
    assert extra_keys <= rows[1].keys()
    assert extra_keys.isdisjoint(rows[0].keys())


def test_writer_rotates_files_at_utc_midnight(tmp_path: Path) -> None:
    writer = ObservationWriter(tmp_path)
    writer.append(observation(1_704_153_599_000))  # 2024-01-01 23:59:59 UTC
    writer.append(observation(1_704_153_600_000))  # 2024-01-02 00:00:00 UTC
    writer.close()

    assert sorted(path.name for path in tmp_path.glob("bars-*.jsonl")) == [
        "bars-2024-01-01.jsonl",
        "bars-2024-01-02.jsonl",
    ]


def test_reader_skips_truncated_final_line(tmp_path: Path) -> None:
    path = tmp_path / "partial.jsonl"
    path.write_text(
        json.dumps(capture_row(1_000)) + "\n" + '{"v":1,"timestamp_ms":',
        encoding="utf-8",
    )

    assert list(read_capture_rows(path)) == [capture_row(1_000)]


def test_reader_rejects_corrupt_middle_line_with_line_number(tmp_path: Path) -> None:
    path = tmp_path / "corrupt.jsonl"
    valid = json.dumps(capture_row(1_000))
    path.write_text(f"{valid}\nnot-json\n{valid}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="line 2"):
        list(read_capture_rows(path))


def test_reader_rejects_unknown_capture_version(tmp_path: Path) -> None:
    path = tmp_path / "version.jsonl"
    row = capture_row(1_000)
    row["v"] = 2
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="version"):
        list(read_capture_rows(path))


def test_append_logs_once_when_directory_cannot_be_created(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("file", encoding="utf-8")
    writer = ObservationWriter(blocker / "capture")

    with caplog.at_level(logging.WARNING, logger="volatone.ingestion.capture"):
        writer.append(observation(1_000))
        writer.append(observation(2_000))

    warnings = [
        record
        for record in caplog.records
        if record.name == "volatone.ingestion.capture" and record.levelno == logging.WARNING
    ]
    assert len(warnings) == 1
    writer.close()


def test_tee_yields_and_writes_observations(tmp_path: Path) -> None:
    observations = [observation(1_704_067_200_000), observation(1_704_067_201_000)]
    writer = ObservationWriter(tmp_path)

    async def source() -> AsyncIterator[Observation]:
        for obs in observations:
            yield obs

    async def collect() -> list[Observation]:
        return [obs async for obs in tee_to_capture(source(), writer)]

    assert asyncio.run(collect()) == observations
    assert list(read_capture(tmp_path / "bars-2024-01-01.jsonl")) == observations


def test_tee_closes_writer_when_consumer_stops_early(tmp_path: Path) -> None:
    class SpyWriter(ObservationWriter):
        def __init__(self, directory: Path) -> None:
            super().__init__(directory)
            self.close_calls = 0

        def close(self) -> None:
            self.close_calls += 1
            super().close()

    writer = SpyWriter(tmp_path)
    observations = [observation(1_704_067_200_000), observation(1_704_067_201_000)]

    async def source() -> AsyncIterator[Observation]:
        for obs in observations:
            yield obs

    async def consume_one_then_close() -> Observation:
        stream = tee_to_capture(source(), writer)
        first = await anext(stream)
        await cast(AsyncGenerator[Observation, None], stream).aclose()
        return first

    assert asyncio.run(consume_one_then_close()) == observations[0]
    assert writer.close_calls == 1
    assert list(read_capture(tmp_path / "bars-2024-01-01.jsonl")) == [observations[0]]


def test_summarise_counts_gaps_duplicates_and_zero_trade_bars() -> None:
    rows = [
        capture_row(1_000, trade_count=0),
        capture_row(2_000, trade_count=2),
        {**capture_row(7_000, trade_count=0), "after_gap": True},
        capture_row(7_000, trade_count=1),
    ]

    report = summarise(rows)

    assert report.bars == 4
    assert report.span_seconds == 6.0
    assert report.expected_bars == 7.0
    assert report.completeness == pytest.approx(4 / 7)
    assert report.after_gap_bars == 1
    assert report.timestamp_jumps == ((2_000, 7_000, 5.0),)
    assert report.maximum_gap_seconds == 5.0
    assert report.non_increasing_timestamps == 1
    assert report.zero_trade_fraction == 0.5
    assert report.trade_count_mean == 0.75
    assert report.trade_count_median == 0.5
    assert report.trade_count_p95 == 2.0
    assert report.trade_count_max == 2
