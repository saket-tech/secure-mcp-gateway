"""SQLite connection management and schema/seed initialization."""

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator, Optional

from ..core.config import settings
from ..core.security import hash_password

DEFAULT_POLICIES = [
    ("read_pr_diff", "GREEN", "Read-only pull request diff inspection"),
    ("post_pr_comment", "YELLOW", "Non-destructive PR comment creation"),
    ("merge_pr", "RED", "Merges code into protected branches"),
    ("drop_table", "RED", "Destructive database schema operation (sandboxed)"),
]

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn(db_path: Optional[str] = None) -> Generator[sqlite3.Connection, None, None]:
    conn = sqlite3.connect(db_path or settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


@contextmanager
def get_sandbox_conn(sandbox_db_path: Optional[str] = None) -> Generator[sqlite3.Connection, None, None]:
    """Isolated sandbox database connection used by guarded drop_table operations."""
    conn = sqlite3.connect(sandbox_db_path or settings.sandbox_db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Optional[str] = None, sandbox_db_path: Optional[str] = None) -> None:
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_conn(db_path) as conn:
        conn.executescript(schema_sql)
        now = utc_now_iso()
        for tool_name, tier, desc in DEFAULT_POLICIES:
            conn.execute(
                """
                INSERT OR IGNORE INTO policies (tool_name, risk_tier, description, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (tool_name, tier, desc, now),
            )

        demo_users = [
            ("admin-user", "admin123", "admin"),
            ("reviewer-user", "reviewer123", "reviewer"),
            ("viewer-user", "viewer123", "viewer"),
        ]
        for username, raw_pw, role in demo_users:
            pw_hash = hash_password(raw_pw)
            conn.execute(
                """
                INSERT OR IGNORE INTO users (id, username, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (str(uuid.uuid4()), username, pw_hash, role, now),
            )

    with get_sandbox_conn(sandbox_db_path) as sconn:
        sconn.executescript(
            """
            CREATE TABLE IF NOT EXISTS temp_logs (id INTEGER PRIMARY KEY, msg TEXT);
            CREATE TABLE IF NOT EXISTS staging_events (id INTEGER PRIMARY KEY, payload TEXT);
            """
        )


PROTECTED_GOVERNANCE_TABLES = frozenset({"users", "policies", "approvals", "audit_logs", "alembic_version"})


def drop_sandbox_table(table_name: str, sandbox_db_path: Optional[str] = None) -> dict[str, object]:
    """Perform a real, guarded DROP TABLE against the isolated sandbox database."""
    if table_name.lower() in PROTECTED_GOVERNANCE_TABLES:
        raise ValueError(f"Refusing to drop protected governance table '{table_name}'")
    with get_sandbox_conn(sandbox_db_path) as sconn:
        row = sconn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name = ?",
            (table_name,),
        ).fetchone()
        existed = row is not None
        sconn.execute(f'DROP TABLE IF EXISTS "{table_name}"')
    return {"dropped": existed, "table_name": table_name, "database": "sandbox"}
