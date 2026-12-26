"""Repository for the `users` table."""

import uuid
from typing import Any, Optional

from ..core.security import hash_password, verify_password
from ..db.session import get_conn, utc_now_iso


def get_by_username_ci(username: str, db_path: Optional[str] = None) -> Optional[dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username,)).fetchone()
    return dict(row) if row else None


def verify_user_credentials(
    username: str,
    password: str,
    db_path: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if not row or not verify_password(password, row["password_hash"]):
        return None
    return dict(row)


def create_user(
    username: str,
    password: str,
    role: str,
    db_path: Optional[str] = None,
) -> dict[str, Any]:
    user_id = str(uuid.uuid4())
    now = utc_now_iso()
    pw_hash = hash_password(password)
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO users (id, username, password_hash, role, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, username, pw_hash, role, now),
        )
    return {"id": user_id, "username": username, "role": role, "created_at": now}
