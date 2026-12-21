from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.auth import router as auth_router
from app.api.files import router as files_router
from app.api.tasks import router as tasks_router
from app.api.uploads import router as uploads_router
from app.db.session import close_db, init_db
from app.errors import ApiError, api_error_handler
from app.middleware import UploadBodyLimitMiddleware
from app.services.analyze import fail_interrupted_tasks
from app.services.storage import ensure_dirs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("ootd")

app = FastAPI(title="OOTDRank local backend", docs_url=None, redoc_url=None)
app.add_middleware(UploadBodyLimitMiddleware)
app.add_exception_handler(ApiError, api_error_handler)
app.include_router(auth_router, prefix="/api/v1")
app.include_router(uploads_router, prefix="/api/v1")
app.include_router(tasks_router, prefix="/api/v1")
app.include_router(files_router, prefix="/api/v1")


@app.on_event("startup")
async def on_startup() -> None:
    ensure_dirs()
    init_db()
    fail_interrupted_tasks()
    logger.info("ootd backend started")


@app.on_event("shutdown")
async def on_shutdown() -> None:
    close_db()


@app.get("/api/v1/health")
async def health() -> dict:
    return {"ok": True}


@app.exception_handler(RequestValidationError)
async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"errorMessage": "请求参数不正确"})


@app.exception_handler(StarletteHTTPException)
async def http_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = "请求失败"
    if exc.status_code == 404:
        message = "资源不存在"
    elif exc.status_code == 405:
        message = "请求方法不被允许"
    elif isinstance(exc.detail, str) and exc.detail:
        message = "请求失败"
    return JSONResponse(status_code=exc.status_code, content={"errorMessage": message})


@app.exception_handler(Exception)
async def unhandled_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.info("unhandled error type=%s", type(exc).__name__)
    return JSONResponse(status_code=500, content={"errorMessage": "服务暂时不可用"})
