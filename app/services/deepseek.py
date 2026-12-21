from __future__ import annotations

import base64
import logging
from dataclasses import dataclass

import httpx

from app.config import settings
from app.errors import ApiError
from app.schemas.model import SYSTEM_PROMPT, USER_PROMPT
from app.services.user_model import ModelEndpoint, assert_user_endpoint_safe, server_endpoint

logger = logging.getLogger("ootd.deepseek")


class DeepSeekError(Exception):
    def __init__(self, kind: str, retryable: bool) -> None:
        self.kind = kind
        self.retryable = retryable
        super().__init__(kind)


@dataclass
class DeepSeekResponse:
    content: str
    finish_reason: str | None
    refused: bool


def _classify_status(status_code: int) -> DeepSeekError:
    if status_code in {401, 403}:
        return DeepSeekError("auth", retryable=False)
    if status_code == 402:
        return DeepSeekError("balance", retryable=False)
    if status_code == 429:
        return DeepSeekError("rate_limit", retryable=True)
    if status_code in {408, 500, 502, 503, 504}:
        return DeepSeekError("upstream", retryable=True)
    if status_code == 400:
        return DeepSeekError("invalid_request", retryable=False)
    return DeepSeekError("upstream", retryable=True)


def _looks_like_refusal(content: str, finish_reason: str | None, message: dict) -> bool:
    if finish_reason in {"content_filter", "safety"}:
        return True
    if message.get("refusal"):
        return True
    lowered = content.lower()
    markers = ("content safety", "blocked image", "内容安全", "无法分析这张图片")
    return any(marker in lowered for marker in markers) and len(content) < 400


async def analyze_image(jpeg_bytes: bytes, endpoint: ModelEndpoint | None = None) -> DeepSeekResponse:
    target = endpoint or server_endpoint()
    if not target.api_key.strip():
        raise DeepSeekError("missing_key", retryable=False)
    try:
        assert_user_endpoint_safe(target)
    except ApiError as exc:
        logger.info("user model endpoint rejected")
        raise DeepSeekError("invalid_request", retryable=False) from exc

    encoded = base64.b64encode(jpeg_bytes).decode("ascii")
    payload = {
        "model": target.model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": USER_PROMPT},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{encoded}",
                            "detail": "high",
                        },
                    },
                ],
            },
        ],
        "response_format": {"type": "json_object"},
        "max_tokens": settings.deepseek_max_tokens,
    }
    if target.include_thinking:
        payload["thinking"] = {"type": "disabled"}
    headers = {
        "Authorization": f"Bearer {target.api_key}",
        "Content-Type": "application/json",
    }
    url = f"{target.base_url}/chat/completions"
    timeout = httpx.Timeout(settings.deepseek_timeout_seconds)

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as exc:
        logger.info("deepseek call timed out")
        raise DeepSeekError("timeout", retryable=True) from exc
    except httpx.HTTPError as exc:
        logger.info("deepseek call failed: %s", type(exc).__name__)
        raise DeepSeekError("network", retryable=True) from exc

    if response.status_code >= 400:
        logger.info("deepseek http status %s", response.status_code)
        raise _classify_status(response.status_code)

    try:
        body = response.json()
        choice = body["choices"][0]
        message = choice.get("message") or {}
        content = message.get("content") or ""
        finish_reason = choice.get("finish_reason")
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        logger.info("deepseek response shape invalid")
        raise DeepSeekError("bad_response", retryable=True) from exc

    refused = _looks_like_refusal(str(content), finish_reason, message)
    return DeepSeekResponse(content=str(content), finish_reason=finish_reason, refused=refused)
