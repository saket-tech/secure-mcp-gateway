"""Initial schema migration: users, policies, approvals, audit_logs.

Revision ID: 0001_initial
Create Date: 2026-12-26
"""

revision = "0001_initial"
down_revision = None


def upgrade(conn) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'reviewer', 'viewer')),
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS policies (
            tool_name TEXT PRIMARY KEY,
            risk_tier TEXT NOT NULL CHECK(risk_tier IN ('GREEN', 'YELLOW', 'RED')),
            description TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS approvals (
            id TEXT PRIMARY KEY,
            agent_id TEXT NOT NULL,
            tool_name TEXT NOT NULL,
            risk_tier TEXT NOT NULL,
            arguments_json TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'mcp',
            status TEXT NOT NULL CHECK(status IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED', 'EXECUTED')),
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            decided_by TEXT,
            decided_at TEXT,
            executed_at TEXT,
            execution_result TEXT,
            slack_ts TEXT
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            actor TEXT NOT NULL,
            event_type TEXT NOT NULL,
            tool_name TEXT,
            risk_tier TEXT,
            status TEXT NOT NULL,
            details_json TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_approvals_status_expires ON approvals(status, expires_at);
        CREATE INDEX IF NOT EXISTS idx_audit_logs_timestamp ON audit_logs(timestamp);
        """
    )


def downgrade(conn) -> None:
    conn.executescript(
        """
        DROP TABLE IF EXISTS audit_logs;
        DROP TABLE IF EXISTS approvals;
        DROP TABLE IF EXISTS policies;
        DROP TABLE IF EXISTS users;
        """
    )
