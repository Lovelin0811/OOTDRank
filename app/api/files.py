from fastapi import APIRouter
from fastapi.responses import FileResponse

from app.services.storage import resolve_ticket

router = APIRouter()


@router.get("/files/{ticket}")
async def get_file(ticket: str):
    path = resolve_ticket(ticket)
    return FileResponse(path, media_type="image/jpeg")
