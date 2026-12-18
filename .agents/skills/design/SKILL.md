---
name: design
description: Design clean, high-signal security dashboards and real-time event-driven UIs.
---
# Design Skill
1. Use React + Tailwind CSS with 4 focused tabs: Approvals Queue, Live Policy Manager, Agent & Attack Playground, Audit Log + CSV Export.
2. Zero polling: bind UI state to `EventSource('/events/stream')` for <100ms live updates.
3. Highlight risk tiers clearly (`GREEN` / `YELLOW` / `RED`) and show TTL countdowns on pending approvals.
