from __future__ import annotations

import hashlib
import logging
import os
import secrets
import time
from pathlib import Path

from app.config import settings
from app.db.session import db_session
from app.errors import ApiError

logger = logging.getLogger("ootd.storage")


def ensure_dirs() -> None:
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.tmp_dir.mkdir(parents=True, exist_ok=True)


def upload_rel_path(user_id: str, upload_id: str) -> str:
    return f"uploads/{user_id}/{upload_id}.jpg"


def absolute_path(rel_path: str) -> Path:
    path = (settings.data_dir / rel_path).resolve()
    if not str(path).startswith(str(settings.data_dir.resolve())):
        raise ApiError(404, "图片不存在或已过期")
    return path


def write_jpeg(user_id: str, upload_id: str, data: bytes) -> tuple[str, int, str]:
    rel_path = upload_rel_path(user_id, upload_id)
    dest = absolute_path(rel_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = settings.tmp_dir / f"{upload_id}.{secrets.token_hex(8)}.tmp"
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    digest = hashlib.sha256(data).hexdigest()
    return rel_path, len(data), digest


def read_bytes(rel_path: str) -> bytes:
    path = absolute_path(rel_path)
    if not path.is_file():
        raise ApiError(404, "图片不存在或已过期")
    return path.read_bytes()


def delete_file(rel_path: str) -> None:
    path = absolute_path(rel_path)
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        logger.info("upload file already missing during delete")


def issue_ticket(upload_id: str) -> str:
    ticket = secrets.token_urlsafe(24)
    expires_at = time.time() + settings.file_ticket_ttl_seconds
    with db_session() as conn:
        conn.execute(
            "INSERT INTO file_tickets (ticket, upload_id, expires_at) VALUES (?, ?, ?)",
            (ticket, upload_id, expires_at),
        )
    return ticket


def image_url_for(upload_id: str) -> str:
    ticket = issue_ticket(upload_id)
    return f"{settings.public_base_url}/api/v1/files/{ticket}"


def resolve_ticket(ticket: str) -> Path:
    now = time.time()
    with db_session() as conn:
        conn.execute("DELETE FROM file_tickets WHERE expires_at < ?", (now,))
        row = conn.execute(
            "SELECT upload_id, expires_at FROM file_tickets WHERE ticket = ?",
            (ticket,),
        ).fetchone()
        if row is None or row["expires_at"] < now:
            raise ApiError(404, "图片不存在或已过期")
        upload = conn.execute(
            "SELECT rel_path, status FROM uploads WHERE id = ?",
            (row["upload_id"],),
        ).fetchone()
    if upload is None or upload["status"] != "uploaded":
        raise ApiError(404, "图片不存在或已过期")
    path = absolute_path(upload["rel_path"])
    if not path.is_file():
        raise ApiError(404, "图片不存在或已过期")
    return path
