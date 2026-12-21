from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from app.config import settings
from app.db.session import db_session
from app.errors import ApiError
from app.services.deepseek import DeepSeekError, analyze_image
from app.services.quota import refund_task_quota
from app.services.storage import read_bytes
from app.services.user_model import ModelEndpoint
from app.services.validate import ModelResultError, parse_model_json, validate_model_result
from app.timeutil import isoformat

logger = logging.getLogger("ootd.analyze")

USER_FAILED = "分析失败，请稍后重试"
USER_UNDETERMINED = "照片里看不清穿搭，请尽量全身、光线正常后重拍"
USER_REJECTED = "这张图片暂时无法分析"
USER_MODEL_AUTH = "自己配置的模型密钥无效，请到设置模型里检查"

_semaphore: asyncio.Semaphore | None = None
_running: set[str] = set()
_background_tasks: set[asyncio.Task] = set()


def _sem() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.analyze_concurrency)
    return _semaphore


def fail_interrupted_tasks() -> None:
    now = isoformat()
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id FROM tasks WHERE status IN ('queued', 'analyzing')"
        ).fetchall()
        conn.execute(
            """
            UPDATE tasks
            SET status = 'failed',
                error_message = ?,
                updated_at = ?,
                finished_at = ?
            WHERE status IN ('queued', 'analyzing')
            """,
            (USER_FAILED, now, now),
        )
    for row in rows:
        refund_task_quota(str(row["id"]))


def _update_task(task_id: str, **fields: Any) -> None:
    fields["updated_at"] = isoformat()
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [task_id]
    with db_session() as conn:
        conn.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", values)


def _load_task_image(task_id: str) -> bytes:
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT t.id, t.status, u.rel_path, u.status AS upload_status
            FROM tasks t
            JOIN uploads u ON u.id = t.upload_id
            WHERE t.id = ?
            """,
            (task_id,),
        ).fetchone()
    if row is None or row["upload_status"] != "uploaded":
        raise ApiError(404, "任务不存在")
    return read_bytes(row["rel_path"])


async def _call_once(jpeg: bytes, endpoint: ModelEndpoint | None):
    return await analyze_image(jpeg, endpoint)


async def run_task(task_id: str, endpoint: ModelEndpoint | None = None) -> None:
    if task_id in _running:
        return
    _running.add(task_id)
    try:
        async with _sem():
            _update_task(task_id, status="analyzing")
            jpeg = _load_task_image(task_id)
            attempt = 0
            last_kind = "unknown"
            while attempt < 2:
                attempt += 1
                _update_task(task_id, attempt_count=attempt)
                try:
                    result = await _call_once(jpeg, endpoint)
                except DeepSeekError as exc:
                    last_kind = exc.kind
                    logger.info("task %s model error kind=%s attempt=%s", task_id, exc.kind, attempt)
                    if exc.kind == "rate_limit" and attempt == 1:
                        await asyncio.sleep(settings.rate_limit_retry_wait_seconds)
                        continue
                    if exc.retryable and attempt == 1:
                        continue
                    if endpoint is not None and exc.kind == "auth":
                        _finish(task_id, "failed", error_message=USER_MODEL_AUTH, result_json=None)
                        return
                    _finish_failed(task_id)
                    return

                if result.refused:
                    _finish(task_id, "rejected", error_message=USER_REJECTED)
                    return

                try:
                    parsed = parse_model_json(result.content)
                    validated = validate_model_result(parsed)
                except ModelResultError as exc:
                    logger.info("task %s json validation failed attempt=%s err=%s", task_id, attempt, exc)
                    last_kind = "invalid_json"
                    if attempt == 1:
                        continue
                    _finish_failed(task_id)
                    return

                if not validated["analyzable"]:
                    _finish(
                        task_id,
                        "undetermined",
                        error_message=USER_UNDETERMINED,
                        result_json=json.dumps(validated, ensure_ascii=False),
                    )
                    return

                _finish(
                    task_id,
                    "succeeded",
                    result_json=json.dumps(validated, ensure_ascii=False),
                    error_message=None,
                )
                return

            logger.info("task %s exhausted retries kind=%s", task_id, last_kind)
            _finish_failed(task_id)
    except Exception:
        logger.info("task %s unexpected failure", task_id)
        _finish_failed(task_id)
    finally:
        _running.discard(task_id)


def _finish_failed(task_id: str) -> None:
    _finish(task_id, "failed", error_message=USER_FAILED, result_json=None)


def _finish(
    task_id: str,
    status: str,
    *,
    error_message: str | None = None,
    result_json: str | None = None,
) -> None:
    now = isoformat()
    _update_task(
        task_id,
        status=status,
        error_message=error_message,
        result_json=result_json,
        finished_at=now,
    )
    if status in {"failed", "undetermined"}:
        refund_task_quota(task_id)


def schedule_task(task_id: str, endpoint: ModelEndpoint | None = None) -> None:
    task = asyncio.create_task(run_task(task_id, endpoint))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)
