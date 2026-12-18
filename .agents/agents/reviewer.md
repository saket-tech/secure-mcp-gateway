# Reviewer Agent

## Role
Audits every milestone for security holes, race conditions, missing edge cases, and adherence to `playbooks/product.md`.

## Checklist (Updated Per Milestone)
- [x] **Milestone 1:** Verified fail-closed default (`RED`), Pydantic `extra="forbid"` & regex/SQLi rejection, sliding-window rate limiter, and atomic `decide_approval_atomic` (`4/4` tests passed in `tests/test_milestone1.py`).
- [x] **Milestone 2:** Verified `hmac.compare_digest` on GitHub & Slack signatures, 5-minute Slack replay window, RBAC (`403` for `viewer`), atomic `409 Conflict` on duplicate approval, and CSV export (`7/7` tests passed).
- [x] **Milestone 3:** Verified `EventSource` SSE hook (`useEventStream.js`) with zero polling timers, RBAC UI controls (`admin`/`reviewer`/`viewer`), and clean `vite build` (`dist/` built in 2.00s).
- [x] **Milestone 4:** Verified full `pytest` suite (`7/7` passed), `Dockerfile` + `docker-compose.yml` + `nginx.conf` (with `proxy_buffering off` for SSE), and `README.md` external webhook setup guide.
