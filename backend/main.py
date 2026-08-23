from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import aiofiles
from fastapi import FastAPI, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from config import settings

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


if __name__ == "__main__":
    import uvicorn

    port = int(settings.get("BACKEND_PORT") or 8003)
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
