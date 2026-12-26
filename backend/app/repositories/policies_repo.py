"""Repository for the `policies` table."""

from typing import Any, Optional

from ..db.session import get_conn, utc_now_iso


def get_tool_risk_tier(tool_name: str, db_path: Optional[str] = None) -> Optional[str]:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT risk_tier FROM policies WHERE tool_name = ?", (tool_name,)).fetchone()
    return row["risk_tier"] if row else None


def list_policies(db_path: Optional[str] = None) -> list[dict[str, Any]]:
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM policies ORDER BY tool_name ASC").fetchall()
    return [dict(r) for r in rows]


def upsert_policy(
    tool_name: str,
    risk_tier: str,
    description: Optional[str] = None,
    db_path: Optional[str] = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO policies (tool_name, risk_tier, description, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(tool_name) DO UPDATE SET
              risk_tier = excluded.risk_tier,
              description = COALESCE(excluded.description, policies.description),
              updated_at = excluded.updated_at
            """,
            (tool_name, risk_tier, description or "", now),
        )
    return {"tool_name": tool_name, "risk_tier": risk_tier, "updated_at": now}
