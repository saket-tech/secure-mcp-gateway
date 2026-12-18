# Planner Agent — 4-Milestone Implementation Plan

## Milestone 1: Core FastMCP Server, SQLite Schema, Risk Classifier & Rate Limiter
- **Deliverables:**
  - `backend/app/config.py`: Environment config (`GITHUB_*`, `SLACK_*`, `JWT_SECRET`, `DB_PATH`).
  - `backend/app/database.py`: SQLite schema (`users`, `policies`, `approvals`, `audit_logs`) + atomic CAS helper.
  - `backend/app/security.py`: Fail-closed Risk Classifier (`GREEN`/`YELLOW`/`RED`, unknown -> `RED`), Pydantic strict schemas, sliding-window rate limiter per `agent_id`, JWT + RBAC (`admin`, `reviewer`, `viewer`).
  - `backend/app/mcp_server.py`: Official FastMCP server exposing sample enterprise tools (`read_pr_diff`, `post_pr_comment`, `merge_pr`, `drop_table`).
- **Verification:** Unit tests for fail-closed default, rate-limit `429`, and Pydantic rejection of extra/malformed fields.

## Milestone 2: Real-Time SSE Event Bus & Bidirectional GitHub/Slack Webhooks
- **Deliverables:**
  - `backend/app/events.py`: `EventBus` (`asyncio.Queue` fan-out) + `GET /events/stream` SSE endpoint.
  - `backend/app/webhooks/github.py`: `POST /webhooks/github` (`X-Hub-Signature-256` verification) + outbound `post_github_pr_comment` via `GITHUB_TOKEN`.
  - `backend/app/webhooks/slack.py`: Outbound Block Kit sender + `POST /webhooks/slack/actions` (`X-Slack-Signature` + 5-min replay check + thread update).
  - `backend/app/main.py`: FastAPI app wiring auth, approvals (`PENDING -> APPROVED/REJECTED/EXPIRED -> EXECUTED` with `409 Conflict` idempotency), policies, playground, and audit CSV export.
- **Verification:** `pytest` tests for HMAC signature verification (valid/invalid/replay), atomic `409 Conflict`, and SSE event emission.

## Milestone 3: React + Tailwind 4-Tab Governance Console (Zero Polling)
- **Deliverables:**
  - `frontend/src/hooks/useEventStream.js`: `EventSource('/events/stream')` hook updating React state in `<100ms`.
  - `frontend/src/App.jsx` & 4 tabs:
    1. **Approvals Queue** (live TTL countdown, Approve/Reject buttons, source badge: GitHub/Slack/MCP).
    2. **Live Policy Manager** (toggle `GREEN`/`YELLOW`/`RED` dynamically in DB).
    3. **Agent & Attack Playground** (test normal vs. prompt-injection/rate-limit/unknown-tool payloads).
    4. **Audit Log + CSV Export** (filterable log + one-click CSV download).
- **Verification:** `npm run build` succeeds cleanly; live SSE updates verified across tabs.

## Milestone 4: Security Test Suite, Dockerization & External Webhook Guide
- **Deliverables:**
  - `tests/test_security.py`, `tests/test_webhooks.py`, `tests/test_rbac.py`.
  - `Dockerfile`, `docker-compose.yml`.
  - `README.md` with step-by-step `ngrok` / `cloudflared`, GitHub Webhook, and Slack App setup instructions.
- **Verification:** Full `pytest` suite passes; `docker-compose up --build` starts backend + frontend cleanly.
