from __future__ import annotations

import json
import logging
import re

import httpx

from config import settings

logger = logging.getLogger(__name__)

DEEPSEEK_MODEL = "deepseek-v4-flash"
DEFAULT_CATEGORY = "咖啡店"

SYSTEM_PROMPT = """你是一个地址与意图提取助手。用户会用口语描述自己和朋友所在的地点，以及想在哪里碰面、想做什么。

请只输出一个 JSON 对象，不要输出任何其他文字，不要使用 markdown 代码块。

JSON 格式固定为：
{
  "address_a": "<用户自己所在的地点>",
  "address_b": "<朋友所在的地点>",
  "category": "<碰面想做什么或想找什么类型的地点>"
}

规则：
1. address_a 是说话人「我」的位置，address_b 是「朋友」的位置
2. 只提取用户原文里提到的地名或地点，不要编造
3. 如果用户没有明确说想做什么、想找什么店或场所，category 默认填「咖啡店」
4. category 用简短中文，例如「咖啡店」「公园」「寺庙」「餐厅」「商场」
5. 若用户说「找个中间的咖啡店」，category 填「咖啡店」；若说「找个公园」，填「公园」"""


def _get_deepseek_url() -> str:
    base_url = (settings.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com").rstrip("/")
    return f"{base_url}/chat/completions"


def _parse_json_content(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        logger.error("DeepSeek 返回内容无法解析为 JSON：%s", content)
        raise ValueError("未能理解您的描述，请说清楚两个地点") from exc

    if not isinstance(data, dict):
        logger.error("DeepSeek 返回的 JSON 不是对象：%s", content)
        raise ValueError("未能理解您的描述，请说清楚两个地点")

    return data


def _validate_extracted(data: dict) -> dict[str, str]:
    field_labels = {
        "address_a": "您的位置",
        "address_b": "朋友的位置",
        "category": "碰面类型",
    }

    result: dict[str, str] = {}
    for field, label in field_labels.items():
        raw_value = data.get(field)
        if raw_value is None or not str(raw_value).strip():
            logger.error("提取结果缺少字段 %s，原始数据：%s", field, data)
            raise ValueError(f"未能识别{label}，请说清楚两个地点和想做什么")

        value = str(raw_value).strip()
        if field == "category" and not value:
            value = DEFAULT_CATEGORY
        result[field] = value

    if not result["category"]:
        result["category"] = DEFAULT_CATEGORY

    return result


async def extract_meetup_info(text: str) -> dict[str, str]:
    api_key = settings.get("DEEPSEEK_API_KEY")
    if not api_key:
        logger.error("未配置 DEEPSEEK_API_KEY，无法调用信息提取服务")
        raise ValueError("服务未配置，请联系管理员")

    payload = {
        "model": DEEPSEEK_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                _get_deepseek_url(),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
    except httpx.HTTPError as exc:
        logger.exception("调用 DeepSeek 接口失败")
        raise ValueError("信息提取服务暂时不可用，请稍后重试") from exc

    if response.status_code != 200:
        logger.error(
            "DeepSeek 返回异常状态码 %s，响应内容：%s",
            response.status_code,
            response.text,
        )
        raise ValueError("信息提取服务暂时不可用，请稍后重试")

    try:
        response_data = response.json()
        content = response_data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        logger.error("DeepSeek 响应结构异常：%s", response.text)
        raise ValueError("信息提取失败，请换种说法重试") from exc

    parsed = _parse_json_content(content)
    return _validate_extracted(parsed)
