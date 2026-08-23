from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from config import settings

logger = logging.getLogger(__name__)

DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_MODEL = "deepseek-v4-flash"
DEFAULT_CATEGORY = "咖啡店"

SYSTEM_PROMPT = """你是一个地址信息提取助手。从用户的话中提取两人碰面相关信息。

你必须只输出一个 JSON 对象，不要输出任何其他文字、解释或 markdown 代码块。

输出格式固定为：
{"address_a": "<我的地址>", "address_b": "<朋友的地址>", "category": "<碰面想做什么>"}

规则：
1. address_a 是说话人自己所在或出发的地点（如「我在望京SOHO」中的望京SOHO）
2. address_b 是对方/朋友所在或出发的地点（如「朋友在国贸」中的国贸）
3. category 是碰面想做的事或地点类型，用简短中文，如：咖啡店、餐厅、公园、寺庙、商场
4. 若用户未说明碰面想做什么，category 默认为「咖啡店」
5. 地址保留用户原始表述，不要补充、编造用户未提及的地址
6. 只提取用户明确提到的信息"""


def _strip_json_fence(content: str) -> str:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def validate_extracted_data(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        logger.error("信息提取失败：模型返回不是 JSON 对象，实际类型=%s", type(raw).__name__)
        raise ValueError("信息提取结果格式异常，请换个说法重试")

    missing_fields = [field for field in ("address_a", "address_b", "category") if field not in raw]
    if missing_fields:
        logger.error("信息提取失败：缺少字段 %s", "、".join(missing_fields))
        raise ValueError("未能识别完整信息，请说清楚你在哪、朋友在哪")

    address_a = str(raw["address_a"]).strip()
    address_b = str(raw["address_b"]).strip()
    category = str(raw["category"]).strip() or DEFAULT_CATEGORY

    if not address_a or not address_b:
        logger.error(
            "信息提取失败：地址为空，address_a=%r，address_b=%r",
            address_a,
            address_b,
        )
        raise ValueError("未能识别出两个地址，请说清楚你在哪、朋友在哪")

    return {
        "address_a": address_a,
        "address_b": address_b,
        "category": category,
    }


def parse_model_content(content: str) -> dict[str, str]:
    try:
        parsed = json.loads(_strip_json_fence(content))
    except json.JSONDecodeError as exc:
        logger.error("信息提取失败：JSON 解析错误，原始内容=%r，错误=%s", content, exc)
        raise ValueError("信息提取结果格式异常，请换个说法重试") from exc

    return validate_extracted_data(parsed)


async def extract_meetup_info(text: str) -> dict[str, str]:
    api_key = (settings.get("DEEPSEEK_API_KEY") or "").strip()
    if not api_key:
        logger.error("信息提取失败：未配置 DEEPSEEK_API_KEY")
        raise ValueError("服务未配置 DeepSeek API Key，请稍后再试")

    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
    }

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(DEEPSEEK_API_URL, json=payload, headers=headers)
            response.raise_for_status()
            body = response.json()
    except httpx.HTTPStatusError as exc:
        logger.error(
            "信息提取失败：DeepSeek 接口返回错误，status=%s，body=%s",
            exc.response.status_code,
            exc.response.text,
        )
        raise ValueError("信息提取服务暂时不可用，请稍后再试") from exc
    except httpx.RequestError as exc:
        logger.error("信息提取失败：调用 DeepSeek 网络异常，错误=%s", exc)
        raise ValueError("无法连接信息提取服务，请检查网络后重试") from exc

    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        logger.error("信息提取失败：DeepSeek 响应结构异常，body=%r", body)
        raise ValueError("信息提取服务返回异常，请稍后再试") from exc

    result = parse_model_content(content)
    logger.info(
        "【信息提取】审核通过，address_a=%r，address_b=%r，category=%r",
        result["address_a"],
        result["address_b"],
        result["category"],
    )
    return result
