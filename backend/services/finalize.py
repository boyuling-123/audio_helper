from __future__ import annotations

import logging
from typing import Any

import httpx

from config import settings
from services.tts import audio_to_base64, synthesize_speech

logger = logging.getLogger(__name__)

DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-v4-flash"

FINALIZE_SYSTEM_PROMPT = """你是语音碰面助手。根据用户两地地址、中点位置和附近推荐地点，生成一句自然、口语化的中文播报语，适合直接朗读。

要求：
1. 只输出一句话，不要列表、不要 JSON、不要引号
2. 长度控制在 150 字以内
3. 必须提到中点附近碰面，并推荐第一家地点的名称和地址
4. 语气自然亲切，例如：你们中间的位置在XX附近，推荐XX咖啡店，地址在XX"""


def _build_finalize_user_prompt(payload: dict[str, Any]) -> str:
    midpoint = payload["midpoint"]
    pois = payload["pois"]
    top_poi = pois[0] if pois else {"name": "附近地点", "address": "暂无地址"}

    return (
        f"我的地址：{payload.get('address_a') or '未提供'}\n"
        f"朋友地址：{payload.get('address_b') or '未提供'}\n"
        f"碰面类型：{payload.get('category') or '未提供'}\n"
        f"中点坐标：经度 {midpoint['lng']}，纬度 {midpoint['lat']}\n"
        f"推荐地点：{top_poi['name']}\n"
        f"地点地址：{top_poi['address']}\n"
        "请生成一句适合语音播报的推荐语。"
    )


async def generate_reply_text(payload: dict[str, Any]) -> str:
    api_key = (settings.get("DEEPSEEK_API_KEY") or "").strip()
    if not api_key:
        logger.error("【结果整理】失败：未配置 DEEPSEEK_API_KEY")
        raise ValueError("结果整理服务未配置，请稍后再试")

    request_payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": FINALIZE_SYSTEM_PROMPT},
            {"role": "user", "content": _build_finalize_user_prompt(payload)},
        ],
        "temperature": 0.4,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(DEEPSEEK_API_URL, json=request_payload, headers=headers)
            response.raise_for_status()
            body = response.json()
    except httpx.TimeoutException as exc:
        logger.error("【结果整理】失败：DeepSeek 请求超时，错误=%s", exc)
        raise ValueError("结果整理服务连接超时，请稍后再试") from exc
    except httpx.HTTPStatusError as exc:
        logger.error(
            "【结果整理】失败：DeepSeek HTTP 异常，status=%s，body=%s",
            exc.response.status_code,
            exc.response.text,
        )
        raise ValueError("结果整理服务暂时不可用，请稍后再试") from exc
    except httpx.RequestError as exc:
        logger.error("【结果整理】失败：DeepSeek 网络异常，错误=%s", exc)
        raise ValueError("无法连接结果整理服务，请检查网络后重试") from exc

    try:
        reply_text = str(body["choices"][0]["message"]["content"]).strip()
    except (KeyError, IndexError, TypeError) as exc:
        logger.error("【结果整理】失败：DeepSeek 响应结构异常，body=%r", body)
        raise ValueError("结果整理服务返回异常，请稍后再试") from exc

    if not reply_text:
        logger.error("【结果整理】失败：DeepSeek 返回空播报语")
        raise ValueError("暂时无法生成播报语，请稍后再试")

    logger.info("【结果整理】审核通过，播报语=%r", reply_text)
    return reply_text


async def finalize_meetup_result(payload: dict[str, Any]) -> dict[str, str]:
    if not payload.get("pois"):
        logger.error("【结果播报】失败：地点列表为空，无法生成播报")
        raise ValueError("没有可推荐的地点，无法生成播报")

    reply_text = await generate_reply_text(payload)
    audio_bytes, audio_mime = await synthesize_speech(reply_text)

    return {
        "reply_text": reply_text,
        "audio_base64": audio_to_base64(audio_bytes),
        "audio_mime": audio_mime,
    }
