"""FastAPI Governance Gateway: SSE, MCP Invocation, HITL Approvals, RBAC, and Bidirectional Webhooks."""

import asyncio
import csv
import io
import json
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Literal, Optional
from urllib.parse import parse_qs

import bcrypt

from fastapi import Depends, FastAPI, Header, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .ai_reviewer import review_pr_diff_with_gemini
from .config import settings
from .database import (
    decide_approval_atomic,
    get_conn,
    init_db,
    mark_approval_executed,
    sweep_expired_approvals,
    utc_now_iso,
    verify_user_credentials,
    write_audit_log,
)
from .events import event_bus
from .mcp_server import drop_table as mcp_drop_table
from .mcp_server import merge_pr as mcp_merge_pr
from .mcp_server import post_pr_comment as mcp_post_pr_comment
from .mcp_server import read_pr_diff as mcp_read_pr_diff
from .security import (
    RiskTier,
    SlidingWindowRateLimiter,
    classify_tool_risk,
    create_access_token,
    get_current_user,
    require_role,
    validate_tool_arguments,
)
from .webhooks.github import fetch_github_pr_diff, merge_github_pr, post_github_pr_comment, verify_github_signature
from .webhooks.slack import send_slack_approval_card, update_slack_card_by_ts, update_slack_message, verify_slack_signature

rate_limiter = SlidingWindowRateLimiter()
pr_review_semaphore = asyncio.Semaphore(5)


async def _ttl_sweeper() -> None:
    while True:
        await asyncio.sleep(15)
        for expired_id in sweep_expired_approvals():
            await event_bus.publish("approval_updated", {"id": expired_id, "status": "EXPIRED"})


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    task = asyncio.create_task(_ttl_sweeper())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="Secure MCP Governance Gateway", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=4, max_length=100)
    role: Literal["admin", "reviewer", "viewer"] = "reviewer"


class InvokeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: str = Field(..., min_length=1)
    tool_name: str = Field(..., min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)
    source: str = "mcp"


class DecideRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVED", "REJECTED"]


class PolicyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    risk_tier: RiskTier
    description: Optional[str] = None


async def _execute_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if tool_name == "read_pr_diff":
        mcp_res = mcp_read_pr_diff(**arguments)
        gh_diff = await fetch_github_pr_diff(arguments["repo"], arguments["pr_number"])
        return {"executed": True, "tool": tool_name, "mcp": mcp_res, "github": gh_diff}
    if tool_name == "post_pr_comment":
        mcp_res = mcp_post_pr_comment(**arguments)
        gh = await post_github_pr_comment(arguments["repo"], arguments["pr_number"], arguments["body"])
        return {"executed": True, "tool": tool_name, "mcp": mcp_res, "github": gh}
    if tool_name == "merge_pr":
        mcp_res = mcp_merge_pr(**arguments)
        gh = await merge_github_pr(
            arguments["repo"],
            arguments["pr_number"],
            arguments.get("merge_method", "squash"),
        )
        return {"executed": True, "tool": tool_name, "mcp": mcp_res, "github": gh}
    if tool_name == "drop_table":
        mcp_res = mcp_drop_table(**arguments)
        return {"executed": True, "tool": tool_name, "mcp": mcp_res}
    return {"executed": True, "tool": tool_name, "arguments": arguments}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/auth/token")
async def issue_token(req: TokenRequest) -> dict[str, str]:
    user = verify_user_credentials(req.username, req.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    token = create_access_token(user["username"], user["role"])
    return {"access_token": token, "token_type": "bearer", "role": user["role"], "username": user["username"]}


@app.post("/auth/register", status_code=status.HTTP_201_CREATED)
async def register_user(req: RegisterRequest) -> dict[str, str]:
    pw_hash = bcrypt.hashpw(req.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    now = utc_now_iso()
    with get_conn() as conn:
        existing = conn.execute("SELECT id FROM users WHERE username = ?", (req.username,)).fetchone()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
        conn.execute(
            "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), req.username, pw_hash, req.role, now),
        )
    token = create_access_token(req.username, req.role)
    return {"access_token": token, "token_type": "bearer", "role": req.role, "username": req.username}


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=40)
    password: str = Field(..., min_length=6, max_length=128)
    role: Literal["admin", "reviewer", "viewer"] = "viewer"


@app.post("/auth/register", status_code=status.HTTP_201_CREATED)
async def register_user(req: RegisterRequest) -> dict[str, str]:
    import bcrypt

    username = req.username.strip()
    if len(username) < 3:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Username must be at least 3 characters")

    pw_hash = bcrypt.hashpw(req.password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    user_id = str(uuid.uuid4())
    with get_conn() as conn:
        existing = conn.execute("SELECT id FROM users WHERE LOWER(username) = LOWER(?)", (username,)).fetchone()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
        conn.execute(
            "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, username, pw_hash, req.role, utc_now_iso()),
        )
    token = create_access_token(username, req.role)
    return {"access_token": token, "token_type": "bearer", "role": req.role, "username": username}


@app.get("/events/stream")
async def stream_events() -> StreamingResponse:
    return StreamingResponse(event_bus.stream(), media_type="text/event-stream")


@app.post("/mcp/invoke")
async def invoke_mcp_tool(req: InvokeRequest) -> dict[str, Any]:
    allowed, remaining = rate_limiter.allow(req.agent_id)
    if not allowed:
        write_audit_log(req.agent_id, "rate_limit", "BLOCKED", {"reason": "429"}, req.tool_name, "RED")
        await event_bus.publish("rate_limited", {"agent_id": req.agent_id, "tool_name": req.tool_name})
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Agent rate limit exceeded")

    try:
        validated_args = validate_tool_arguments(req.tool_name, req.arguments)
    except ValidationError as exc:
        write_audit_log(req.agent_id, "validation_error", "BLOCKED", {"errors": exc.errors()}, req.tool_name, "RED")
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=exc.errors()) from exc

    risk_tier = classify_tool_risk(req.tool_name)
    if risk_tier in ("GREEN", "YELLOW"):
        result = await _execute_tool(req.tool_name, validated_args)
        write_audit_log(req.agent_id, "mcp_invoke", "EXECUTED", result, req.tool_name, risk_tier)
        await event_bus.publish("tool_executed", {"agent_id": req.agent_id, "tool_name": req.tool_name, "risk_tier": risk_tier})
        return {"status": "EXECUTED", "risk_tier": risk_tier, "remaining_quota": remaining, "result": result}

    approval_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(seconds=settings.approval_ttl_seconds)).isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO approvals (id, agent_id, tool_name, risk_tier, arguments_json, source, status, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)
            """,
            (approval_id, req.agent_id, req.tool_name, risk_tier, json.dumps(validated_args), req.source, now.isoformat(), expires_at),
        )

    slack_ts = await send_slack_approval_card(approval_id, req.agent_id, req.tool_name, risk_tier, validated_args)
    if slack_ts:
        with get_conn() as conn:
            conn.execute("UPDATE approvals SET slack_ts = ? WHERE id = ?", (slack_ts, approval_id))

    write_audit_log(req.agent_id, "mcp_invoke", "PENDING", {"approval_id": approval_id}, req.tool_name, risk_tier)
    await event_bus.publish(
        "approval_created",
        {"id": approval_id, "agent_id": req.agent_id, "tool_name": req.tool_name, "risk_tier": risk_tier, "status": "PENDING", "expires_at": expires_at, "source": req.source},
    )
    return {"status": "PENDING", "risk_tier": risk_tier, "approval_id": approval_id, "expires_at": expires_at}


@app.get("/approvals")
async def list_approvals(_: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM approvals ORDER BY created_at DESC LIMIT 100").fetchall()
    return [dict(r) for r in rows]


@app.post("/approvals/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    req: DecideRequest,
    user: dict[str, Any] = Depends(require_role("admin", "reviewer")),
) -> dict[str, Any]:
    ok, row, reason = decide_approval_atomic(approval_id, req.decision, user["sub"])
    if not ok:
        if reason == "not_found":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval not found")
        if reason == "expired":
            await event_bus.publish("approval_updated", {"id": approval_id, "status": "EXPIRED"})
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="Approval expired")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Approval already processed ({reason})")

    assert row is not None
    if req.decision == "APPROVED":
        args = json.loads(row["arguments_json"])
        result = await _execute_tool(row["tool_name"], args)
        mark_approval_executed(approval_id, result)
        row["status"] = "EXECUTED"
        write_audit_log(user["sub"], "approval_executed", "EXECUTED", result, row["tool_name"], row["risk_tier"])
        await update_slack_card_by_ts(row.get("slack_ts"), f"APPROVED & EXECUTED `{row['tool_name']}` by {user['sub']} (Web UI)")
    else:
        write_audit_log(user["sub"], "approval_rejected", "REJECTED", {"approval_id": approval_id}, row["tool_name"], row["risk_tier"])
        await update_slack_card_by_ts(row.get("slack_ts"), f"REJECTED `{row['tool_name']}` by {user['sub']} (Web UI)")

    await event_bus.publish("approval_updated", {"id": approval_id, "status": row["status"], "decided_by": user["sub"]})
    return {"status": row["status"], "approval": row}


@app.get("/policies")
async def list_policies(_: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM policies ORDER BY tool_name ASC").fetchall()
    return [dict(r) for r in rows]


@app.put("/policies/{tool_name}")
async def update_policy(
    tool_name: str,
    req: PolicyUpdateRequest,
    user: dict[str, Any] = Depends(require_role("admin")),
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO policies (tool_name, risk_tier, description, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(tool_name) DO UPDATE SET
              risk_tier = excluded.risk_tier,
              description = COALESCE(excluded.description, policies.description),
              updated_at = excluded.updated_at
            """,
            (tool_name, req.risk_tier, req.description or "", now),
        )
    write_audit_log(user["sub"], "policy_updated", "EXECUTED", {"risk_tier": req.risk_tier}, tool_name, req.risk_tier)
    await event_bus.publish("policy_updated", {"tool_name": tool_name, "risk_tier": req.risk_tier})
    return {"tool_name": tool_name, "risk_tier": req.risk_tier, "updated_at": now}


@app.get("/audit")
async def list_audit_logs(_: dict[str, Any] = Depends(get_current_user)) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 200").fetchall()
    return [dict(r) for r in rows]


@app.get("/audit/export")
async def export_audit_csv(_: dict[str, Any] = Depends(get_current_user)) -> StreamingResponse:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC").fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "timestamp", "actor", "event_type", "tool_name", "risk_tier", "status", "details_json"])
    for r in rows:
        writer.writerow([r["id"], r["timestamp"], r["actor"], r["event_type"], r["tool_name"], r["risk_tier"], r["status"], r["details_json"]])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=audit_logs.csv"})


async def _process_pr_review(repo: str, pr_num: int, pr_url: Optional[str]) -> None:
    async with pr_review_semaphore:
        try:
            diff_res = await _execute_tool("read_pr_diff", {"repo": repo, "pr_number": pr_num})
            write_audit_log("gemini-pr-agent", "auto_read_pr_diff", "EXECUTED", diff_res, "read_pr_diff", "GREEN")
            await event_bus.publish("tool_executed", {"agent_id": "gemini-pr-agent", "tool_name": "read_pr_diff", "risk_tier": "GREEN"})

            diff_text = diff_res.get("github", {}).get("diff_preview", "")
            ai_review = await review_pr_diff_with_gemini(repo, pr_num, diff_text)

            comment_res = await _execute_tool(
                "post_pr_comment",
                {"repo": repo, "pr_number": pr_num, "body": ai_review["review_comment"]},
            )
            write_audit_log("gemini-pr-agent", "auto_post_pr_comment", "EXECUTED", comment_res, "post_pr_comment", "YELLOW")
            await event_bus.publish("tool_executed", {"agent_id": "gemini-pr-agent", "tool_name": "post_pr_comment", "risk_tier": "YELLOW"})

            approval_id = str(uuid.uuid4())
            now = datetime.now(timezone.utc)
            expires_at = (now + timedelta(seconds=settings.approval_ttl_seconds)).isoformat()
            merge_args = {"repo": repo, "pr_number": pr_num, "merge_method": "squash"}
            with get_conn() as conn:
                conn.execute(
                    """
                    INSERT INTO approvals (id, agent_id, tool_name, risk_tier, arguments_json, source, status, created_at, expires_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)
                    """,
                    (approval_id, "gemini-pr-agent", "merge_pr", "RED", json.dumps(merge_args), "github", now.isoformat(), expires_at),
                )
            slack_summary = f"{ai_review['summary']}\n*Recommendation:* {ai_review['recommendation']}"
            slack_ts = await send_slack_approval_card(
                approval_id, "gemini-pr-agent", "merge_pr", "RED", merge_args, summary=slack_summary, pr_url=pr_url
            )
            if slack_ts:
                with get_conn() as conn:
                    conn.execute("UPDATE approvals SET slack_ts = ? WHERE id = ?", (slack_ts, approval_id))
            write_audit_log("gemini-pr-agent", "auto_merge_pr_queued", "PENDING", {"approval_id": approval_id}, "merge_pr", "RED")
            await event_bus.publish(
                "approval_created",
                {"id": approval_id, "agent_id": "gemini-pr-agent", "tool_name": "merge_pr", "risk_tier": "RED", "status": "PENDING", "expires_at": expires_at, "source": "github"},
            )
        except Exception as exc:
            write_audit_log("gemini-pr-agent", "pr_review_error", "FAILED", {"error": type(exc).__name__, "repo": repo, "pr_number": pr_num}, "read_pr_diff", "RED")


@app.post("/webhooks/github")
async def github_webhook(
    request: Request,
    x_hub_signature_256: str = Header(default=""),
    x_github_event: str = Header(default="ping"),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not verify_github_signature(raw_body, x_hub_signature_256):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid GitHub signature")

    payload = json.loads(raw_body.decode("utf-8"))
    repo = payload.get("repository", {}).get("full_name", "unknown/repo")
    pr_number = payload.get("pull_request", {}).get("number") or payload.get("issue", {}).get("number") or 1
    action = payload.get("action", "opened")
    tool_name = "merge_pr" if action == "closed" else "read_pr_diff"
    risk_tier = classify_tool_risk(tool_name)

    write_audit_log("github-webhook", f"github_{x_github_event}", "RECEIVED", {"repo": repo, "pr_number": pr_number, "action": action}, tool_name, risk_tier)
    await event_bus.publish("github_webhook", {"event": x_github_event, "repo": repo, "pr_number": pr_number, "action": action, "risk_tier": risk_tier})

    if x_github_event == "pull_request" and action in ("opened", "synchronize"):
        pr_url = payload.get("pull_request", {}).get("html_url")
        asyncio.create_task(_process_pr_review(repo, int(pr_number), pr_url))

    return {"status": "accepted", "event": x_github_event, "risk_tier": risk_tier}


@app.post("/webhooks/slack/actions")
async def slack_actions_webhook(
    request: Request,
    x_slack_request_timestamp: str = Header(default=""),
    x_slack_signature: str = Header(default=""),
) -> dict[str, Any]:
    raw_body = await request.body()
    if not verify_slack_signature(raw_body, x_slack_request_timestamp, x_slack_signature):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Slack signature")

    form = parse_qs(raw_body.decode("utf-8"))
    payload = json.loads(form["payload"][0])
    action = payload["actions"][0]
    approval_id = action["value"]
    decision = "APPROVED" if action["action_id"] == "approve_action" else "REJECTED"
    actor = payload.get("user", {}).get("username", "slack-user")
    response_url = payload.get("response_url")

    ok, row, reason = decide_approval_atomic(approval_id, decision, f"slack:{actor}")
    if not ok:
        await update_slack_message(response_url, f"Action `{approval_id}` could not be processed ({reason}).")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Approval already processed ({reason})")

    assert row is not None
    if decision == "APPROVED":
        args = json.loads(row["arguments_json"])
        result = await _execute_tool(row["tool_name"], args)
        mark_approval_executed(approval_id, result)
        row["status"] = "EXECUTED"
        write_audit_log(f"slack:{actor}", "slack_approval_executed", "EXECUTED", result, row["tool_name"], row["risk_tier"])
        await update_slack_message(response_url, f"APPROVED & EXECUTED `{row['tool_name']}` by @{actor}")
    else:
        write_audit_log(f"slack:{actor}", "slack_approval_rejected", "REJECTED", {"approval_id": approval_id}, row["tool_name"], row["risk_tier"])
        await update_slack_message(response_url, f"REJECTED `{row['tool_name']}` by @{actor}")

    await event_bus.publish("approval_updated", {"id": approval_id, "status": row["status"], "decided_by": f"slack:{actor}"})
    return {"ok": True, "status": row["status"]}
