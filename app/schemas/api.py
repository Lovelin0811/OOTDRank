from pydantic import BaseModel, Field


class TaskCreateRequest(BaseModel):
    uploadId: str = Field(min_length=1)


class LoginRequest(BaseModel):
    code: str = Field(min_length=1)
