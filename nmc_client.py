from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from math import isfinite
from typing import Any

import httpx


CHINA_TZ = timezone(timedelta(hours=8), name="CST")

STRENGTH_ZH = {
    "TD": "热带低压",
    "TS": "热带风暴",
    "STS": "强热带风暴",
    "TY": "台风",
    "STY": "强台风",
    "SuperTY": "超强台风",
}

DIRECTION_ZH = {
    "N": "北",
    "NNE": "东北偏北",
    "NE": "东北",
    "ENE": "东北偏东",
    "E": "东",
    "ESE": "东南偏东",
    "SE": "东南",
    "SSE": "东南偏南",
    "S": "南",
    "SSW": "西南偏南",
    "SW": "西南",
    "WSW": "西南偏西",
    "W": "西",
    "WNW": "西北偏西",
    "NW": "西北",
    "NNW": "西北偏北",
}

STATUS_ZH = {
    "start": "活动中",
    "stop": "已停止",
}


def parse_jsonp(text: str) -> dict[str, Any]:
    """Extract the JSON object from NMC JSONP responses."""
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("台风源返回内容不是可解析的 JSONP")
    return json.loads(text[start : end + 1])


def parse_nmc_time(value: Any) -> str | None:
    if value in (None, ""):
        return None
    try:
        parsed = (
            datetime.strptime(str(value), "%Y%m%d%H%M")
            .replace(tzinfo=timezone.utc)
            .astimezone(CHINA_TZ)
        )
        return parsed.isoformat()
    except ValueError:
        return None


def format_local_time(iso_value: str | None) -> str | None:
    if not iso_value:
        return None
    try:
        parsed = datetime.fromisoformat(iso_value)
        return parsed.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso_value


def safe_float(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def safe_int(value: Any) -> int | None:
    try:
        if value in (None, ""):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def wind_force_level(wind_speed_ms: Any) -> int | None:
    speed = safe_float(wind_speed_ms)
    if speed is None or not isfinite(speed) or speed < 0:
        return None

    upper_bounds = (
        0.3, 1.6, 3.4, 5.5, 8.0, 10.8, 13.9, 17.2, 20.8,
        24.5, 28.5, 32.7, 37.0, 41.5, 46.2, 51.0, 56.1,
    )
    for level, upper_bound in enumerate(upper_bounds):
        if speed < upper_bound:
            return level
    return 17


def normalize_summary(row: list[Any]) -> dict[str, Any]:
    return {
        "id": safe_int(row[0]),
        "name_en": str(row[1] or ""),
        "name_zh": str(row[2] or row[1] or ""),
        "serial": str(row[3] or row[4] or ""),
        "year_serial": safe_int(row[5]) if len(row) > 5 else None,
        "description": str(row[6] or "") if len(row) > 6 else "",
        "status": str(row[7] or "unknown") if len(row) > 7 else "unknown",
        "status_zh": STATUS_ZH.get(str(row[7] or ""), "未知") if len(row) > 7 else "未知",
    }


def normalize_wind_radius(row: list[Any]) -> dict[str, Any]:
    return {
        "level": str(row[0] or ""),
        "ne_km": safe_int(row[1]),
        "se_km": safe_int(row[2]),
        "sw_km": safe_int(row[3]),
        "nw_km": safe_int(row[4]),
    }


def normalize_forecast(row: list[Any]) -> dict[str, Any]:
    base_time = parse_nmc_time(row[1] if len(row) > 1 else None)
    hour = safe_int(row[0])
    valid_time = None
    if base_time and hour is not None:
        valid_time = (datetime.fromisoformat(base_time) + timedelta(hours=hour)).isoformat()

    strength = str(row[7] or "") if len(row) > 7 else ""
    wind_speed = safe_int(row[5] if len(row) > 5 else None)
    wind_level = wind_force_level(wind_speed)
    return {
        "hour": hour,
        "base_time": base_time,
        "valid_time": valid_time,
        "valid_time_label": format_local_time(valid_time),
        "lon": safe_float(row[2] if len(row) > 2 else None),
        "lat": safe_float(row[3] if len(row) > 3 else None),
        "pressure_hpa": safe_int(row[4] if len(row) > 4 else None),
        "wind_speed_ms": wind_speed,
        "wind_force_level": wind_level,
        "wind_force_label": f"{wind_level}级" if wind_level is not None else None,
        "org": str(row[6] or "") if len(row) > 6 else "",
        "strength": strength,
        "strength_zh": STRENGTH_ZH.get(strength, strength),
    }


def normalize_point(row: list[Any]) -> dict[str, Any]:
    time_iso = parse_nmc_time(row[1] if len(row) > 1 else None)
    strength = str(row[3] or "") if len(row) > 3 else ""
    direction = str(row[8] or "") if len(row) > 8 else ""
    wind_speed = safe_int(row[7] if len(row) > 7 else None)
    wind_level = wind_force_level(wind_speed)
    wind_radii = row[10] if len(row) > 10 and isinstance(row[10], list) else []
    forecasts = row[11] if len(row) > 11 and isinstance(row[11], dict) else {}

    normalized_forecasts: dict[str, list[dict[str, Any]]] = {}
    for org, points in forecasts.items():
        if isinstance(points, list):
            normalized_forecasts[str(org)] = [normalize_forecast(item) for item in points if isinstance(item, list)]

    bulletin = row[12] if len(row) > 12 and isinstance(row[12], list) else None

    return {
        "id": safe_int(row[0] if row else None),
        "time": time_iso,
        "time_label": format_local_time(time_iso),
        "timestamp_ms": safe_int(row[2] if len(row) > 2 else None),
        "strength": strength,
        "strength_zh": STRENGTH_ZH.get(strength, strength),
        "lon": safe_float(row[4] if len(row) > 4 else None),
        "lat": safe_float(row[5] if len(row) > 5 else None),
        "pressure_hpa": safe_int(row[6] if len(row) > 6 else None),
        "wind_speed_ms": wind_speed,
        "wind_force_level": wind_level,
        "wind_force_label": f"{wind_level}级" if wind_level is not None else None,
        "move_direction": direction,
        "move_direction_zh": DIRECTION_ZH.get(direction, direction),
        "move_speed_kmh": safe_int(row[9] if len(row) > 9 else None),
        "wind_radii": [normalize_wind_radius(item) for item in wind_radii if isinstance(item, list)],
        "forecasts": normalized_forecasts,
        "bulletin_time": parse_nmc_time(bulletin[0]) if bulletin else None,
        "bulletin_label": str(bulletin[1]) if bulletin and len(bulletin) > 1 and bulletin[1] else None,
    }


def normalize_detail(payload: dict[str, Any], preferred_org: str = "BABJ") -> dict[str, Any]:
    raw = payload.get("typhoon")
    if not isinstance(raw, list) or len(raw) < 9:
        raise ValueError("台风详情字段结构异常")

    summary = normalize_summary(raw)
    track = [normalize_point(point) for point in raw[8] if isinstance(point, list)]
    current = track[-1] if track else None
    forecast_org = preferred_org
    forecast = []

    if current:
        forecasts = current.get("forecasts", {})
        if preferred_org in forecasts:
            forecast = forecasts[preferred_org]
        elif forecasts:
            forecast_org, forecast = next(iter(forecasts.items()))

    return {
        **summary,
        "track": track,
        "current": current,
        "forecast": forecast,
        "forecast_org": forecast_org if forecast else None,
        "track_count": len(track),
    }


class NmcClient:
    def __init__(self, base_url: str = "https://typhoon.nmc.cn/weatherservice/", timeout: float = 20.0):
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout
        self.client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "NmcClient":
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout,
            follow_redirects=True,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; RokidWindy/1.0)",
                "Referer": "https://typhoon.nmc.cn/web.html",
                "Accept": "*/*",
            },
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self.client:
            await self.client.aclose()

    async def _get_jsonp(self, path: str) -> dict[str, Any]:
        if not self.client:
            raise RuntimeError("NmcClient 尚未初始化")
        sep = "&" if "?" in path else "?"
        response = await self.client.get(f"{path}{sep}_={int(time.time() * 1000)}")
        response.raise_for_status()
        if not response.encoding or response.encoding.lower() in {"iso-8859-1", "ascii"}:
            response.encoding = "utf-8"
        return parse_jsonp(response.text)

    async def fetch_list(self) -> list[dict[str, Any]]:
        payload = await self._get_jsonp("typhoon/jsons/list_default")
        rows = payload.get("typhoonList", [])
        if not isinstance(rows, list):
            raise ValueError("台风列表字段结构异常")
        return [normalize_summary(row) for row in rows if isinstance(row, list)]

    async def fetch_detail(self, typhoon_id: int | str) -> dict[str, Any]:
        payload = await self._get_jsonp(f"typhoon/jsons/view_{typhoon_id}")
        return normalize_detail(payload)
