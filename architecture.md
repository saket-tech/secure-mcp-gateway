# Architecture — Secure MCP Governance Gateway

## System Boundaries
- **Frontend (`frontend/src/`):** React + Tailwind SPA served by Nginx; communicates exclusively via REST (`/auth`, `/approvals`, `/policies`, `/audit`, `/mcp/invoke`) and SSE (`/events/stream`).
- **Backend (`backend/app/`):** FastAPI control plane + `MCPServer` (`mcp_server.py`) enforcing fail-closed risk classification (`GREEN`/`YELLOW`/`RED`), Pydantic v2 validation, sliding-window rate limiting, `asyncio.Semaphore(5)` PR review concurrency, and atomic SQLite HITL state transitions.
- **External Integrations:** GitHub REST/Webhooks (`X-Hub-Signature-256`), Slack Block Kit/Actions (`X-Slack-Signature` + 300s anti-replay), and Google Gemini (`gemini-flash-latest`).
