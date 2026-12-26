# Architectural Decision Records (ADRs)

## ADR-001: FastAPI SSE over WebSockets/Polling
- **Context:** UI requires <100ms updates from external GitHub/Slack webhooks.
- **Decision:** Use `GET /events/stream` with per-client `asyncio.Queue` fan-out and Nginx `proxy_buffering off`.
- **Consequences:** Native `EventSource` auto-reconnect; requires Redis Pub/Sub if scaled beyond 1 worker.

## ADR-002: Atomic SQLite Compare-And-Swap for HITL Idempotency
- **Context:** Concurrent Approve clicks from Slack and Web UI must never double-execute a tool.
- **Decision:** `UPDATE approvals SET status = ? WHERE id = ? AND status = 'PENDING' AND expires_at > ?` returning `409 Conflict` when `rowcount == 0`.
- **Consequences:** Zero-dependency race protection; verified with 20-thread concurrency test.
