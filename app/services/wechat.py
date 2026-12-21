from __future__ import annotations

import asyncio
import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from app.config import settings
from app.errors import ApiError

logger = logging.getLogger("ootd.wechat")

CODE2SESSION_URL = "https://api.weixin.qq.com/sns/jscode2session"
INVALID_CODE_ERRCODES = {40029, 40163, 40226}


def _fetch_code2session(code: str) -> dict:
    query = urllib.parse.urlencode(
        {
            "appid": settings.wechat_app_id,
            "secret": settings.wechat_app_secret,
            "js_code": code,
            "grant_type": "authorization_code",
        }
    )
    request = urllib.request.Request(
        CODE2SESSION_URL + "?" + query,
        method="GET",
        headers={"Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read()
    except TimeoutError as exc:
        logger.info("wechat login timed out")
        raise ApiError(503, "微信登录暂时不可用") from exc
    except urllib.error.URLError as exc:
        logger.info("wechat login failed: %s", type(exc).__name__)
        raise ApiError(503, "微信登录暂时不可用") from exc

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        logger.info("wechat login response invalid")
        raise ApiError(503, "微信登录暂时不可用") from exc
    if not isinstance(payload, dict):
        logger.info("wechat login response shape invalid")
        raise ApiError(503, "微信登录暂时不可用")
    return payload


async def exchange_code_for_openid(code: str) -> str:
    if not settings.has_wechat_app_id() or not settings.has_wechat_secret():
        raise ApiError(503, "未配置微信登录密钥，无法登录")

    payload = await asyncio.to_thread(_fetch_code2session, code)

    errcode = payload.get("errcode") or 0
    try:
        errcode = int(errcode)
    except (TypeError, ValueError):
        errcode = -1

    if errcode:
        logger.info("wechat login errcode=%s", errcode)
        if errcode in INVALID_CODE_ERRCODES:
            raise ApiError(401, "微信登录凭证无效，请重试")
        raise ApiError(503, "微信登录暂时不可用")

    openid = payload.get("openid")
    if not isinstance(openid, str) or not openid.strip():
        logger.info("wechat login missing openid")
        raise ApiError(503, "微信登录暂时不可用")
    return openid.strip()
