from __future__ import annotations

import base64
import logging
from pathlib import Path

import httpx

from config import settings

logger = logging.getLogger(__name__)

ASR_MODEL = "qwen3-asr-flash"
MAX_AUDIO_BYTES = 10 * 1024 * 1024

MIME_BY_SUFFIX = {
    ".webm": "audio/webm",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".m4a": "audio/mp4",
    ".flac": "audio/flac",
}


def _get_asr_url() -> str:
    base_url = (settings.get("BAILIAN_BASE_URL") or "https://dashscope.aliyuncs.com").rstrip("/")
    return f"{base_url}/api/v1/services/aigc/multimodal-generation/generation"


def _guess_mime_type(filename: str, content_type: str | None) -> str:
    if content_type:
        mime = content_type.split(";")[0].strip().lower()
        if mime.startswith("audio/"):
            return mime

    suffix = Path(filename or "").suffix.lower()
    return MIME_BY_SUFFIX.get(suffix, "audio/webm")


def _build_audio_data_uri(audio_bytes: bytes, mime_type: str) -> str:
    encoded = base64.b64encode(audio_bytes).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def _extract_text_from_response(data: dict) -> str:
    if data.get("code"):
        logger.error(
            "百炼 ASR 返回错误，code=%s，message=%s",
            data.get("code"),
            data.get("message"),
        )
        raise ValueError("语音识别失败，请稍后重试")

    output = data.get("output")
    if isinstance(output, dict):
        choices = output.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            content = message.get("content") or []
            texts = [
                item.get("text", "")
                for item in content
                if isinstance(item, dict) and item.get("text")
            ]
            text = "".join(texts).strip()
            if text:
                return text

    choices = data.get("choices") or []
    if choices:
        message = choices[0].get("message") or {}
        text = str(message.get("content") or "").strip()
        if text:
            return text

    logger.error("百炼 ASR 未返回有效识别文本，响应：%s", data)
    raise ValueError("未识别到有效语音，请说清楚一些后重试")


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str = "recording.webm",
    content_type: str | None = None,
) -> str:
    api_key = settings.get("BAILIAN_API_KEY") or settings.get("DASHSCOPE_API_KEY")
    if not api_key:
        logger.error("未配置 BAILIAN_API_KEY，无法调用语音识别服务")
        raise ValueError("服务未配置，请联系管理员")

    if not audio_bytes:
        logger.error("收到空音频文件，无法进行语音识别")
        raise ValueError("音频文件为空，请重新录音")

    if len(audio_bytes) > MAX_AUDIO_BYTES:
        logger.error("音频文件过大：%s 字节", len(audio_bytes))
        raise ValueError("音频文件过大，请控制在 1 分钟以内")

    mime_type = _guess_mime_type(filename, content_type)
    audio_data_uri = _build_audio_data_uri(audio_bytes, mime_type)

    payload = {
        "model": ASR_MODEL,
        "input": {
            "messages": [
                {
                    "role": "user",
                    "content": [{"audio": audio_data_uri}],
                }
            ]
        },
        "parameters": {
            "asr_options": {
                "enable_itn": False,
            }
        },
    }

    try:
        async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
            response = await client.post(
                _get_asr_url(),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        logger.exception("调用百炼 ASR 接口失败")
        raise ValueError("语音识别服务暂时不可用，请稍后重试") from exc

    if response.status_code != 200:
        logger.error(
            "百炼 ASR 返回异常状态码 %s，响应内容：%s",
            response.status_code,
            response.text,
        )
        raise ValueError("语音识别服务暂时不可用，请稍后重试")

    try:
        response_data = response.json()
    except ValueError as exc:
        logger.error("百炼 ASR 响应不是合法 JSON：%s", response.text)
        raise ValueError("语音识别失败，请稍后重试") from exc

    text = _extract_text_from_response(response_data)
    if not text:
        logger.error("百炼 ASR 识别结果为空")
        raise ValueError("未识别到有效语音，请说清楚一些后重试")

    return text
