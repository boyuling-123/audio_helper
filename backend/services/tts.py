from __future__ import annotations

from __future__ import annotations

import base64
import logging

import httpx

from config import settings

logger = logging.getLogger(__name__)

TTS_MODEL = "qwen3-tts-flash"
TTS_VOICE = "Cherry"
TTS_LANGUAGE = "Chinese"


def _get_dashscope_base_url() -> str:
    return (settings.get("BAILIAN_BASE_URL") or "https://dashscope.aliyuncs.com").rstrip("/")


def _get_tts_url() -> str:
    return f"{_get_dashscope_base_url()}/api/v1/services/aigc/multimodal-generation/generation"


def _get_api_key() -> str:
    api_key = (settings.get("DASHSCOPE_API_KEY") or settings.get("BAILIAN_API_KEY") or "").strip()
    if not api_key:
        logger.error("【语音播报】失败：未配置 DASHSCOPE_API_KEY")
        raise ValueError("语音播报服务未配置，请稍后再试")
    return api_key


def _extract_audio_url(data: dict) -> str:
    if data.get("code"):
        logger.error(
            "【语音播报】失败：百炼 TTS 返回错误，code=%s，message=%s",
            data.get("code"),
            data.get("message"),
        )
        raise ValueError("语音播报失败，请稍后再试")

    output = data.get("output") or {}
    audio = output.get("audio") or {}
    audio_url = audio.get("url")
    if audio_url:
        return str(audio_url)

    logger.error("【语音播报】失败：百炼 TTS 响应缺少音频 URL，响应=%r", data)
    raise ValueError("语音播报失败，请稍后再试")


async def synthesize_speech(text: str) -> tuple[bytes, str]:
    api_key = _get_api_key()
    payload = {
        "model": TTS_MODEL,
        "input": {
            "text": text,
            "voice": TTS_VOICE,
            "language_type": TTS_LANGUAGE,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=120.0, trust_env=False) as client:
            response = await client.post(
                _get_tts_url(),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            response_data = response.json()
            audio_url = _extract_audio_url(response_data)

            audio_response = await client.get(audio_url)
            audio_response.raise_for_status()
            audio_bytes = audio_response.content
    except httpx.TimeoutException as exc:
        logger.error("【语音播报】失败：百炼 TTS 请求超时，错误=%s", exc)
        raise ValueError("语音播报服务连接超时，请稍后再试") from exc
    except httpx.HTTPStatusError as exc:
        logger.error(
            "【语音播报】失败：百炼 TTS HTTP 异常，status=%s，body=%s",
            exc.response.status_code,
            exc.response.text,
        )
        raise ValueError("语音播报服务暂时不可用，请稍后再试") from exc
    except httpx.RequestError as exc:
        logger.error("【语音播报】失败：百炼 TTS 网络异常，错误=%s", exc)
        raise ValueError("无法连接语音播报服务，请检查网络后重试") from exc

    if not audio_bytes:
        logger.error("【语音播报】失败：下载到的音频为空")
        raise ValueError("语音播报失败，请稍后再试")

    mime_type = "audio/mpeg"
    logger.info("【语音播报】审核通过，音频大小=%s 字节", len(audio_bytes))
    return audio_bytes, mime_type


def audio_to_base64(audio_bytes: bytes) -> str:
    return base64.b64encode(audio_bytes).decode("ascii")
