from __future__ import annotations

import json
import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TradeMsg:
    price: float
    quantity: float
    buyer_is_maker: bool
    trade_id: int


@dataclass(frozen=True, slots=True)
class DepthMsg:
    best_bid: float
    best_ask: float
    bid_depth: float
    ask_depth: float


@dataclass(frozen=True, slots=True)
class ReplyMsg:
    request_id: str
    ok: bool
    status: int | None
    code: int | None
    error: str | None


type BinanceMessage = TradeMsg | DepthMsg | ReplyMsg


def build_subscribe(symbol: str, request_id: int = 1) -> str:
    return json.dumps(
        {
            "method": "SUBSCRIBE",
            "params": [f"{symbol}@trade", f"{symbol}@depth5@100ms"],
            "id": request_id,
        }
    )


def _unwrap(raw: dict[str, object]) -> dict[str, object]:
    data = raw.get("data")
    if isinstance(raw.get("stream"), str) and isinstance(data, dict):
        return data
    return raw


def _reply_candidate(message: dict[str, object]) -> bool:
    return (
        ("result" in message and "id" in message)
        or "status" in message
        or isinstance(message.get("error"), dict)
        or ("code" in message and "msg" in message and "e" not in message)
    )


def _parse_integer(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str, float)):
        raise ValueError("value must be an integer")
    try:
        return int(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError("value must be an integer") from exc


def _optional_int(message: dict[str, object], key: str) -> tuple[int | None, str | None]:
    value = message.get(key)
    if value is None:
        return None, None
    if isinstance(value, bool):
        return None, f"invalid {key}: {value!r}"
    try:
        return _parse_integer(value), None
    except ValueError:
        return None, f"invalid {key}: {value!r}"


def _parse_reply(message: dict[str, object]) -> ReplyMsg:
    request_id = str(message["id"]) if "id" in message else ""
    status, status_error = _optional_int(message, "status")
    code, code_error = _optional_int(message, "code")
    error_parts = [part for part in (status_error, code_error) if part is not None]

    error_value = message.get("error")
    if isinstance(error_value, dict):
        if code is None:
            code, code_error = _optional_int(error_value, "code")
            if code_error is not None:
                error_parts.append(code_error)
        error_message = error_value.get("msg", error_value.get("message"))
        if error_message is not None:
            error_parts.append(str(error_message))
        elif not error_parts:
            error_parts.append("error reply")
    elif "msg" in message and "code" in message and "e" not in message:
        error_parts.append(str(message["msg"]))

    if "result" in message and message["result"] is not None:
        error_parts.append(str(message["result"]))

    if not request_id:
        error_parts.append("reply is missing id")

    if status is not None and not 200 <= status < 300:
        error_parts.append(f"non-success status: {status}")

    error = "; ".join(error_parts) or None
    return ReplyMsg(
        request_id=request_id,
        ok=error is None,
        status=status,
        code=code,
        error=error,
    )


def _finite_number(value: object, field: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field} must be numeric")
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number


def _depth_side(
    payload: dict[str, object],
    primary_key: str,
    fallback_key: str,
) -> list[object]:
    side = payload.get(primary_key)
    if not isinstance(side, list):
        side = payload.get(fallback_key)
    if not isinstance(side, list):
        raise ValueError(f"depth message requires list-valued {primary_key}")
    return side


def _parse_depth(payload: dict[str, object]) -> DepthMsg | None:
    bids = _depth_side(payload, "bids", "b")
    asks = _depth_side(payload, "asks", "a")
    if not bids or not asks:
        return None

    parsed_sides: list[list[tuple[float, float]]] = []
    for side_name, levels in (("bids", bids), ("asks", asks)):
        parsed: list[tuple[float, float]] = []
        for level in levels:
            if not isinstance(level, list) or len(level) != 2:
                raise ValueError(f"each {side_name} level must be [price, quantity]")
            price = _finite_number(level[0], f"{side_name} price")
            quantity = _finite_number(level[1], f"{side_name} quantity")
            if price <= 0:
                raise ValueError(f"{side_name} prices must be > 0")
            if quantity < 0:
                raise ValueError(f"{side_name} quantities must be >= 0")
            parsed.append((price, quantity))
        parsed_sides.append(parsed)

    sorted_bids = sorted(parsed_sides[0], key=lambda level: level[0], reverse=True)
    sorted_asks = sorted(parsed_sides[1], key=lambda level: level[0])
    best_bids = sorted_bids[:5]
    best_asks = sorted_asks[:5]

    return DepthMsg(
        best_bid=best_bids[0][0],
        best_ask=best_asks[0][0],
        bid_depth=sum(quantity for _, quantity in best_bids),
        ask_depth=sum(quantity for _, quantity in best_asks),
    )


def _parse_trade(payload: dict[str, object]) -> TradeMsg:
    missing = {"p", "q", "t", "m"} - payload.keys()
    if missing:
        raise ValueError(f"trade message is missing fields: {sorted(missing)}")

    price = _finite_number(payload["p"], "trade price")
    quantity = _finite_number(payload["q"], "trade quantity")
    if price <= 0 or quantity <= 0:
        raise ValueError("trade price and quantity must be > 0")

    try:
        trade_id = _parse_integer(payload["t"])
    except ValueError as exc:
        raise ValueError("trade id must be an integer") from exc

    return TradeMsg(
        price=price,
        quantity=quantity,
        buyer_is_maker=bool(payload["m"]),
        trade_id=trade_id,
    )


def classify(raw: object) -> BinanceMessage | None:
    if not isinstance(raw, dict):
        return None

    payload = _unwrap(raw)

    for message in (raw, payload):
        if _reply_candidate(message):
            return _parse_reply(message)

    depth_keys = {"bids", "asks", "b", "a"}
    if depth_keys & payload.keys():
        return _parse_depth(payload)

    trade_keys = {"p", "q", "t", "m"}
    if payload.get("e") == "trade" or trade_keys & payload.keys():
        return _parse_trade(payload)

    return None
