from pydantic import BaseModel, Field


class ExtractRequest(BaseModel):
    text: str = Field(..., min_length=1, description="用户语音识别后的原文")


class ExtractResponse(BaseModel):
    success: bool = True
    address_a: str
    address_b: str
    category: str


class AsrResponse(BaseModel):
    text: str
