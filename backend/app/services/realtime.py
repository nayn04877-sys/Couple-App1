from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import DefaultDict, Dict, Set

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: DefaultDict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[user_id].add(websocket)

    async def disconnect(self, user_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections[user_id].discard(websocket)
            if not self._connections[user_id]:
                self._connections.pop(user_id, None)

    async def send_to_user(self, user_id: str, payload: Dict) -> None:
        for socket in list(self._connections.get(user_id, set())):
            try:
                await socket.send_json(payload)
            except Exception:  # pragma: no cover - broken socket
                await self.disconnect(user_id, socket)

    def online_users(self) -> int:
        return len(self._connections)


manager = ConnectionManager()
