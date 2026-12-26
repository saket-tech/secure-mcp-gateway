# Project Memory — Secure MCP Governance Gateway

## Current Phase
- **Layered Refactor & Real MCP Server Complete:** Backend restructured into `core/`, `db/`, `repositories/`, `schemas/`, `services/`, `integrations/`, `mcp/`, and `api/routes/`. Real MCP transports mounted at `/mcp` (StreamableHTTP) and `/mcp-sse` (SSE) with live HITL `asyncio.Event` wakeup. All `12/12` unit + integration tests (`pytest tests/ -v`) and `vite build` pass.

## Key Architectural Decisions
1. **Fail-Closed Risk Classifier:** Dynamic policy table in SQLite; unknown tools default to `RED` (requires HITL approval).
2. **Real-Time Event Bus:** FastAPI SSE (`GET /events/stream`) + `asyncio.Queue` per connected client instead of WebSockets or polling.
3. **Bidirectional Webhooks:** GitHub (`X-Hub-Signature-256`) and Slack (`X-Slack-Signature` + timestamp replay protection) verified using HMAC-SHA256 constant-time comparison.
4. **Atomic HITL Idempotency:** SQLite conditional `UPDATE ... WHERE status = 'PENDING' AND expires_at > CURRENT_TIMESTAMP` prevents double-execution (`409 Conflict`).
