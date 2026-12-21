from __future__ import annotations

from fastapi import APIRouter

from app.errors import ApiError
from app.schemas.api import LoginRequest
from app.services.auth import get_or_create_wechat_user, issue_session
from app.services.wechat import exchange_code_for_openid

router = APIRouter()


@router.post("/auth/login")
async def wechat_login(body: LoginRequest) -> dict:
    code = body.code.strip()
    if not code:
        raise ApiError(400, "缺少微信登录凭证")
    openid = await exchange_code_for_openid(code)
    user_id = get_or_create_wechat_user(openid)
    token, expires_in = issue_session(user_id)
    return {
        "token": token,
        "expiresIn": expires_in,
        "userId": user_id,
    }
