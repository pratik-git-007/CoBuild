"""WebSocket connection manager for real-time chat + notifications (FR-6, FR-7).

Single-process in-memory registry — adequate for the MVP target of
1,000 concurrent users (NFR-4) on one node.
"""
from __future__ import annotations

import asyncio
import json

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._user_connections: dict[int, set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect(self, user_id: int, ws: WebSocket) -> None:
        await ws.accept()
        async with self._lock:
            self._user_connections.setdefault(user_id, set()).add(ws)

    async def disconnect(self, user_id: int, ws: WebSocket) -> None:
        async with self._lock:
            conns = self._user_connections.get(user_id)
            if conns:
                conns.discard(ws)
                if not conns:
                    self._user_connections.pop(user_id, None)

    async def send_to_user(self, user_id: int, payload: dict) -> None:
        """Best-effort delivery; failed sockets are dropped."""
        async with self._lock:
            conns = list(self._user_connections.get(user_id, set()))
        dead: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_text(json.dumps(payload))
            except Exception:
                dead.append(ws)
        for ws in dead:
            await self.disconnect(user_id, ws)

    async def broadcast(self, payload: dict) -> None:
        async with self._lock:
            user_ids = list(self._user_connections.keys())
        for uid in user_ids:
            await self.send_to_user(uid, payload)

    def is_online(self, user_id: int) -> bool:
        return bool(self._user_connections.get(user_id))


manager = ConnectionManager()
