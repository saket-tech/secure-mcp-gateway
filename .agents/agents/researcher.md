# Researcher Agent — Production AI Gateway Architecture Findings

## 1. Real-Time HITL Approval State Machine & Idempotency
- **State Machine:** `PENDING` -> `APPROVED` | `REJECTED` | `EXPIRED` -> `EXECUTED`.
- **5-Minute TTL:** Every `PENDING` approval stores `expires_at = created_at + 300s`. Any approval attempt after `expires_at` transitions the row to `EXPIRED` and returns `410 Gone` (or `409 Conflict`).
- **Atomic Idempotency:** Production gateways prevent double-execution (e.g., two managers clicking Approve simultaneously in Slack and the UI) using an atomic conditional update:
  ```sql
  UPDATE approvals
  SET status = 'APPROVED', decided_by = ?, decided_at = ?
  WHERE id = ? AND status = 'PENDING' AND expires_at > ?
  ```
  If `rowcount == 0`, the request immediately returns `409 Conflict` without executing the downstream tool.

## 2. Real-Time Event Bus: FastAPI SSE (`GET /events/stream`)
- **Pattern:** Maintain an in-memory `EventBus` holding a `set[asyncio.Queue]` of active subscribers. Whenever an inbound GitHub webhook, Slack action, MCP tool call, or policy change occurs, `publish(event_type, payload)` fans out JSON frames (`event: ...\ndata: ...\n\n`) to all connected queues in `<10ms`.
- **Why SSE over WebSockets/Polling:**
  - *Polling* wastes bandwidth and adds 1–5s latency.
  - *WebSockets* are bidirectional and require custom reconnect/heartbeat logic, whereas our UI only needs server-to-client push (actions go over standard REST/webhooks).
  - *SSE* uses native browser `EventSource` with automatic reconnection and works cleanly behind `ngrok` / `cloudflared` / reverse proxies.

## 3. Bidirectional GitHub Webhooks
- **Inbound (`POST /webhooks/github`):**
  - GitHub signs the raw request body using `HMAC-SHA256(GITHUB_WEBHOOK_SECRET, raw_body)` in header `X-Hub-Signature-256: sha256=<hex>`.
  - Must verify against **raw bytes** (before JSON parsing) using `hmac.compare_digest` to prevent timing attacks.
  - Parses `pull_request` / `issue_comment` events, classifies risk, logs to SQLite, and pushes to SSE.
- **Outbound (Platform -> GitHub):**
  - Uses `httpx.AsyncClient` with `Authorization: Bearer <GITHUB_TOKEN>` to post PR comments (`POST /repos/{owner}/{repo}/issues/{pr_number}/comments`) once a `RED` or `YELLOW` action is approved/executed.

## 4. Bidirectional Slack Webhooks
- **Outbound (Platform -> Slack):**
  - When a `RED` tool is blocked, `chat.postMessage` (via `SLACK_BOT_TOKEN`) posts a Block Kit card containing tool name, agent ID, risk tier, arguments, and two interactive buttons (`approve_action` / `reject_action`) with `value = approval_id`.
- **Inbound (`POST /webhooks/slack/actions`):**
  - Slack sends `application/x-www-form-urlencoded` with a `payload` JSON field.
  - **Verification:** Check `abs(time.time() - int(X-Slack-Request-Timestamp)) <= 300` (anti-replay), compute `v0=HMAC-SHA256(SLACK_SIGNING_SECRET, f"v0:{timestamp}:{raw_body}")`, and compare against `X-Slack-Signature` with `hmac.compare_digest`.
  - Updates SQLite atomically, executes the tool if approved, updates the original Slack message (`chat.update` or `response_url`) to show who approved/rejected it, and publishes to SSE.

## 5. FastMCP + Fail-Closed Risk Classifier + Rate Limiter
- **FastMCP (`backend/app/mcp_server.py`):** Exposes typed tools with Pydantic v2 `BaseModel` strict validation (`extra="forbid"`).
- **Fail-Closed Policy:** Tools are looked up in SQLite `policies` table (`GREEN`, `YELLOW`, `RED`). Any unknown or unconfigured tool **defaults to `RED`**.
- **Sliding-Window Rate Limiter:** Per-`agent_id` deque of timestamps in memory (or SQLite-backed) rejecting bursts above `N` requests per `W` seconds with `429 Too Many Requests`.
