"""Read runtime settings from environment variables only."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


def _optional_int(name: str) -> int | None:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return None
    return int(raw)


def _int(name: str, default: int) -> int:
    value = _optional_int(name)
    return default if value is None else value


@dataclass(frozen=True)
class Settings:
    app_env: str
    data_dir: Path
    public_base_url: str
    max_upload_bytes: int
    analyze_image_max_edge: int
    analyze_image_max_bytes: int
    file_ticket_ttl_seconds: int
    daily_analyze_limit: int | None
    analyze_concurrency: int
    max_queued_tasks: int
    rate_limit_retry_wait_seconds: float
    deepseek_api_key: str
    deepseek_base_url: str
    deepseek_model: str
    deepseek_timeout_seconds: float
    deepseek_max_tokens: int
    wechat_app_id: str
    wechat_app_secret: str
    token_ttl_seconds: int
    local_user_id: str = "local"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "ootd.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def tmp_dir(self) -> Path:
        return self.data_dir / "tmp"

    def has_deepseek_key(self) -> bool:
        return bool(self.deepseek_api_key.strip())

    def has_wechat_app_id(self) -> bool:
        return bool(self.wechat_app_id.strip())

    def has_wechat_secret(self) -> bool:
        return bool(self.wechat_app_secret.strip())


def load_settings() -> Settings:
    data_dir = Path(os.getenv("DATA_DIR", str(ROOT_DIR / "data"))).expanduser()
    if not data_dir.is_absolute():
        data_dir = (ROOT_DIR / data_dir).resolve()
    return Settings(
        app_env=os.getenv("APP_ENV", "local"),
        data_dir=data_dir,
        public_base_url=os.getenv("PUBLIC_BASE_URL", "https://example.invalid/ootd").rstrip("/"),
        max_upload_bytes=_int("MAX_UPLOAD_BYTES", 10 * 1024 * 1024),
        analyze_image_max_edge=_int("ANALYZE_IMAGE_MAX_EDGE", 1600),
        analyze_image_max_bytes=_int("ANALYZE_IMAGE_MAX_BYTES", 2 * 1024 * 1024),
        file_ticket_ttl_seconds=_int("FILE_TICKET_TTL_SECONDS", 600),
        daily_analyze_limit=_optional_int("DAILY_ANALYZE_LIMIT"),
        analyze_concurrency=max(1, _int("ANALYZE_CONCURRENCY", 2)),
        max_queued_tasks=max(1, _int("MAX_QUEUED_TASKS", 10)),
        rate_limit_retry_wait_seconds=float(os.getenv("RATE_LIMIT_RETRY_WAIT_SECONDS", "2")),
        deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", ""),
        deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/"),
        deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
        deepseek_timeout_seconds=float(os.getenv("DEEPSEEK_TIMEOUT_SECONDS", "60")),
        deepseek_max_tokens=_int("DEEPSEEK_MAX_TOKENS", 4096),
        wechat_app_id=os.getenv("WECHAT_APP_ID", "your-wechat-app-id").strip(),
        wechat_app_secret=os.getenv("WECHAT_APP_SECRET", ""),
        token_ttl_seconds=max(60, _int("TOKEN_TTL_SECONDS", 7200)),
    )


settings = load_settings()
