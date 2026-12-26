"""In-memory Server-Sent Events (SSE) EventBus + HITL approval wakeup registry."""

import asyncio
import json
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Optional


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[str]] = set()
        self._approval_waiters: dict[str, tuple[asyncio.Event, dict[str, Any]]] = {}

    def subscribe(self) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[str]) -> None:
        self._subscribers.discard(q)

    async def publish(self, event_type: str, payload: dict[str, Any]) -> None:
        frame_data = json.dumps({"type": event_type, "timestamp": _utc_now_iso(), "data": payload})
        frame = f"event: {event_type}\ndata: {frame_data}\n\n"
        dead: list[asyncio.Queue[str]] = []
        for q in list(self._subscribers):
            try:
                q.put_nowait(frame)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            self._subscribers.discard(q)

    def register_approval_waiter(self, approval_id: str) -> asyncio.Event:
        evt = asyncio.Event()
        self._approval_waiters[approval_id] = (evt, {})
        return evt

    def has_approval_waiter(self, approval_id: str) -> bool:
        return approval_id in self._approval_waiters

    def notify_approval_decision(
        self,
        approval_id: str,
        decision: str,
        decided_by: str,
        result: Optional[dict[str, Any]] = None,
    ) -> bool:
        entry = self._approval_waiters.get(approval_id)
        if not entry:
            return False
        evt, result_box = entry
        result_box["decision"] = decision
        result_box["decided_by"] = decided_by
        result_box["result"] = result
        evt.set()
        return True

    async def wait_for_approval(self, approval_id: str, timeout_seconds: float) -> Optional[dict[str, Any]]:
        entry = self._approval_waiters.get(approval_id)
        if not entry:
            return None
        evt, result_box = entry
        try:
            await asyncio.wait_for(evt.wait(), timeout=timeout_seconds)
            return dict(result_box)
        except asyncio.TimeoutError:
            return {"decision": "EXPIRED", "decided_by": "ttl-timeout"}
        finally:
            self._approval_waiters.pop(approval_id, None)

    async def stream(self) -> AsyncGenerator[str, None]:
        q = self.subscribe()
        try:
            yield f"event: connected\ndata: {json.dumps({'status': 'connected'})}\n\n"
            while True:
                try:
                    frame = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield frame
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            self.unsubscribe(q)


event_bus = EventBus()
