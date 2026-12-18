# Secure MCP Governance Gateway

A production-grade, fail-closed **Model Context Protocol (MCP) Governance Gateway** with real-time Server-Sent Events (SSE), bidirectional GitHub & Slack webhooks, atomic Human-in-the-Loop (HITL) approvals, and a React + Tailwind Governance Console.

## Key Capabilities
- **Official FastMCP Server (`backend/app/mcp_server.py`):** Typed enterprise tools (`read_pr_diff`, `post_pr_comment`, `merge_pr`, `drop_table`) with strict Pydantic v2 validation (`extra="forbid"`).
- **Fail-Closed 3-Tier Risk Classifier:** `GREEN` (auto-execute), `YELLOW` (execute + audit), `RED` (block + HITL approval). Unknown tools default to `RED`.
- **Sliding-Window Rate Limiter:** Per-`agent_id` burst protection (`429 Too Many Requests`).
- **Atomic HITL State Machine:** `PENDING -> APPROVED/REJECTED/EXPIRED -> EXECUTED` with 5-minute TTL and SQLite compare-and-swap (`409 Conflict` on duplicate execution).
- **Zero-Polling Real-Time Event Bus:** `GET /events/stream` (SSE) + React `EventSource` pushes GitHub, Slack, and MCP events in `<100ms`.

---

## Quick Start (Docker Compose)

```bash
cp .env.example .env
# Fill in JWT_SECRET, GITHUB_*, and SLACK_* in .env
docker compose up --build
```
- **Governance Console UI:** `http://localhost:3000`
- **FastAPI Backend:** `http://localhost:8000/health`

## Local Development (Without Docker)

```bash
# Terminal 1: Backend
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Terminal 2: Frontend
cd frontend
npm install
npm run dev
```

## Run Security & Webhook Test Suite

```bash
pytest tests/ -v
```

---

## External Webhook Setup (Live GitHub & Slack)

### 1. Expose Local Backend via `ngrok` or `cloudflared`
```bash
# Option A: ngrok
ngrok http 8000

# Option B: Cloudflare Tunnel
cloudflared tunnel --url http://localhost:8000
```
Copy your public HTTPS URL (e.g., `https://abc123.ngrok-free.app`).

### 2. GitHub Webhook (Bidirectional)
1. Go to your GitHub Repo -> **Settings -> Webhooks -> Add webhook**.
2. **Payload URL:** `https://<your-tunnel-url>/webhooks/github`
3. **Content type:** `application/json`
4. **Secret:** Same value as `GITHUB_WEBHOOK_SECRET` in `.env` (verified via `X-Hub-Signature-256`).
5. **Events:** Select **Pull requests** and **Issue comments**.
6. Set `GITHUB_TOKEN` in `.env` (with `repo` scope) so approved `post_pr_comment` / `merge_pr` actions post comments back to GitHub.

### 3. Slack App (Bidirectional Block Kit)
1. Create an app at [api.slack.com/apps](https://api.slack.com/apps).
2. Under **OAuth & Permissions**, add `chat:write` scope, install to workspace, and copy the Bot Token (`xoxb-...`) to `SLACK_BOT_TOKEN` and target channel ID to `SLACK_CHANNEL_ID`.
3. Under **Interactivity & Shortcuts**, turn Interactivity **On** and set **Request URL** to:
   `https://<your-tunnel-url>/webhooks/slack/actions`
4. Copy **Signing Secret** from **Basic Information** into `SLACK_SIGNING_SECRET` (verified via `X-Slack-Signature` + 5-minute anti-replay check).
