import asyncio
from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient

from volatone.config import Settings
from volatone.engine.observation import Observation


# Smoke test the WebSocket connection handshake and greeting message.
def test_websocket_sends_hello(client: TestClient) -> None:
    with client.websocket_connect("/ws/hello") as websocket:
        assert websocket.receive_json() == {"type": "hello"}


# Verify the WebSocket stream broadcasts live tick-and-note events.
def test_websocket_stream_sends_tick_and_note(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_source() -> AsyncIterator[Observation]:
        while True:
            yield Observation(
                timestamp_ms=1_700_000_000_000,
                mid=65_012.5,
                trade_count=1,
                bid_depth=5.0,
                ask_depth=5.0,
            )
            await asyncio.sleep(0.01)

    def fake_build_source(_settings: Settings) -> AsyncIterator[Observation]:
        return fake_source()

    monkeypatch.setattr("volatone.main.build_source", fake_build_source)

    with client.websocket_connect("/ws/stream") as websocket:
        message: dict[str, object] = websocket.receive_json()

    assert message["type"] == "tick_and_note"
    assert "timestamp_ms" in message
    assert "price" in message
    assert "note" in message
