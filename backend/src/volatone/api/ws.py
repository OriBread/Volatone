"""WebSocket endpoint that will stream note events to the browser."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from .ws_manager import manager

router = APIRouter(tags=["websocket"])


# --- Ping ---


@router.websocket("/hello")
async def hello_stream(websocket: WebSocket) -> None:
    """Accept a client and say hello. Ping test"""
    await websocket.accept()
    await websocket.send_json({"type": "hello"})
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass


# --- Note Streaming ---


@router.websocket("/stream")
async def websocket_stream(websocket: WebSocket) -> None:
    """Accepts a client and keeps the connection alive. Data is pushed by the background task"""
    await manager.connect(websocket)
    try:
        # Just wait for the client to disconnect or send a command (e.g., "pause")
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)
