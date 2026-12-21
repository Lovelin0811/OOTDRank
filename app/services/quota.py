from __future__ import annotations

from app.config import settings
from app.db.session import db_session
from app.errors import ApiError
from app.timeutil import today_beijing


def require_limit_configured() -> int:
    if settings.daily_analyze_limit is None:
        raise ApiError(503, "每日分析次数未配置，请先设置 DAILY_ANALYZE_LIMIT")
    if settings.daily_analyze_limit < 0:
        raise ApiError(503, "每日分析次数配置无效")
    return settings.daily_analyze_limit


def used_today(user_id: str) -> int:
    day = today_beijing()
    with db_session() as conn:
        row = conn.execute(
            "SELECT used_count FROM quota_daily WHERE user_id = ? AND day = ?",
            (user_id, day),
        ).fetchone()
    return int(row["used_count"]) if row else 0


def ensure_quota_available(user_id: str) -> None:
    limit = require_limit_configured()
    if used_today(user_id) >= limit:
        raise ApiError(429, "今日分析次数已用完")


def increment_quota(user_id: str) -> str:
    day = today_beijing()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO quota_daily (user_id, day, used_count)
            VALUES (?, ?, 1)
            ON CONFLICT(user_id, day) DO UPDATE SET used_count = used_count + 1
            """,
            (user_id, day),
        )
    return day


def refund_task_quota(task_id: str) -> None:
    with db_session() as conn:
        row = conn.execute(
            "SELECT user_id, quota_charged, quota_day FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        if row is None or int(row["quota_charged"] or 0) != 1:
            return
        conn.execute(
            "UPDATE tasks SET quota_charged = 0 WHERE id = ?",
            (task_id,),
        )
        user_id = str(row["user_id"])
        day = row["quota_day"] or today_beijing()
        conn.execute(
            """
            UPDATE quota_daily
            SET used_count = CASE WHEN used_count > 0 THEN used_count - 1 ELSE 0 END
            WHERE user_id = ? AND day = ?
            """,
            (user_id, day),
        )
