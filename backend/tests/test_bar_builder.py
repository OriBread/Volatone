import math

import pytest

from volatone.ingestion.bar_builder import BarBuilder


def test_close_bar_without_depth_returns_none_and_resets_trades() -> None:
    builder = BarBuilder()
    builder.on_trade()

    assert builder.close_bar(1_000) is None

    builder.on_depth(100.0, 102.0, 5.0, 4.0)
    observation = builder.close_bar(2_000)

    assert observation is not None
    assert observation.trade_count == 0


def test_close_bar_emits_snapshot_and_trade_count() -> None:
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)
    for _ in range(3):
        builder.on_trade()

    observation = builder.close_bar(1_000)

    assert observation is not None
    assert observation.mid == 101.0
    assert observation.trade_count == 3
    assert observation.bid_depth == 5.0
    assert observation.ask_depth == 4.0
    assert observation.timestamp_ms == 1_000
    assert observation.after_gap is False


def test_close_resets_trades_and_carries_depth_forward() -> None:
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)
    builder.on_trade()

    first = builder.close_bar(1_000)
    second = builder.close_bar(2_000)

    assert first is not None
    assert second is not None
    assert second.trade_count == 0
    assert second.mid == first.mid
    assert second.bid_depth == first.bid_depth
    assert second.ask_depth == first.ask_depth


def test_gap_requires_new_depth_and_marks_only_first_emitted_bar() -> None:
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)
    builder.on_trade()

    builder.mark_gap()
    assert builder.close_bar(1_000) is None

    builder.on_depth(102.0, 104.0, 6.0, 3.0)
    after_gap = builder.close_bar(2_000)
    next_bar = builder.close_bar(3_000)

    assert after_gap is not None
    assert after_gap.after_gap is True
    assert after_gap.trade_count == 0
    assert next_bar is not None
    assert next_bar.after_gap is False


@pytest.mark.parametrize(
    ("best_bid", "best_ask", "bid_depth", "ask_depth"),
    [
        (101.0, 100.0, 1.0, 1.0),
        (math.nan, 102.0, 1.0, 1.0),
        (100.0, 102.0, -1.0, 1.0),
        (0.0, 102.0, 1.0, 1.0),
    ],
)
def test_on_depth_rejects_invalid_book(
    best_bid: float,
    best_ask: float,
    bid_depth: float,
    ask_depth: float,
) -> None:
    builder = BarBuilder()

    with pytest.raises(ValueError):
        builder.on_depth(best_bid, best_ask, bid_depth, ask_depth)
