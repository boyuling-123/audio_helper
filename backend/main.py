from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import aiofiles
import httpx
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from schemas import AsrResponse, ExtractRequest, ExtractResponse
from services.asr import transcribe_audio
from services.extract import extract_meetup_info

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)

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
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    suffix = Path(file.filename or "recording.webm").suffix or ".webm"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    filename = f"{timestamp}{suffix}"
    dest = STORAGE_DIR / filename

    async with aiofiles.open(dest, "wb") as out_file:
        content = await file.read()
        await out_file.write(content)

    return {"success": True, "filename": filename}


@app.post("/asr", response_model=AsrResponse)
async def asr(file: UploadFile) -> AsrResponse:
    audio_bytes = await file.read()
    filename = file.filename or "recording.webm"
    content_type = file.content_type

    try:
        text = await transcribe_audio(audio_bytes, filename, content_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        logging.getLogger(__name__).exception("调用百炼 ASR 时发生网络错误")
        raise HTTPException(
            status_code=502,
            detail="语音识别服务暂时不可用，请稍后重试",
        ) from exc

    return AsrResponse(text=text)


@app.post("/extract", response_model=ExtractResponse)
async def extract(request: ExtractRequest) -> ExtractResponse:
    text = request.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="请输入有效的识别文字")

    try:
        extracted = await extract_meetup_info(text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        logging.getLogger(__name__).exception("调用 DeepSeek 时发生网络错误")
        raise HTTPException(
            status_code=502,
            detail="信息提取服务暂时不可用，请稍后重试",
        ) from exc

    return ExtractResponse(**extracted)


if __name__ == "__main__":
    import uvicorn

    port = int(settings.get("BACKEND_PORT") or 8003)
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
