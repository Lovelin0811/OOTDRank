"""Validate a user-supplied model endpoint. Keys stay in memory only."""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

from app.config import settings
from app.errors import ApiError

_BASE_URL_MAX = 300
_API_KEY_MAX = 512
_MODEL_MAX = 128
_MODEL_RE = re.compile(r"^[A-Za-z0-9._:/-]+$")
_BLOCKED_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
}


@dataclass(frozen=True)
class ModelEndpoint:
    base_url: str
    api_key: str
    model: str
    include_thinking: bool


def server_endpoint() -> ModelEndpoint:
    return ModelEndpoint(
        base_url=settings.deepseek_base_url,
        api_key=settings.deepseek_api_key,
        model=settings.deepseek_model,
        include_thinking=True,
    )


def parse_user_model(base_url: str, api_key: str, model: str) -> ModelEndpoint:
    url = _normalize_base_url(base_url)
    key = api_key.strip()
    name = model.strip()
    if not key or len(key) > _API_KEY_MAX or any(ch in key for ch in "\r\n"):
        raise ApiError(400, "模型配置不完整，请检查接口地址、密钥和模型名")
    if not name or len(name) > _MODEL_MAX or not _MODEL_RE.match(name):
        raise ApiError(400, "模型配置不完整，请检查接口地址、密钥和模型名")
    _assert_safe_base_url(url)
    return ModelEndpoint(
        base_url=url,
        api_key=key,
        model=name,
        include_thinking=False,
    )


def assert_user_endpoint_safe(endpoint: ModelEndpoint) -> None:
    if endpoint.include_thinking:
        return
    _assert_safe_base_url(endpoint.base_url)


def _normalize_base_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url or len(url) > _BASE_URL_MAX:
        raise ApiError(400, "模型接口地址不正确")
    url = url.rstrip("/")
    lowered = url.lower()
    if lowered.endswith("/chat/completions"):
        url = url[: -len("/chat/completions")].rstrip("/")
    return url


def _assert_safe_base_url(url: str) -> None:
    parsed = urlparse(url)
    scheme = (parsed.scheme or "").lower()
    allow_http = settings.app_env == "local"
    if scheme == "https":
        pass
    elif scheme == "http" and allow_http:
        pass
    else:
        raise ApiError(400, "模型接口地址需要使用 HTTPS")

    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ApiError(400, "模型接口地址不正确")
    if parsed.path not in ("", "/"):
        # Allow a path prefix such as /v1, but reject empty segments that look like traversal.
        if ".." in parsed.path or "//" in parsed.path:
            raise ApiError(400, "模型接口地址不正确")

    hostname = parsed.hostname
    if not hostname:
        raise ApiError(400, "模型接口地址不正确")
    host = hostname.lower().rstrip(".")
    if host in _BLOCKED_HOSTS or host.endswith(".localhost") or host.endswith(".local"):
        if not (allow_http and host in {"localhost", "localhost.localdomain"}):
            raise ApiError(400, "模型接口地址不正确")

    port = parsed.port
    if port is not None and not (1 <= port <= 65535):
        raise ApiError(400, "模型接口地址不正确")

    _assert_resolved_addresses(host, allow_private=allow_http)


def _assert_resolved_addresses(host: str, *, allow_private: bool) -> None:
    try:
        ip = ipaddress.ip_address(host)
        addresses = [ip]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ApiError(400, "模型接口地址无法解析") from exc
        addresses = []
        for info in infos:
            sockaddr = info[4]
            if not sockaddr:
                continue
            try:
                addresses.append(ipaddress.ip_address(sockaddr[0]))
            except ValueError:
                continue
        if not addresses:
            raise ApiError(400, "模型接口地址无法解析")

    for address in addresses:
        if address.is_multicast or address.is_unspecified or address.is_reserved:
            raise ApiError(400, "模型接口地址不正确")
        if str(address) == "169.254.169.254":
            raise ApiError(400, "模型接口地址不正确")
        if allow_private:
            continue
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
        ):
            raise ApiError(400, "模型接口地址不正确")
