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
    assert observation.after_gap is True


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


def test_first_bar_is_after_gap_and_next_consecutive_bar_is_not() -> None:
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)

    first = builder.close_bar(1_000)
    second = builder.close_bar(2_000)

    assert first is not None
    assert first.after_gap is True
    assert second is not None
    assert second.after_gap is False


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


@pytest.mark.parametrize("quantity", [-1.0, math.inf, math.nan])
def test_on_trade_rejects_invalid_quantity(quantity: float) -> None:
    builder = BarBuilder()

    with pytest.raises(ValueError):
        builder.on_trade(quantity)


def test_trade_extras_are_recorded_and_reset() -> None:
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)
    builder.on_depth(101.0, 103.0, 6.0, 3.0)
    builder.on_trade(2.0, True)
    builder.on_trade(1.0, False)
    builder.on_trade()

    first = builder.close_bar(1_000)

    assert first is not None
    assert first.trade_count == 3
    assert builder.last_extras is not None
    assert builder.last_extras.trade_volume == 3.0
    assert builder.last_extras.sell_count == 1
    assert builder.last_extras.buy_count == 1
    assert builder.last_extras.best_bid == 101.0
    assert builder.last_extras.best_ask == 103.0

    second = builder.close_bar(2_000)

    assert second is not None
    assert second.trade_count == 0
    assert builder.last_extras is not None
    assert builder.last_extras.trade_volume == 0.0
    assert builder.last_extras.sell_count == 0
    assert builder.last_extras.buy_count == 0

    builder.mark_gap()
    assert builder.close_bar(3_000) is None
    assert builder.last_extras is None


def test_consecutive_buckets_do_not_mark_gap() -> None:
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)

    for bucket in (1_000, 2_000, 3_000):
        observation = builder.close_bar(bucket)
        assert observation is not None
        assert observation.after_gap is (bucket == 1_000)


def test_skipped_bucket_marks_only_next_bar_as_after_gap() -> None:
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)

    first = builder.close_bar(1_000)
    skipped = builder.close_bar(3_000)
    next_bar = builder.close_bar(4_000)

    assert first is not None
    assert skipped is not None
    assert next_bar is not None
    assert first.after_gap is True
    assert skipped.after_gap is True
    assert next_bar.after_gap is False


def test_repeated_and_backwards_buckets_are_ignored() -> None:
    builder = BarBuilder()
    builder.on_depth(100.0, 102.0, 5.0, 4.0)

    assert builder.close_bar(1_000) is not None
    assert builder.close_bar(1_000) is None
    assert builder.close_bar(500) is None


def test_interval_ms_must_be_positive() -> None:
    with pytest.raises(ValueError):
        BarBuilder(interval_ms=0)
