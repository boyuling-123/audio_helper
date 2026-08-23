from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from config import settings

logger = logging.getLogger(__name__)

AMAP_BASE_URL = "https://restapi.amap.com"
GEOCODE_PATH = "/v3/geocode/geo"
PLACE_AROUND_PATH = "/v3/place/around"
AMAP_SUCCESS_STATUS = "1"
REQUEST_TIMEOUT = 30.0
POI_RADIUS = 3000
POI_LIMIT = 3

ADDRESS_A_LABEL = "address_a"
ADDRESS_B_LABEL = "address_b"
ADDRESS_A_FRIENDLY = "你的地址"
ADDRESS_B_FRIENDLY = "朋友的地址"


@dataclass(frozen=True)
class Coordinate:
    lng: float
    lat: float


def _get_amap_api_key() -> str:
    api_key = (settings.get("AMAP_API_KEY") or "").strip()
    if not api_key:
        logger.error("碰面搜索失败：未配置 AMAP_API_KEY")
        raise ValueError("地图服务未配置，请稍后再试")
    return api_key


def _validate_amap_status(payload: dict, action: str) -> None:
    status = str(payload.get("status", ""))
    if status == AMAP_SUCCESS_STATUS:
        return

    info = payload.get("info", "未知错误")
    logger.error(
        "碰面搜索失败：高德接口返回异常，操作=%s，status=%s，info=%s",
        action,
        status,
        info,
    )
    raise ValueError("地图服务暂时不可用，请稍后再试")


def _parse_location(location: str) -> Coordinate:
    try:
        lng_str, lat_str = location.split(",", maxsplit=1)
        return Coordinate(lng=float(lng_str), lat=float(lat_str))
    except (ValueError, AttributeError) as exc:
        raise ValueError("地图服务返回的坐标格式异常，请稍后再试") from exc


def _validate_geocode_result(payload: dict, address_label: str, address_value: str) -> Coordinate:
    _validate_amap_status(payload, f"地理编码-{address_label}")

    count = int(payload.get("count", 0) or 0)
    if count == 0:
        friendly_label = ADDRESS_A_FRIENDLY if address_label == ADDRESS_A_LABEL else ADDRESS_B_FRIENDLY
        logger.error(
            "碰面搜索失败：%s 地理编码无结果，字段=%s，地址=%r",
            friendly_label,
            address_label,
            address_value,
        )
        raise ValueError("有一个地址没识别出来，换个说法再说说")

    geocodes = payload.get("geocodes") or []
    if not geocodes:
        logger.error(
            "碰面搜索失败：%s 地理编码结果为空，字段=%s，地址=%r",
            ADDRESS_A_FRIENDLY if address_label == ADDRESS_A_LABEL else ADDRESS_B_FRIENDLY,
            address_label,
            address_value,
        )
        raise ValueError("有一个地址没识别出来，换个说法再说说")

    location = geocodes[0].get("location")
    if not location:
        logger.error(
            "碰面搜索失败：%s 地理编码缺少坐标，字段=%s，地址=%r",
            ADDRESS_A_FRIENDLY if address_label == ADDRESS_A_LABEL else ADDRESS_B_FRIENDLY,
            address_label,
            address_value,
        )
        raise ValueError("有一个地址没识别出来，换个说法再说说")

    return _parse_location(location)


def _validate_poi_result(payload: dict, category: str) -> list[dict[str, str]]:
    _validate_amap_status(payload, "周边搜索")

    pois = payload.get("pois") or []
    if not pois:
        logger.error("碰面搜索失败：中点周边 POI 列表为空，category=%r", category)
        raise ValueError("这附近找不到这类地方，换个类型或地址试试")

    results: list[dict[str, str]] = []
    for poi in pois[:POI_LIMIT]:
        name = str(poi.get("name", "")).strip()
        address = str(poi.get("address", "")).strip()
        if name:
            results.append({"name": name, "address": address or "地址暂无"})

    if not results:
        logger.error("碰面搜索失败：中点周边 POI 无有效名称，category=%r", category)
        raise ValueError("这附近找不到这类地方，换个类型或地址试试")

    return results


async def _amap_get(client: httpx.AsyncClient, path: str, params: dict) -> dict:
    response = await client.get(f"{AMAP_BASE_URL}{path}", params=params)
    response.raise_for_status()
    return response.json()


async def geocode_address(
    client: httpx.AsyncClient,
    api_key: str,
    address: str,
    address_label: str,
) -> Coordinate:
    payload = await _amap_get(
        client,
        GEOCODE_PATH,
        {
            "key": api_key,
            "address": address,
        },
    )
    return _validate_geocode_result(payload, address_label, address)


def calculate_midpoint(coord_a: Coordinate, coord_b: Coordinate) -> Coordinate:
    return Coordinate(
        lng=(coord_a.lng + coord_b.lng) / 2,
        lat=(coord_a.lat + coord_b.lat) / 2,
    )


async def search_pois_around(
    client: httpx.AsyncClient,
    api_key: str,
    midpoint: Coordinate,
    category: str,
) -> list[dict[str, str]]:
    location = f"{midpoint.lng},{midpoint.lat}"
    payload = await _amap_get(
        client,
        PLACE_AROUND_PATH,
        {
            "key": api_key,
            "location": location,
            "keywords": category,
            "radius": POI_RADIUS,
            "offset": POI_LIMIT,
            "page": 1,
            "extensions": "base",
        },
    )
    return _validate_poi_result(payload, category)


async def search_meetup_places(address_a: str, address_b: str, category: str) -> dict:
    api_key = _get_amap_api_key()

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            coord_a = await geocode_address(client, api_key, address_a.strip(), ADDRESS_A_LABEL)
            coord_b = await geocode_address(client, api_key, address_b.strip(), ADDRESS_B_LABEL)
            midpoint = calculate_midpoint(coord_a, coord_b)
            pois = await search_pois_around(client, api_key, midpoint, category.strip())
    except httpx.TimeoutException as exc:
        logger.error("碰面搜索失败：高德网络请求超时，错误=%s", exc)
        raise ValueError("地图服务连接超时，请稍后再试") from exc
    except httpx.HTTPStatusError as exc:
        logger.error(
            "碰面搜索失败：高德 HTTP 状态异常，status=%s，body=%s",
            exc.response.status_code,
            exc.response.text,
        )
        raise ValueError("地图服务暂时不可用，请稍后再试") from exc
    except httpx.RequestError as exc:
        logger.error("碰面搜索失败：高德网络请求异常，错误=%s", exc)
        raise ValueError("地图服务连接失败，请检查网络后重试") from exc

    logger.info(
        "【地点搜索】审核通过，中点=(%s, %s)，返回 %s 个地点",
        midpoint.lng,
        midpoint.lat,
        len(pois),
    )
    return {
        "midpoint": {"lng": midpoint.lng, "lat": midpoint.lat},
        "pois": pois,
    }