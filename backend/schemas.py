from pydantic import BaseModel, Field
from typing import List, Optional


class ExtractRequest(BaseModel):
    text: str = Field(..., min_length=1, description="待提取的语音识别文字")


class ExtractResult(BaseModel):
    address_a: str
    address_b: str
    category: str


class ExtractResponse(BaseModel):
    success: bool
    data: Optional[ExtractResult] = None
    message: Optional[str] = None


class AsrResponse(BaseModel):
    success: bool
    text: Optional[str] = None
    message: Optional[str] = None


class SearchRequest(BaseModel):
    address_a: str = Field(..., min_length=1, description="我的地址")
    address_b: str = Field(..., min_length=1, description="朋友的地址")
    category: str = Field(..., min_length=1, description="碰面类型")


class Midpoint(BaseModel):
    lng: float
    lat: float


class PoiItem(BaseModel):
    name: str
    address: str


class SearchData(BaseModel):
    midpoint: Midpoint
    pois: List[PoiItem]


class SearchResponse(BaseModel):
    success: bool
    data: Optional[SearchData] = None
    message: Optional[str] = None


class FinalizeRequest(BaseModel):
    midpoint: Midpoint
    pois: List[PoiItem]
    address_a: Optional[str] = None
    address_b: Optional[str] = None
    category: Optional[str] = None


class FinalizeData(BaseModel):
    reply_text: str
    audio_base64: str
    audio_mime: str = "audio/mpeg"


class FinalizeResponse(BaseModel):
    success: bool
    data: Optional[FinalizeData] = None
    message: Optional[str] = None
