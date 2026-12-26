"""FastAPI application factory: middleware, lifespan, router includes, and MCP transport mounts."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import (
    approval_routes,
    audit_routes,
    auth_routes,
    events_routes,
    mcp_routes,
    policy_routes,
    webhook_routes,
)
from .core.config import settings
from .core.events import event_bus
from .db.session import init_db
from .mcp.server import build_mcp_transports
from .repositories.approvals_repo import sweep_expired_approvals


async def _ttl_sweeper() -> None:
    while True:
        await asyncio.sleep(15)
        for expired_id in sweep_expired_approvals():
            await event_bus.publish("approval_updated", {"id": expired_id, "status": "EXPIRED"})


def create_app() -> FastAPI:
    mcp_http_app, mcp_sse_app = build_mcp_transports()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        init_db()
        sweeper_task = asyncio.create_task(_ttl_sweeper())
        try:
            async with mcp_http_app.router.lifespan_context(mcp_http_app):
                yield
        finally:
            sweeper_task.cancel()

    application = FastAPI(title="Secure MCP Governance Gateway", version="2.0.0", lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    application.include_router(auth_routes.router)
    application.include_router(mcp_routes.router)
    application.include_router(approval_routes.router)
    application.include_router(policy_routes.router)
    application.include_router(audit_routes.router)
    application.include_router(events_routes.router)
    application.include_router(webhook_routes.router)

    # Real MCP protocol transports (Streamable HTTP at /mcp and SSE at /mcp-sse)
    application.mount("/mcp", mcp_http_app)
    application.mount("/mcp-sse", mcp_sse_app)
    return application


app = create_app()
