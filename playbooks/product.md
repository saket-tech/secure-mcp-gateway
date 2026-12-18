# Product Playbook — Secure MCP Governance Gateway

## Target Users
- **Security / Platform Engineers:** Define GREEN/YELLOW/RED tool policies, inspect audit logs, and test prompt-injection defenses.
- **Engineering Managers:** Approve or reject RED actions directly from Slack Block Kit or the React Governance Console.
- **AI Agents / Developers:** Invoke FastMCP tools safely behind Pydantic validation and sliding-window rate limits.

## Core Non-Negotiables
1. Fail-closed policy: unknown tools default to `RED`.
2. Zero polling: real-time SSE (`/events/stream`) pushes GitHub, Slack, and MCP events in <100ms.
3. Atomic idempotency: duplicate approval executions return `409 Conflict`.
