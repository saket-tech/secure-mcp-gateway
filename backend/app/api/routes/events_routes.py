"""Server-Sent Events (SSE) streaming route."""

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from ...core.events import event_bus

router = APIRouter(tags=["events"])


@router.get("/events/stream")
async def stream_events() -> StreamingResponse:
    return StreamingResponse(event_bus.stream(), media_type="text/event-stream")
