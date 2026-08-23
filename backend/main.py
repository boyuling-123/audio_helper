from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import aiofiles
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from schemas import (
    AsrResponse,
    ExtractRequest,
    ExtractResponse,
    ExtractResult,
    FinalizeData,
    FinalizeRequest,
    FinalizeResponse,
    SearchData,
    SearchRequest,
    SearchResponse,
)
from services.amap import search_meetup_places
from services.asr import transcribe_audio
from services.extract import extract_meetup_info
from services.finalize import finalize_meetup_result

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)

logger = logging.getLogger(__name__)

app = FastAPI(title="语音约碰面后端")

STORAGE_DIR = Path(__file__).resolve().parent / "storage"

CORS_ORIGINS = [
    "http://localhost:5175",
    "http://127.0.0.1:5175",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> str:
    return "语音约碰面后端已启动"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/upload")
async def upload_audio(file: UploadFile) -> dict[str, Any]:
    logger.info("【上传】收到音频文件，原始文件名=%s", file.filename)
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    suffix = Path(file.filename or "recording.webm").suffix or ".webm"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"{timestamp}{suffix}"
    dest = STORAGE_DIR / filename

    content = await file.read()
    if not content:
        logger.error("【上传】审核失败：音频文件为空")
        raise HTTPException(status_code=400, detail="音频文件为空，请重新录音")

    async with aiofiles.open(dest, "wb") as out_file:
        await out_file.write(content)

    logger.info("【上传】审核通过，已保存为 %s，大小=%s 字节", filename, len(content))
    return {"success": True, "filename": filename}


@app.post("/asr", response_model=AsrResponse)
async def asr_audio(file: UploadFile) -> AsrResponse:
    audio_bytes = await file.read()
    filename = file.filename or "recording.webm"
    logger.info("【语音识别】开始处理，文件名=%s，大小=%s 字节", filename, len(audio_bytes))

    try:
        text = await transcribe_audio(audio_bytes, filename, file.content_type)
    except ValueError as exc:
        logger.error("【语音识别】审核失败：%s", exc)
        return AsrResponse(success=False, message=str(exc))

    return AsrResponse(success=True, text=text)


@app.post("/extract", response_model=ExtractResponse)
async def extract_info(body: ExtractRequest) -> ExtractResponse:
    text = body.text.strip()
    if not text:
        logger.error("【信息提取】审核失败：输入文字为空")
        raise HTTPException(status_code=400, detail="请先提供要识别的文字")

    logger.info("【信息提取】开始处理，输入文字=%r", text)
    try:
        data = await extract_meetup_info(text)
    except ValueError as exc:
        logger.error("【信息提取】审核失败：%s", exc)
        return ExtractResponse(success=False, message=str(exc))

    return ExtractResponse(
        success=True,
        data=ExtractResult(**data),
    )


@app.post("/search", response_model=SearchResponse)
async def search_places(body: SearchRequest) -> SearchResponse:
    logger.info(
        "【地点搜索】开始处理，address_a=%r，address_b=%r，category=%r",
        body.address_a,
        body.address_b,
        body.category,
    )
    try:
        data = await search_meetup_places(body.address_a, body.address_b, body.category)
    except ValueError as exc:
        logger.error("【地点搜索】审核失败：%s", exc)
        return SearchResponse(success=False, message=str(exc))

    return SearchResponse(
        success=True,
        data=SearchData(**data),
    )


@app.post("/finalize", response_model=FinalizeResponse)
async def finalize_result(body: FinalizeRequest) -> FinalizeResponse:
    logger.info(
        "【结果播报】开始处理，中点=(%s, %s)，地点数量=%s",
        body.midpoint.lng,
        body.midpoint.lat,
        len(body.pois),
    )

    if not body.pois:
        logger.error("【结果播报】审核失败：地点列表为空")
        return FinalizeResponse(success=False, message="没有可推荐的地点，无法生成播报")

    try:
        data = await finalize_meetup_result(body.model_dump())
    except ValueError as exc:
        logger.error("【结果播报】审核失败：%s", exc)
        return FinalizeResponse(success=False, message=str(exc))

    logger.info("【结果播报】审核通过，整条链路完成")
    return FinalizeResponse(
        success=True,
        data=FinalizeData(**data),
    )


if __name__ == "__main__":
    import uvicorn

    port = int(settings.get("BACKEND_PORT") or 8003)
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
