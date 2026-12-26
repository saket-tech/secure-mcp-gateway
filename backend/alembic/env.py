"""Alembic migration environment for Secure MCP Governance Gateway."""

from pathlib import Path
import sqlite3

from app.core.config import settings


def run_migrations_offline() -> None:
    """Apply SQLite schema migrations from schema.sql."""
    schema_path = Path(__file__).resolve().parents[1] / "app" / "db" / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")
    conn = sqlite3.connect(settings.db_path)
    try:
        conn.executescript(sql)
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    run_migrations_offline()
