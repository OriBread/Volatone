import json
from pathlib import Path

import pytest

from volatone.ingestion.binance_parse import (
    DepthMsg,
    ReplyMsg,
    TradeMsg,
    build_subscribe,
    classify,
)

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "binance"


def load_fixture(name: str) -> list[object]:
    if not FIXTURE_DIR.is_dir():
        pytest.fail(f"Missing Binance fixtures at {FIXTURE_DIR}; run S0 first")
    path = FIXTURE_DIR / name
    if not path.is_file():
        pytest.fail(f"Missing Binance fixture {path}; run S0 first")
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, list)
    return data


def test_trade_fixtures_parse() -> None:
    for raw in load_fixture("trade.json"):
        message = classify(raw)
        assert isinstance(message, TradeMsg)
        assert message.price > 0
        assert message.quantity > 0


def test_depth_fixtures_parse() -> None:
    for raw in load_fixture("depth.json"):
        message = classify(raw)
        assert isinstance(message, DepthMsg)
        assert message.best_bid <= message.best_ask
        assert message.bid_depth >= 0
        assert message.ask_depth >= 0


def test_reply_fixtures_parse() -> None:
    for raw in load_fixture("reply.json"):
        message = classify(raw)
        assert isinstance(message, ReplyMsg)
        assert isinstance(message.request_id, str)
        assert message.ok is True


@pytest.mark.parametrize(
    ("bids", "asks"),
    [
        ([], [["11", "1"]]),
        ([["10", "1"]], []),
    ],
)
def test_empty_depth_side_returns_none(
    bids: list[object],
    asks: list[object],
) -> None:
    assert classify({"bids": bids, "asks": asks}) is None


def test_unsorted_depth_levels_are_sorted_numerically() -> None:
    message = classify(
        {
            "bids": [["9", "1"], ["10", "1"]],
            "asks": [["12", "1"], ["11", "1"]],
        }
    )

    assert isinstance(message, DepthMsg)
    assert message.best_bid == 10
    assert message.best_ask == 11


def test_depth_only_sums_best_five_levels() -> None:
    message = classify(
        {
            "bids": [[str(price), str(price)] for price in range(4, 11)],
            "asks": [[str(price), str(price)] for price in range(11, 18)],
        }
    )

    assert isinstance(message, DepthMsg)
    assert message.bid_depth == sum(range(6, 11))
    assert message.ask_depth == sum(range(11, 16))


@pytest.mark.parametrize(
    ("price", "quantity"),
    [
        ("not-a-number", "1"),
        ("nan", "1"),
        ("0", "1"),
        ("10", "-1"),
        ("10", "inf"),
    ],
)
def test_invalid_depth_values_raise_value_error(price: str, quantity: str) -> None:
    with pytest.raises(ValueError):
        classify(
            {
                "bids": [[price, quantity]],
                "asks": [["11", "1"]],
            }
        )


@pytest.mark.parametrize("raw", [{}, [], "x", None])
def test_unknown_and_non_dict_values_are_ignored(raw: object) -> None:
    assert classify(raw) is None


@pytest.mark.parametrize("wrapped", [False, True])
def test_trade_event_is_parsed_with_or_without_envelope(wrapped: bool) -> None:
    trade: dict[str, object] = {
        "e": "trade",
        "p": "10.5",
        "q": "2",
        "t": 7,
        "m": False,
    }
    raw: object = (
        {"stream": "btcusdt@trade", "data": trade}
        if wrapped
        else trade
    )

    message = classify(raw)

    assert isinstance(message, TradeMsg)
    assert message.price == 10.5
    assert message.quantity == 2
    assert message.trade_id == 7


def test_build_subscribe_uses_expected_streams() -> None:
    message = json.loads(build_subscribe("btcusdt"))

    assert message["method"] == "SUBSCRIBE"
    assert "id" in message
    assert "btcusdt@trade" in message["params"]
    assert "btcusdt@depth5@100ms" in message["params"]