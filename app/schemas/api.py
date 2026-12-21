from pydantic import BaseModel, Field


class UserModelApi(BaseModel):
    baseUrl: str = Field(min_length=1, max_length=300)
    apiKey: str = Field(min_length=1, max_length=512, repr=False)
    model: str = Field(min_length=1, max_length=128)


class TaskCreateRequest(BaseModel):
    uploadId: str = Field(min_length=1)
    modelApi: UserModelApi | None = None


class LoginRequest(BaseModel):
    code: str = Field(min_length=1)
