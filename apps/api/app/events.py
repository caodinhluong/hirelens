from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import threading
from typing import Any, Dict, List, Optional, Tuple


class EventHub:
    """Thread-safe asyncio broadcast hub for FastAPI Server-Sent Events (SSE)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]] = []

    def subscribe(self) -> Tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]:
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
        with self._lock:
            self._subscribers.append((loop, q))
        return loop, q

    def unsubscribe(self, entry: Tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]) -> None:
        with self._lock:
            if entry in self._subscribers:
                self._subscribers.remove(entry)

    def publish(
        self,
        event_type: str,
        summary: str,
        actor: str,
        entity_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        payload = {
            "event_type": event_type,
            "entity_id": entity_id,
            "summary": summary,
            "actor": actor,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        encoded = json.dumps(payload)
        with self._lock:
            subs = list(self._subscribers)
        for loop, q in subs:
            if loop.is_closed():
                continue

            def _put(queue: asyncio.Queue[str] = q, msg: str = encoded) -> None:
                try:
                    queue.put_nowait(msg)
                except asyncio.QueueFull:
                    pass

            try:
                loop.call_soon_threadsafe(_put)
            except RuntimeError:
                pass
        return payload


event_hub = EventHub()
