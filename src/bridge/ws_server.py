"""WebSocket server for real-time Jellyfish events and agent messaging.

Provides:
- `/events` - SSE/WebSocket stream of jellyfish events
- `/ws` - WebSocket endpoint for full duplex communication
- Event broadcasting for connected clients

Usage:
    jelly ws [--port PORT] [--host HOST]

Clients can subscribe via WebSocket to receive:
- Agent activity events (from MCP react events)
- State changes
- Confidence updates
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from src.bridge.mcp_server import (
    _STATE,
    _state_lock,
    add_event,
    compute_agent_confidence,
    get_events,
)


@dataclass
class ClientConnection:
    """Represents a connected WebSocket client."""

    websocket: Any
    client_id: str = ""
    connected_at: float = 0.0
    subscribe_to_events: bool = True
    ping_task: Any = field(default=None, repr=False)


class WebSocketServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 8765):
        self.host = host
        self.port = port
        self.connections: dict[int, ClientConnection] = {}
        self._next_id = 1
        self._lock = threading.Lock()
        self._running = False
        self._ws_path = "/ws"
        self._events_path = "/events"

    def _get_connection_id(self) -> int:
        with self._lock:
            cid = self._next_id
            self._next_id += 1
            return cid

    async def register(self, websocket: Any, client_id: str = "") -> ClientConnection:
        conn_id = self._get_connection_id()
        now = time.time()
        conn = ClientConnection(
            websocket=websocket,
            client_id=client_id or f"client_{conn_id}",
            connected_at=now,
        )
        with self._lock:
            self.connections[conn_id] = conn
        print(f"[WS] Client connected: {conn.client_id} (id={conn_id})", file=sys.stderr)
        return conn

    async def unregister(self, conn: ClientConnection) -> None:
        with self._lock:
            to_remove = [k for k, v in self.connections.items() if v is conn]
            for k in to_remove:
                del self.connections[k]
        print(f"[WS] Client disconnected: {conn.client_id}", file=sys.stderr)

    async def broadcast(self, message: dict[str, Any]) -> None:
        data = json.dumps(message)
        with self._lock:
            dead_keys = []
            for cid, conn in self.connections.items():
                try:
                    await conn.websocket.send(data)
                except Exception:
                    dead_keys.append(cid)
            for k in dead_keys:
                del self.connections[k]

    async def send_to_client(self, conn: ClientConnection, message: dict[str, Any]) -> None:
        try:
            await conn.websocket.send(json.dumps(message))
        except Exception as e:
            print(f"[WS] Send failed to {conn.client_id}: {e}", file=sys.stderr)

    async def get_all_connections(self) -> list[ClientConnection]:
        with self._lock:
            return list(self.connections.values())

    async def get_connection_count(self) -> int:
        with self._lock:
            return len(self.connections)


_wss: WebSocketServer | None = None


def get_websocket_server() -> WebSocketServer:
    global _wss
    if _wss is None:
        port = int(os.environ.get("JELLY_WS_PORT", "8765"))
        host = os.environ.get("JELLY_WS_HOST", "127.0.0.1")
        _wss = WebSocketServer(host=host, port=port)
    return _wss


async def handle_websocket(websocket: Any) -> None:
    client_id = ""
    try:
        async for message in websocket:
            try:
                data = json.loads(message)
            except json.JSONDecodeError:
                continue

            msg_type = data.get("type", "ping")

            if msg_type == "subscribe":
                client_id = data.get("client_id", f"client_{time.time()}")
                ws_server = get_websocket_server()
                conn = await ws_server.register(websocket, client_id)
                await ws_server.send_to_client(
                    conn,
                    {
                        "type": "subscribed",
                        "client_id": client_id,
                        "active_connections": await ws_server.get_connection_count(),
                    },
                )

            elif msg_type == "unsubscribe":
                client_id = data.get("client_id", "")
                if client_id:
                    ws_server = get_websocket_server()
                    for _cid, conn in list(ws_server.connections.items()):
                        if conn.client_id == client_id:
                            await ws_server.unregister(conn)
                            break

            elif msg_type == "ping":
                await websocket.send(json.dumps({"type": "pong", "timestamp": time.time()}))

            elif msg_type == "get_state":
                with _state_lock:
                    state_copy = dict(_STATE)
                await websocket.send(
                    json.dumps(
                        {
                            "type": "state",
                            "data": {
                                "name": state_copy.get("name"),
                                "number": f"#{state_copy.get('number', 0):05d}",
                                "mood": state_copy.get("mood"),
                                "tap_count": state_copy.get("tap_count"),
                                "is_founder": state_copy.get("is_founder", False),
                            },
                        }
                    )
                )

            elif msg_type == "get_events":
                events = get_events(100)
                await websocket.send(
                    json.dumps(
                        {
                            "type": "events",
                            "events": events,
                        }
                    )
                )

            elif msg_type == "get_confidence":
                agent = data.get("agent")
                if agent:
                    conf = compute_agent_confidence(agent)
                    results = [conf]
                    overall = conf["confidence"]
                else:
                    known = [
                        "Claude Code",
                        "Cursor",
                        "OpenCode",
                        "Hermes",
                        "OpenClaw",
                        "DeepSeek",
                        "Windsurf",
                        "Zed",
                        "Continue",
                        "Aider",
                        "AI Agent",
                    ]
                    results = [compute_agent_confidence(a) for a in known]
                    overall = sum(a["confidence"] for a in results) / len(results) if results else 0
                await websocket.send(
                    json.dumps(
                        {
                            "type": "confidence",
                            "agents": results,
                            "overall_confidence": round(overall),
                        }
                    )
                )

            elif msg_type == "tap":
                with _state_lock:
                    _STATE["tap_count"] += 1
                    _STATE["mood"] = "sparkle"
                await websocket.send(
                    json.dumps(
                        {
                            "type": "tapped",
                            "tap_count": _STATE["tap_count"],
                            "mood": _STATE["mood"],
                        }
                    )
                )

    except Exception as e:
        print(f"[WS] Error handling connection: {e}", file=sys.stderr)
    finally:
        if client_id and _wss:
            for _cid, conn in list(_wss.connections.items()):
                if conn.client_id == client_id:
                    await _wss.unregister(conn)
                    break


async def broadcast_event(agent: str, event: str, mood: str | None = None) -> dict[str, Any]:
    evt = add_event(agent, event, mood or "calm")
    ws_server = get_websocket_server()
    message = {
        "type": "event",
        "event": evt,
        "timestamp": datetime.now().isoformat(),
    }
    await ws_server.broadcast(message)
    return {"success": True, "event": evt}


async def run_websocket_server(host: str = "127.0.0.1", port: int = 8765) -> None:
    global _wss
    print(f"[WS] Starting WebSocket server on {host}:{port}", file=sys.stderr)

    _wss = WebSocketServer(host=host, port=port)
    _wss._running = True

    try:
        import websockets  # noqa: F401
        from websockets.asyncio.server import serve

        async def handler(websocket):
            await handle_websocket(websocket)

        async with serve(handler, host, port, ping_interval=20, ping_timeout=20):
            print(f"[WS] Server running at ws://{host}:{port}", file=sys.stderr)
            while _wss._running:
                await asyncio.sleep(1)
    except ImportError:
        print(
            "[WS] 'websockets' package not installed. Install with: pip install websockets",
            file=sys.stderr,
        )
        print(
            "[WS] Running in fallback mode - events will be logged but not broadcast via WebSocket.",
            file=sys.stderr,
        )
        _wss._running = False
    except Exception as e:
        print(f"[WS] Server error: {e}", file=sys.stderr)
        _wss._running = False


def stop_server() -> None:
    global _wss
    if _wss:
        _wss._running = False
        print("[WS] Server stopping...", file=sys.stderr)


if __name__ == "__main__":
    host = os.environ.get("JELLY_WS_HOST", "127.0.0.1")
    port = int(os.environ.get("JELLY_WS_PORT", "8765"))

    try:
        import websockets  # noqa: F401
    except ImportError:
        print("[WS] Install websockets: pip install websockets", file=sys.stderr)
        sys.exit(1)

    asyncio.run(run_websocket_server(host, port))
