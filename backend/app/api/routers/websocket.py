"""WebSocket router for real-time detection and event streaming.

Clients connect with a JWT access token supplied either as a query
parameter (``?token=...``) or via the ``Sec-WebSocket-Protocol``
subprotocol header. After authentication, the server pushes JSON
messages for new AI detections, incidents, and camera status changes.

A per-server connection manager keeps a registry of active clients so
that services and Celery workers can fan-out events (typically via a
Redis Pub/Sub bridge in a multi-process deployment).
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional, Set

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.config import settings
from app.core.security import decode_token, token_blacklist

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websocket"])


class ConnectionManager:
    """Manage active WebSocket connections keyed by user id.

    This in-process manager is suitable for single-process deployments.
    For horizontal scaling, subscribe to a Redis Pub/Sub channel and
    broadcast received messages to locally-connected clients.
    """

    def __init__(self) -> None:
        self._active: Dict[str, Set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, user_id: str, websocket: WebSocket) -> None:
        """Accept and register a client connection for ``user_id``."""
        await websocket.accept()
        async with self._lock:
            self._active.setdefault(user_id, set()).add(websocket)
        logger.info("WebSocket connected: user=%s (total=%d)", user_id, self.count)

    async def disconnect(self, user_id: str, websocket: WebSocket) -> None:
        """Remove a client connection."""
        async with self._lock:
            sockets = self._active.get(user_id)
            if sockets:
                sockets.discard(websocket)
                if not sockets:
                    self._active.pop(user_id, None)
        logger.info("WebSocket disconnected: user=%s (total=%d)", user_id, self.count)

    async def send_personal(self, user_id: str, message: Dict[str, Any]) -> None:
        """Send a message to every connection owned by ``user_id``."""
        payload = json.dumps(message, default=str)
        async with self._lock:
            sockets = list(self._active.get(user_id, ()))
        for ws in sockets:
            try:
                await ws.send_text(payload)
            except Exception:  # noqa: BLE001
                await self.disconnect(user_id, ws)

    async def broadcast(self, message: Dict[str, Any]) -> None:
        """Send a message to every connected client."""
        payload = json.dumps(message, default=str)
        async with self._lock:
            all_sockets = [ws for group in self._active.values() for ws in group]
        for ws in all_sockets:
            try:
                await ws.send_text(payload)
            except Exception:  # noqa: BLE001
                pass

    @property
    def count(self) -> int:
        """Total number of active connections across all users."""
        return sum(len(group) for group in self._active.values())


manager = ConnectionManager()


async def _authenticate_websocket(
    websocket: WebSocket, token: Optional[str]
) -> Optional[str]:
    """Validate the WS token and return the user id, else close the socket."""
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return None
    try:
        payload = decode_token(token, expected_type="access")
    except Exception:  # noqa: BLE001
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return None
    jti = payload.get("jti")
    if jti and await token_blacklist.is_revoked(jti):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return None
    return payload.get("sub")


@router.websocket("/ws/stream")
async def websocket_stream(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
) -> None:
    """Real-time event/detection streaming endpoint.

    After authenticating, the server echoes a ``connected`` message and
    then streams detection/incident/status events. The client may send
    JSON ``subscribe`` messages to filter by ``camera_ids`` or
    ``event_types``.
    """
    user_id = await _authenticate_websocket(websocket, token)
    if user_id is None:
        return

    await manager.connect(user_id, websocket)
    await manager.send_personal(
        user_id,
        {"type": "system", "event": "connected", "user_id": user_id},
    )

    subscriptions: Dict[str, Any] = {}
    try:
        while True:
            try:
                raw = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=settings.WS_HEARTBEAT_INTERVAL_SEC,
                )
            except asyncio.TimeoutError:
                # Heartbeat ping.
                await websocket.send_text(json.dumps({"type": "ping"}))
                continue

            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_text(
                    json.dumps({"type": "error", "detail": "invalid JSON"})
                )
                continue

            msg_type = message.get("type")
            if msg_type == "pong":
                continue
            if msg_type == "subscribe":
                subscriptions = message.get("filters", {})
                await websocket.send_text(
                    json.dumps({"type": "ack", "subscriptions": subscriptions})
                )
            elif msg_type == "unsubscribe":
                subscriptions = {}
                await websocket.send_text(json.dumps({"type": "ack"}))
    except WebSocketDisconnect:
        pass
    finally:
        await manager.disconnect(user_id, websocket)


async def push_event(user_id: str, event: Dict[str, Any]) -> None:
    """Public helper to push an event payload to a specific user."""
    await manager.send_personal(user_id, event)


async def broadcast_event(event: Dict[str, Any]) -> None:
    """Public helper to broadcast an event to every connected client."""
    await manager.broadcast(event)


__all__ = ["router", "manager", "push_event", "broadcast_event"]
