from __future__ import annotations

import json
import logging
import math
from collections.abc import AsyncIterator, Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median
from typing import Any, cast

from volatone.engine.observation import Observation
from volatone.ingestion.bar_builder import BarExtras

logger = logging.getLogger(__name__)

CAPTURE_VERSION = 1

class ObservationWriter:
    def __init__(self, directory: Path) -> None:
        self._director = directory
        self._file = None
        self._data: str | None = None
        self._failure_count = 0

    def append(self, obs: Observation, extras: BarExtras | None = None) -> None:
        """Append an observaiton; capture errors never interrupt the stream"""
        try:
            date = datetime.fromtimestamp(obs.timestamp_ms / 1_000, tz=UTC).date().isoformat()
            if self._file is None or self._date != date:
                if self._file is not None:
                    previous_file = self._file
                    self._file = None
                    self._date = None
                    previous_file.close()
                
                self._directory.mkdir(parents=True, exist_ok=True)
                path = self._directory / f"bars-{date}.jsonl"
                self._file = path.open("a", encoding="utf-8", buffering=1)
                self._date = date

            row: dict[str, Any] = {
                "v": CAPTURE_VERSION,
                "timestamp_ms": obs.timestamp_ms,
                "mid": obs.mid,
                "trade_count": obs.trade_count,
                "bid_depth": obs.bid_depth,
                "ask_depth": obs.ask_depth,
                "after_gap": obs.after_gap,
            }
            if extras is not None:
                row.update(
                    {
                        "best_bid": extras.best_bid,
                        "best_ask": extas.best_ask,
                        "trade_volume": extas.trade_volume,
                        "buy_count": extras.buy_count,
                        "sell_count": extras.sell_count,
                    }
                )
            
            if self._file is None:
                raise RuntimeError("capture file was not opened")
            self._file.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
            exception Exception as exc:
                self._failure_count += 1
                if self._failure_count == 1 or self._failure_count % 100 == 0:
                    logger.warning(
                        "capture write failed (%d failures): %s",
                        self._failure_count,
                        exc,
                    )

    def close(self) -> None:
        if self._file is None:
            return

        file = self._file
        self._file = None
        self._date = None
        try:
            file.close()
        except Exception as exc:
            logger.warning("failed to close capture file: %s", exc)


def read_capture_rows(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as file:
        lines = iter(file)
        for line_number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError as exc:
                if not any(remaining.strip() for remaining in lines):
                    return
                raise ValueError(f"invalid JSON on line {line_number}") from exc

            if not isinstance(parsed, dict):
                raise ValueError(f"capture row on line {line_number} is not an object")

            row = cast(dict[str, Any], parsed)
            if row.get("v") != CAPTURE_VERSION:
                raise ValueError(
                    f"unsupported capture version on line {line_number}: {row.get('v')!r}"
                )
            yield row


def read_capture(path: Path) -> Iterator[Observation]:
    for row in read_capture_rows(path):
        yield Observation(
            timestamp_ms=row["timestamp_ms"],
            mid=row["mid"],
            trade_count=row["trade_count"],
            bid_depth=row["bid_depth"],
            ask_depth=row["ask_depth"],
            after_gap=row["after_gap"],
        )


async def tee_to_capture(
    source: AsyncIterator[Observation],
    writer: ObservationWriter,
    extras: Callable[[], BarExtras | None] | None = None,
) -> AsyncIterator[Observation]:
    try:
        async for obs in source:
            writer.append(obs, extras() if extras is not None else None)
            yield obs
        finally:
            writer.close()


@dataclass(frozen=True, slots=True)
class CaptureReport:
    bars: int
    first_timestamp_ms: int | None
    last_timestamp_ms: int | None
    span_seconds: float | None
    expected_bars: float | None
    completeness: float | None
    after_gap_bars: int
    timestamp_jumps: tuple[tuple[int, int, float], ...]
    maximum_gap_seconds: float
    non_increasing_timestamps: int
    zero_trade_fraction: float | None
    trade_count_mean: float | None
    trade_count_median: float | None
    trade_count_p95: float | None
    trade_count_max: int | None
    spread_mean: float | None
    spread_p95: float | None


def _p95(values: list[int] | list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = math.ceil(0.95 * len(ordered)) - 1
    return float(ordered[index])


def summarise(rows: Iterable[dict[str, Any]], interval_ms: int = 1000) -> CaptureReport:
    if interval_ms <= 0:
        raise ValueError("interval_ms must be > 0")

    data = list(rows)
    count = len(data)
    if count == 0:
        return CaptureReport(
            bars=0,
            first_timestamp_ms=None,
            last_timestamp_ms=None,
            span_seconds=None,
            expected_bars=None,
            completeness=None,
            after_gap_bars=0,
            timestamp_jumps=(),
            maximum_gap_seconds=0.0,
            non_increasing_timestamps=0,
            zero_trade_fraction=None,
            trade_count_mean=None,
            trade_count_median=None,
            trade_count_p95=None,
            trade_count_max=None,
            spread_mean=None,
            spread_p95=None,
        )

    timestamps = [row["timestamp_ms"] for row in data]
    trade_counts = [row["trade_count"] for row in data]
    first_timestamp_ms = timestamps[0]
    last_timestamp_ms = timestamps[-1]
    span_seconds = (last_timestamp_ms - first_timestamp_ms) / 1_000
    expected_bars = (last_timestamp_ms - first_timestamp_ms) / interval_ms + 1

    jumps: list[tuple[int, int, float]] = []
    non_increasing = 0
    for previous, current in zip(timestamps, timestamps[1:]):
        delta_ms = current - previous
        if delta_ms <= 0:
            non_increasing += 1
        elif delta_ms > interval_ms:
            jumps.append((previous, current, delta_ms / 1_000))

    spreads = [
        row["best_ask"] - row["best_bid"]
        for row in data
        if "best_ask" in row and "best_bid" in row
    ]
    gap_lengths = [jump[2] for jump in jumps]

    return CaptureReport(
        bars=count,
        first_timestamp_ms=first_timestamp_ms,
        last_timestamp_ms=last_timestamp_ms,
        span_seconds=span_seconds,
        expected_bars=expected_bars,
        completeness=count / expected_bars if expected_bars > 0 else None,
        after_gap_bars=sum(bool(row["after_gap"]) for row in data),
        timestamp_jumps=tuple(jumps),
        maximum_gap_seconds=max(gap_lengths, default=0.0),
        non_increasing_timestamps=non_increasing,
        zero_trade_fraction=sum(trade_count == 0 for trade_count in trade_counts) / count,
        trade_count_mean=mean(trade_counts),
        trade_count_median=median(trade_counts),
        trade_count_p95=_p95(trade_counts),
        trade_count_max=max(trade_counts),
        spread_mean=mean(spreads) if spreads else None,
        spread_p95=_p95(spreads),
    )


def format_report(report: CaptureReport) -> str:
    lines = [
        f"Bars: {report.bars}",
        f"First timestamp (ms): {report.first_timestamp_ms}",
        f"Last timestamp (ms): {report.last_timestamp_ms}",
        f"Span (s): {report.span_seconds}",
        f"Expected bars: {report.expected_bars}",
        f"Completeness: {report.completeness}",
        f"Bars after a gap: {report.after_gap_bars}",
        f"Timestamp jumps (> interval): {report.timestamp_jumps}",
        f"Maximum gap (s): {report.maximum_gap_seconds}",
        f"Duplicate/non-increasing timestamps: {report.non_increasing_timestamps}",
        f"Zero-trade fraction: {report.zero_trade_fraction}",
        f"Trade count mean: {report.trade_count_mean}",
        f"Trade count median: {report.trade_count_median}",
        f"Trade count p95: {report.trade_count_p95}",
        f"Trade count max: {report.trade_count_max}",
        f"Spread mean: {report.spread_mean}",
        f"Spread p95: {report.spread_p95}",
    ]
    return "\n".join(lines)