# Builder Agent

## Role
Implements each milestone cleanly in `backend/app/`, `frontend/src/`, and `tests/` following `planner.md` and `researcher.md`.

## Rules
- Never hardcode secrets; read `GITHUB_WEBHOOK_SECRET`, `GITHUB_TOKEN`, `SLACK_SIGNING_SECRET`, `SLACK_BOT_TOKEN`, and `JWT_SECRET` from environment variables.
- Keep functions small, typed (Pydantic v2), and testable.
- Log every decision and file/line reference for the mandatory 4-part teaching explanation.
