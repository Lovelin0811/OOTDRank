from __future__ import annotations

import json
import secrets

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.config import settings
from app.db.session import db_session
from app.errors import ApiError
from app.schemas.api import TaskCreateRequest
from app.services.analyze import schedule_task
from app.services.auth import require_user
from app.services.quota import ensure_quota_available, increment_quota
from app.services.storage import image_url_for
from app.services.user_model import ModelEndpoint, parse_user_model
from app.timeutil import isoformat

router = APIRouter()

ACTIVE_OR_SUCCESS = ("queued", "analyzing", "succeeded")
RETRYABLE = ("failed", "undetermined", "rejected")


def _new_task_id() -> str:
    return "t_" + secrets.token_hex(8)


def _task_payload(row, *, include_result: bool) -> dict:
    payload = {
        "taskId": row["id"],
        "status": row["status"],
        "uploadId": row["upload_id"],
        "imageUrl": image_url_for(row["upload_id"]),
        "createdAt": row["created_at"],
        "errorMessage": row["error_message"],
    }
    if include_result and row["status"] == "succeeded" and row["result_json"]:
        result = json.loads(row["result_json"])
        payload.update(
            {
                "score": result.get("score"),
                "scoreLabel": result.get("scoreLabel"),
                "summary": result.get("summary"),
                "dimensions": result.get("dimensions"),
                "outfitItems": result.get("outfitItems"),
                "highlights": result.get("highlights"),
                "suggestions": result.get("suggestions"),
                "occasion": result.get("occasion"),
                "confidence": result.get("confidence"),
                "disclaimer": result.get("disclaimer"),
            }
        )
    return payload


def _get_upload(upload_id: str, user_id: str):
    with db_session() as conn:
        return conn.execute(
            "SELECT * FROM uploads WHERE id = ? AND user_id = ?",
            (upload_id, user_id),
        ).fetchone()


def _latest_task_for_upload(upload_id: str, user_id: str):
    with db_session() as conn:
        return conn.execute(
            """
            SELECT * FROM tasks
            WHERE upload_id = ? AND user_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (upload_id, user_id),
        ).fetchone()


@router.post("/tasks")
async def create_task(body: TaskCreateRequest, user_id: str = Depends(require_user)):
    upload = _get_upload(body.uploadId, user_id)
    if upload is None or upload["status"] != "uploaded":
        raise ApiError(404, "上传不存在")

    existing = _latest_task_for_upload(body.uploadId, user_id)
    if existing is not None and existing["status"] in ACTIVE_OR_SUCCESS:
        return JSONResponse(status_code=200, content=_task_payload(existing, include_result=False))
    if existing is not None and existing["status"] in ("queued", "analyzing"):
        return JSONResponse(status_code=200, content=_task_payload(existing, include_result=False))

    endpoint: ModelEndpoint | None = None
    if body.modelApi is not None:
        endpoint = parse_user_model(body.modelApi.baseUrl, body.modelApi.apiKey, body.modelApi.model)
    elif not settings.has_deepseek_key():
        raise ApiError(503, "未配置模型密钥，无法开始分析")

    with db_session() as conn:
        queued_count = conn.execute(
            "SELECT COUNT(*) AS n FROM tasks WHERE status = 'queued'"
        ).fetchone()["n"]
    if int(queued_count) >= settings.max_queued_tasks:
        raise ApiError(429, "当前排队人多，稍后再试")

    ensure_quota_available(user_id)

    is_retry = existing is not None and existing["status"] in RETRYABLE
    task_id = _new_task_id()
    created_at = isoformat()
    quota_charged = 0 if is_retry else 1
    quota_day = None
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO tasks (
                id, user_id, upload_id, status, result_json, error_message,
                attempt_count, quota_charged, quota_day, created_at, updated_at, finished_at
            ) VALUES (?, ?, ?, 'queued', NULL, NULL, 0, ?, ?, ?, ?, NULL)
            """,
            (task_id, user_id, body.uploadId, quota_charged, quota_day, created_at, created_at),
        )
    if not is_retry:
        quota_day = increment_quota(user_id)
        with db_session() as conn:
            conn.execute(
                "UPDATE tasks SET quota_day = ? WHERE id = ?",
                (quota_day, task_id),
            )

    schedule_task(task_id, endpoint)
    payload = {
        "taskId": task_id,
        "status": "queued",
        "uploadId": body.uploadId,
        "createdAt": created_at,
    }
    return JSONResponse(status_code=202, content=payload)


@router.get("/tasks/{task_id}")
async def get_task(task_id: str, user_id: str = Depends(require_user)) -> dict:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND user_id = ?",
            (task_id, user_id),
        ).fetchone()
    if row is None:
        raise ApiError(404, "任务不存在")
    return _task_payload(row, include_result=True)
