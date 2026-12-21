from datetime import datetime
from zoneinfo import ZoneInfo

BEIJING = ZoneInfo("Asia/Shanghai")


def now_beijing() -> datetime:
    return datetime.now(BEIJING)


def isoformat(dt: datetime | None = None) -> str:
    value = dt or now_beijing()
    if value.tzinfo is None:
        value = value.replace(tzinfo=BEIJING)
    return value.astimezone(BEIJING).isoformat(timespec="seconds")


def today_beijing() -> str:
    return now_beijing().strftime("%Y-%m-%d")
