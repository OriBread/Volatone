import argparse
import asyncio
import json
import logging
import math
import re
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Literal

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

type Bucket = Literal["trade", "depth", "reply", "other"]
type Frame = tuple[int, object]

DEFAULT_URL = "wss://stream.binance.com:9443/stream"


class HeartbeatHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.counts: Counter[str] = Counter()

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage().upper()
        for heartbeat in ("PING", "PONG"):
            if re.search(rf"\b{heartbeat}\b", message):
                self.counts[heartbeat] += 1


def positive_seconds(value: str) -> float:
    seconds = float(value)
    if seconds <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return seconds


def nonnegative_int(value: str) -> int:
    count = int(value)
    if count < 0:
        raise argparse.ArgumentTypeError("must not be negative")
    return count


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Capture Binance Spot WebSocket messages.")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--symbol", default="btcusdt")
    parser.add_argument("--seconds", type=positive_seconds, default=300)
    parser.add_argument("--out", type=Path, default=Path("tests/fixtures/binance"))
    parser.add_argument("--keep", type=nonnegative_int, default=25)
    parser.add_argument("--subscribe-json")
    return parser.parse_args()


def payload_dict(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None

    data = value.get("data")
    if isinstance(data, dict):
        return data

    return value


def extract_book_sides(payload: dict[str, object]) -> tuple[list[object], list[object]] | None:
    for bid_key, ask_key in (("bids", "asks"), ("b", "a")):
        bids = payload.get(bid_key)
        asks = payload.get(ask_key)
        if isinstance(bids, list) and isinstance(asks, list):
            return bids, asks
    return None


def is_reply(value: object, payload: dict[str, object] | None) -> bool:
    for candidate in (value, payload):
        if not isinstance(candidate, dict):
            continue
        if "status" in candidate:
            return True
        if "result" in candidate and "id" in candidate:
            return True
        if "code" in candidate and "msg" in candidate and "e" not in candidate:
            return True
    return False


def classify(value: object) -> Bucket:
    if not isinstance(value, dict):
        return "other"

    payload = payload_dict(value)
    if is_reply(value, payload):
        return "reply"
    if payload is None:
        return "other"
    if extract_book_sides(payload) is not None:
        return "depth"
    if all(key in payload for key in ("p", "q", "t")):
        return "trade"
    return "other"


def numeric_value(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value)
        except ValueError:
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def value_kind(value: object) -> str:
    if isinstance(value, str):
        return "string"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return "numeric"
    return "other"


def level_pair(level: object) -> tuple[object, object] | None:
    if isinstance(level, dict) and "price" in level and "qty" in level:
        return level["price"], level["qty"]
    if isinstance(level, (list, tuple)) and len(level) >= 2:
        return level[0], level[1]
    return None


def nested_values(value: object, key_name: str) -> list[object]:
    found: list[object] = []
    if isinstance(value, dict):
        for key, child in value.items():
            if key == key_name:
                found.append(child)
            found.extend(nested_values(child, key_name))
    elif isinstance(value, list):
        for child in value:
            found.extend(nested_values(child, key_name))
    return found


def timestamp_keys(value: object) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            if re.search(r"time|timestamp|^e$|^E$|^T$", key):
                found.add(key)
            found.update(timestamp_keys(child))
    elif isinstance(value, list):
        for child in value:
            found.update(timestamp_keys(child))
    return found


def median_text(values: list[float]) -> str:
    return f"{statistics.median(values):.3f}" if values else "n/a"


def max_text(values: list[float]) -> str:
    return f"{max(values):.3f}" if values else "n/a"


def bucket_report(
    name: Bucket,
    frames: list[Frame],
    count: int,
    elapsed_s: float,
) -> list[str]:
    gaps = [float(frames[index][0] - frames[index - 1][0]) for index in range(1, len(frames))]
    container_counts: Counter[str] = Counter()
    key_sets: Counter[str] = Counter()

    for _, value in frames:
        if isinstance(value, dict):
            container_counts["dict"] += 1
            key_sets[json.dumps(sorted(value.keys()), ensure_ascii=False)] += 1
        elif isinstance(value, list):
            container_counts["list"] += 1
        else:
            container_counts["other"] += 1

    rate = count / elapsed_s if elapsed_s > 0 else 0.0
    return [
        f"[{name}]",
        f"count: {count}",
        f"messages/sec: {rate:.3f}",
        f"median inter-arrival gap (ms): {median_text(gaps)}",
        f"max inter-arrival gap (ms): {max_text(gaps)}",
        f"top-level container types: {dict(container_counts)}",
        f"top-level key sets: {dict(key_sets)}",
    ]


def depth_report(frames: list[Frame]) -> list[str]:
    price_kinds: Counter[str] = Counter()
    qty_kinds: Counter[str] = Counter()
    bid_counts: list[int] = []
    ask_counts: list[int] = []
    bid_order_checks = 0
    bid_order_ok = 0
    ask_order_checks = 0
    ask_order_ok = 0
    empty_sides = 0
    crossed_books = 0
    comparable_books = 0
    seen_timestamp_keys: set[str] = set()
    update_ids: list[float | None] = []

    for _, value in frames:
        payload = payload_dict(value)
        if payload is None:
            continue

        sides = extract_book_sides(payload)
        if sides is None:
            continue
        bids, asks = sides

        bid_counts.append(len(bids))
        ask_counts.append(len(asks))
        if not bids or not asks:
            empty_sides += 1

        bid_prices: list[float] = []
        ask_prices: list[float] = []
        for side, prices in ((bids, bid_prices), (asks, ask_prices)):
            for level in side:
                pair = level_pair(level)
                if pair is None:
                    continue
                price, quantity = pair
                price_kinds[value_kind(price)] += 1
                qty_kinds[value_kind(quantity)] += 1
                number = numeric_value(price)
                if number is not None:
                    prices.append(number)

        if len(bid_prices) == len(bids) and len(bid_prices) > 1:
            bid_order_checks += 1
            if all(left >= right for left, right in zip(bid_prices, bid_prices[1:], strict=False)):
                bid_order_ok += 1
        if len(ask_prices) == len(asks) and len(ask_prices) > 1:
            ask_order_checks += 1
            if all(left <= right for left, right in zip(ask_prices, ask_prices[1:], strict=False)):
                ask_order_ok += 1
        if bid_prices and ask_prices:
            comparable_books += 1
            if max(bid_prices) >= min(ask_prices):
                crossed_books += 1

        seen_timestamp_keys.update(timestamp_keys(value))
        for key in ("lastUpdateId", "u"):
            for update_id in nested_values(value, key):
                update_ids.append(numeric_value(update_id))

    valid_ids = [item for item in update_ids if item is not None]
    if not update_ids:
        monotonic = "not present"
    elif len(valid_ids) != len(update_ids):
        monotonic = "unknown (non-numeric value present)"
    elif len(valid_ids) < 2:
        monotonic = "insufficient values"
    else:
        monotonic = (
            "yes" if all(a <= b for a, b in zip(valid_ids, valid_ids[1:], strict=False)) else "no"
        )

    return [
        "[depth diagnostics]",
        f"snapshot count: {len(bid_counts)}",
        f"level counts per side (bids): {sorted(set(bid_counts))}",
        f"level counts per side (asks): {sorted(set(ask_counts))}",
        f"price value types: {dict(price_kinds)}",
        f"qty value types: {dict(qty_kinds)}",
        f"bids descending: {bid_order_ok}/{bid_order_checks} checked snapshots",
        f"asks ascending: {ask_order_ok}/{ask_order_checks} checked snapshots",
        f"timestamp-like keys: {sorted(seen_timestamp_keys)}",
        f"empty-side snapshots: {empty_sides}",
        f"crossed books: {crossed_books}/{comparable_books} comparable snapshots",
        f"updateId monotonic: {monotonic}",
    ]


def trade_report(
    frames: list[Frame],
    elapsed_s: float,
    capture_start_ms: int,
) -> list[str]:
    price_kinds: Counter[str] = Counter()
    qty_kinds: Counter[str] = Counter()
    latencies: list[float] = []
    per_second = [0] * max(1, math.ceil(elapsed_s))

    for local_ms, value in frames:
        payload = payload_dict(value)
        if payload is None:
            continue

        if "p" in payload:
            price_kinds[value_kind(payload["p"])] += 1
        if "q" in payload:
            qty_kinds[value_kind(payload["q"])] += 1

        event_time = numeric_value(payload.get("E"))
        if event_time is not None:
            # Binance Spot defaults E to epoch milliseconds (use / 1e6 only if microseconds).
            event_ms = event_time / 1_000 if event_time > 1e14 else event_time
            latencies.append(local_ms - event_ms)

        second = int((local_ms - capture_start_ms) / 1_000)
        second = min(max(second, 0), len(per_second) - 1)
        per_second[second] += 1

    ordered_rates = sorted(float(item) for item in per_second)
    p95_index = max(0, math.ceil(0.95 * len(ordered_rates)) - 1)
    zero_fraction = sum(item == 0 for item in per_second) / len(per_second)

    return [
        "[trade diagnostics]",
        f"p value types: {dict(price_kinds)}",
        f"q value types: {dict(qty_kinds)}",
        f"local_ms - E median (ms): {median_text(latencies)}",
        f"local_ms - E max (ms): {max_text(latencies)}",
        f"trades/sec mean: {statistics.fmean(per_second):.3f}",
        f"trades/sec median: {statistics.median(per_second):.3f}",
        f"trades/sec p95: {ordered_rates[p95_index]:.3f}",
        f"zero-trade second fraction: {zero_fraction:.3f}",
    ]


def check_reply_error(parsed: object) -> str | None:
    if not isinstance(parsed, dict):
        return None
    payload = payload_dict(parsed)
    for candidate in (parsed, payload):
        if not isinstance(candidate, dict):
            continue
        if "status" in candidate and candidate["status"] not in (200, "200"):
            return f"non-200 status: {candidate['status']!r}"
        if "code" in candidate and "msg" in candidate and "e" not in candidate:
            return f"error code={candidate['code']!r} msg={candidate['msg']!r}"
    return None


def write_outputs(
    out: Path,
    frames: dict[Bucket, list[Frame]],
    counts: Counter[Bucket],
    raw_sample: list[tuple[int, str]],
    elapsed_s: float,
    capture_start_ms: int,
    termination: str,
    heartbeat_counts: Counter[str],
    keep: int,
) -> str:
    out.mkdir(parents=True, exist_ok=True)

    filenames: dict[Bucket, str] = {
        "trade": "trade.json",
        "depth": "depth.json",
        "reply": "reply.json",
        "other": "other.json",
    }
    for bucket, filename in filenames.items():
        values = [value for _, value in frames[bucket][:keep]]
        (out / filename).write_text(
            json.dumps(values, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    with (out / "raw_sample.jsonl").open("w", encoding="utf-8") as raw_file:
        for local_ms, raw_text in raw_sample:
            raw_file.write(
                json.dumps({"local_ms": local_ms, "raw_text": raw_text}, ensure_ascii=False) + "\n"
            )

    report = [
        "S0 Binance capture report",
        f"elapsed seconds: {elapsed_s:.3f}",
        f"termination reason: {termination}",
        f"heartbeat PING records: {heartbeat_counts['PING']}",
        f"heartbeat PONG records: {heartbeat_counts['PONG']}",
    ]
    for bucket in ("trade", "depth", "reply", "other"):
        report.extend(bucket_report(bucket, frames[bucket], counts[bucket], elapsed_s))
    report.extend(depth_report(frames["depth"]))
    report.extend(trade_report(frames["trade"], elapsed_s, capture_start_ms))

    report_text = "\n".join(report) + "\n"
    (out / "s0_report.txt").write_text(report_text, encoding="utf-8")
    print(report_text, end="")
    return report_text


async def capture(args: argparse.Namespace) -> int:
    symbol = args.symbol.lower()
    subscribe = args.subscribe_json
    if subscribe is None:
        subscribe = json.dumps(
            {
                "method": "SUBSCRIBE",
                "params": [f"{symbol}@trade", f"{symbol}@depth5@100ms"],
                "id": 1,
            }
        )

    frames: dict[Bucket, list[Frame]] = {
        "trade": [],
        "depth": [],
        "reply": [],
        "other": [],
    }
    counts: Counter[Bucket] = Counter()
    raw_sample: list[tuple[int, str]] = []
    status_failure = False
    termination = "requested duration elapsed"
    capture_start_ms = time.time_ns() // 1_000_000
    elapsed_s = 0.0

    client_logger = logging.getLogger("websockets.client")
    previous_level = client_logger.level
    heartbeat_handler = HeartbeatHandler()
    client_logger.setLevel(logging.DEBUG)
    client_logger.addHandler(heartbeat_handler)

    try:
        async with connect(args.url) as websocket:
            await websocket.send(subscribe)
            capture_start_ms = time.time_ns() // 1_000_000
            started = time.monotonic()

            while True:
                remaining = args.seconds - (time.monotonic() - started)
                if remaining <= 0:
                    break

                try:
                    message = await asyncio.wait_for(
                        websocket.recv(),
                        timeout=min(30.0, remaining),
                    )
                except TimeoutError:
                    continue
                except ConnectionClosed as exc:
                    termination = f"connection closed: code={exc.code}, reason={exc.reason!r}"
                    break

                local_ms = time.time_ns() // 1_000_000
                raw_text = message if isinstance(message, str) else message.decode("utf-8")
                try:
                    parsed: object = json.loads(raw_text)
                except json.JSONDecodeError:
                    parsed = raw_text

                bucket = classify(parsed)
                frames[bucket].append((local_ms, parsed))
                counts[bucket] += 1
                if len(raw_sample) < 200:
                    raw_sample.append((local_ms, raw_text))

                if bucket not in ("trade", "depth"):
                    print(raw_text, flush=True)

                reply_error = check_reply_error(parsed)
                if reply_error is not None:
                    print(f"REPLY ERROR: {reply_error}", file=sys.stderr, flush=True)
                    print(raw_text, file=sys.stderr, flush=True)
                    status_failure = True
                    termination = reply_error
                    break

            elapsed_s = time.monotonic() - started
    finally:
        client_logger.removeHandler(heartbeat_handler)
        client_logger.setLevel(previous_level)

    write_outputs(
        args.out,
        frames,
        counts,
        raw_sample,
        elapsed_s,
        capture_start_ms,
        termination,
        heartbeat_handler.counts,
        args.keep,
    )
    return 2 if status_failure else 0


def main() -> int:
    return asyncio.run(capture(parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
