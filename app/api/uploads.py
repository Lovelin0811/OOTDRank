from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, File, UploadFile

from app.config import settings
from app.db.session import db_session
from app.errors import ApiError
from app.services.auth import require_user
from app.services.images import prepare_analysis_jpeg
from app.services.storage import image_url_for, write_jpeg
from app.timeutil import isoformat

router = APIRouter()
READ_CHUNK_BYTES = 64 * 1024


def _new_upload_id() -> str:
    return "u_" + secrets.token_hex(8)


async def read_upload_limited(file: UploadFile, limit: int) -> bytes:
    if file.size is not None and file.size > limit:
        raise ApiError(413, "图片超过大小上限，请重选")

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise ApiError(413, "图片超过大小上限，请重选")
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/uploads", status_code=201)
async def create_upload(
    file: UploadFile | None = File(default=None),
    user_id: str = Depends(require_user),
) -> dict:
    if file is None:
        raise ApiError(400, "缺少图片文件")
    raw = await read_upload_limited(file, settings.max_upload_bytes)
    jpeg = prepare_analysis_jpeg(raw)
    upload_id = _new_upload_id()
    rel_path, byte_size, digest = write_jpeg(user_id, upload_id, jpeg)
    created_at = isoformat()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO uploads (id, user_id, rel_path, content_type, byte_size, sha256, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 'uploaded', ?)
            """,
            (
                upload_id,
                user_id,
                rel_path,
                "image/jpeg",
                byte_size,
                digest,
                created_at,
            ),
        )
    return {
        "uploadId": upload_id,
        "status": "uploaded",
        "imageUrl": image_url_for(upload_id),
        "createdAt": created_at,
    }
