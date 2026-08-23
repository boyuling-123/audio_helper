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


def _get_dashscope_base_url() -> str:
    return (settings.get("BAILIAN_BASE_URL") or "https://dashscope.aliyuncs.com").rstrip("/")


def _get_asr_url() -> str:
    return f"{_get_dashscope_base_url()}/api/v1/services/aigc/multimodal-generation/generation"


def _get_api_key() -> str:
    api_key = (settings.get("DASHSCOPE_API_KEY") or settings.get("BAILIAN_API_KEY") or "").strip()
    if not api_key:
        logger.error("【语音识别】失败：未配置 DASHSCOPE_API_KEY")
        raise ValueError("语音识别服务未配置，请稍后再试")
    return api_key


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
            "【语音识别】失败：百炼 ASR 返回错误，code=%s，message=%s",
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

    logger.error("【语音识别】失败：百炼 ASR 未返回有效识别文本，响应=%r", data)
    raise ValueError("未识别到有效语音，请说清楚一些后重试")


async def transcribe_audio(
    audio_bytes: bytes,
    filename: str = "recording.webm",
    content_type: str | None = None,
) -> str:
    if not audio_bytes:
        logger.error("【语音识别】失败：收到空音频文件")
        raise ValueError("音频文件为空，请重新录音")

    if len(audio_bytes) > MAX_AUDIO_BYTES:
        logger.error("【语音识别】失败：音频文件过大，大小=%s 字节", len(audio_bytes))
        raise ValueError("音频文件过大，请控制在 1 分钟以内")

    api_key = _get_api_key()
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
            response.raise_for_status()
            response_data = response.json()
    except httpx.TimeoutException as exc:
        logger.error("【语音识别】失败：百炼 ASR 请求超时，错误=%s", exc)
        raise ValueError("语音识别服务连接超时，请稍后再试") from exc
    except httpx.HTTPStatusError as exc:
        logger.error(
            "【语音识别】失败：百炼 ASR HTTP 异常，status=%s，body=%s",
            exc.response.status_code,
            exc.response.text,
        )
        raise ValueError("语音识别服务暂时不可用，请稍后再试") from exc
    except httpx.RequestError as exc:
        logger.error("【语音识别】失败：百炼 ASR 网络异常，错误=%s", exc)
        raise ValueError("无法连接语音识别服务，请检查网络后重试") from exc

    text = _extract_text_from_response(response_data)
    logger.info("【语音识别】审核通过，识别文字=%r", text)
    return text
