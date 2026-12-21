from __future__ import annotations

import hashlib
import secrets
import time

from fastapi import Header

from app.config import settings
from app.db.session import db_session
from app.errors import ApiError
from app.timeutil import isoformat


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_user_id() -> str:
    return "usr_" + secrets.token_hex(8)


def get_or_create_wechat_user(openid: str) -> str:
    now = isoformat()
    with db_session() as conn:
        row = conn.execute(
            "SELECT id FROM users WHERE wechat_openid = ?",
            (openid,),
        ).fetchone()
        if row is not None:
            return str(row["id"])
        user_id = _new_user_id()
        conn.execute(
            "INSERT INTO users (id, wechat_openid, created_at) VALUES (?, ?, ?)",
            (user_id, openid, now),
        )
        return user_id


def issue_session(user_id: str) -> tuple[str, int]:
    token = secrets.token_urlsafe(32)
    expires_in = settings.token_ttl_seconds
    expires_at = time.time() + expires_in
    with db_session() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
        conn.execute(
            """
            INSERT INTO sessions (token_hash, user_id, expires_at, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (hash_token(token), user_id, expires_at, isoformat()),
        )
    return token, expires_in


def resolve_user_id(authorization: str | None) -> str:
    if not authorization:
        raise ApiError(401, "请先登录")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise ApiError(401, "请先登录")
    token_hash = hash_token(token.strip())
    now = time.time()
    with db_session() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        row = conn.execute(
            """
            SELECT user_id, expires_at FROM sessions
            WHERE token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
    if row is None or float(row["expires_at"]) < now:
        raise ApiError(401, "登录已失效，请重新登录")
    return str(row["user_id"])


def require_user(authorization: str | None = Header(default=None)) -> str:
    return resolve_user_id(authorization)
