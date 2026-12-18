# Content Playbook — Interview & Portfolio Framing

- **90-Second Pitch:** Frame as an enterprise AI governance gateway that sits between autonomous agents (via FastMCP) and real company systems (GitHub, Slack), enforcing fail-closed risk classification, cryptographic webhook verification, and <100ms SSE observability.
- **Demo Flow:**
  1. Trigger a real GitHub PR webhook -> show live SSE arrival in React UI.
  2. Trigger a `RED` tool -> show Slack Block Kit approval card -> click Approve in Slack -> show live `EXECUTED` state in React UI + real PR comment posted back to GitHub.
  3. Trigger a duplicate execution -> show `409 Conflict` idempotency protection.
