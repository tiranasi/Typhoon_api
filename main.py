from __future__ import annotations

import asyncio
import copy
import ipaddress
import json
import math
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from nmc_client import NmcClient


ROOT = Path(__file__).resolve().parent
CACHE_PATH = ROOT / "cache" / "typhoons.json"

CHINA_TZ = timezone(timedelta(hours=8), name="CST")
REFRESH_INTERVAL_SECONDS = int(os.getenv("REFRESH_INTERVAL_SECONDS", "1800"))
NMC_BASE_URL = os.getenv("NMC_BASE_URL", "https://typhoon.nmc.cn/weatherservice/")

STATE: dict[str, Any] = {
    "source": {
        "name": "中央气象台台风网",
        "site": "https://typhoon.nmc.cn/web.html",
        "endpoint": NMC_BASE_URL,
    },
    "updated_at": None,
    "updated_at_label": None,
    "refresh_interval_seconds": REFRESH_INTERVAL_SECONDS,
    "using_cache": False,
    "last_error": None,
    "typhoon_list": [],
    "active_count": 0,
    "typhoons": [],
}

STATE_LOCK = asyncio.Lock()


class IpRateLimiter:
    def __init__(self, limit: int, window_seconds: int = 60) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._requests: defaultdict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def __call__(self, request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        cutoff = now - self.window_seconds

        async with self._lock:
            timestamps = self._requests[client_ip]
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= self.limit:
                retry_after = max(1, math.ceil(self.window_seconds - (now - timestamps[0])))
                raise HTTPException(
                    status_code=429,
                    detail="请求过于频繁，请稍后重试",
                    headers={"Retry-After": str(retry_after)},
                )

            timestamps.append(now)


TYPHOON_LIST_LIMITER = IpRateLimiter(limit=60)
TYPHOON_DETAIL_LIMITER = IpRateLimiter(limit=20)


async def limit_typhoon_list(request: Request) -> None:
    await TYPHOON_LIST_LIMITER(request)


async def limit_typhoon_detail(request: Request) -> None:
    await TYPHOON_DETAIL_LIMITER(request)


async def require_loopback_client(request: Request) -> None:
    client_ip = request.client.host if request.client else ""
    try:
        is_loopback = ipaddress.ip_address(client_ip.split("%", 1)[0]).is_loopback
    except ValueError:
        is_loopback = False
    if not is_loopback:
        raise HTTPException(status_code=403, detail="该接口仅允许服务器本机调用")


def now_iso() -> str:
    return datetime.now(CHINA_TZ).isoformat()


def now_label() -> str:
    return datetime.now(CHINA_TZ).strftime("%Y-%m-%d %H:%M:%S")


def load_cache() -> dict[str, Any] | None:
    if not CACHE_PATH.exists():
        return None
    try:
        cached = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        cached["using_cache"] = True
        return cached
    except (OSError, json.JSONDecodeError):
        return None


def save_cache(snapshot: dict[str, Any]) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")


async def state_snapshot() -> dict[str, Any]:
    async with STATE_LOCK:
        return copy.deepcopy(STATE)


async def refresh_from_source() -> dict[str, Any]:
    async with NmcClient(base_url=NMC_BASE_URL) as client:
        summaries = await client.fetch_list()
        active_summaries = [item for item in summaries if item.get("status") == "start"]
        active_ids = {item.get("id") for item in active_summaries}
        ids_to_fetch = [item["id"] for item in active_summaries if item.get("id")]
        if not ids_to_fetch and summaries:
            ids_to_fetch = [summaries[0]["id"]]

        details: list[dict[str, Any]] = []
        detail_errors: list[str] = []
        for typhoon_id in ids_to_fetch[:8]:
            try:
                detail = await client.fetch_detail(typhoon_id)
                detail["is_active"] = typhoon_id in active_ids
                details.append(detail)
            except Exception as exc:  # noqa: BLE001 - keep other storms usable if one detail fails.
                detail_errors.append(f"{typhoon_id}: {exc}")

    snapshot = {
        "source": {
            "name": "中央气象台台风网",
            "site": "https://typhoon.nmc.cn/web.html",
            "endpoint": NMC_BASE_URL,
        },
        "updated_at": now_iso(),
        "updated_at_label": now_label(),
        "refresh_interval_seconds": REFRESH_INTERVAL_SECONDS,
        "using_cache": False,
        "last_error": "; ".join(detail_errors) if detail_errors else None,
        "typhoon_list": summaries,
        "active_count": len(active_summaries),
        "typhoons": details,
    }

    async with STATE_LOCK:
        STATE.clear()
        STATE.update(copy.deepcopy(snapshot))

    save_cache(snapshot)
    return snapshot


async def refresh_loop() -> None:
    while True:
        await asyncio.sleep(REFRESH_INTERVAL_SECONDS)
        try:
            await refresh_from_source()
        except Exception as exc:  # noqa: BLE001 - background loop should survive source downtime.
            async with STATE_LOCK:
                STATE["last_error"] = str(exc)
                STATE["using_cache"] = True


@asynccontextmanager
async def lifespan(_: FastAPI):
    cached = load_cache()
    if cached:
        async with STATE_LOCK:
            STATE.update(cached)

    try:
        await refresh_from_source()
    except Exception as exc:  # noqa: BLE001
        async with STATE_LOCK:
            STATE["last_error"] = str(exc)
            STATE["using_cache"] = bool(cached)

    task = asyncio.create_task(refresh_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Rokid Windy Typhoon",
    description="无地图 API 的极简实时台风路径后端",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

@app.get("/api/health")
async def health() -> dict[str, Any]:
    snapshot = await state_snapshot()
    return {
        "ok": True,
        "updated_at": snapshot.get("updated_at"),
        "using_cache": snapshot.get("using_cache"),
        "last_error": snapshot.get("last_error"),
    }


@app.get("/api/typhoons", dependencies=[Depends(limit_typhoon_list)])
async def typhoons() -> dict[str, Any]:
    return await state_snapshot()


@app.post("/api/refresh", dependencies=[Depends(require_loopback_client)])
async def refresh() -> JSONResponse:
    try:
        snapshot = await refresh_from_source()
        return JSONResponse(snapshot)
    except Exception as exc:  # noqa: BLE001
        snapshot = await state_snapshot()
        if snapshot.get("typhoons") or snapshot.get("typhoon_list"):
            snapshot["last_error"] = str(exc)
            snapshot["using_cache"] = True
            return JSONResponse(snapshot, status_code=206)
        raise HTTPException(status_code=502, detail=f"台风源刷新失败: {exc}") from exc


@app.get("/api/typhoons/{typhoon_id}", dependencies=[Depends(limit_typhoon_detail)])
async def typhoon_detail(typhoon_id: int) -> dict[str, Any]:
    snapshot = await state_snapshot()
    for typhoon in snapshot.get("typhoons", []):
        if typhoon.get("id") == typhoon_id:
            return {
                "source": snapshot.get("source"),
                "updated_at": snapshot.get("updated_at"),
                "typhoon": typhoon,
            }

    try:
        async with NmcClient(base_url=NMC_BASE_URL) as client:
            detail = await client.fetch_detail(typhoon_id)
        return {
            "source": snapshot.get("source"),
            "updated_at": now_iso(),
            "typhoon": detail,
        }
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"台风详情获取失败: {exc}") from exc


@app.get("/", include_in_schema=False)
async def index() -> dict[str, str]:
    return {
        "service": "Typhoon API",
        "status": "ok",
        "documentation": "/docs",
        "openapi": "/openapi.json",
    }
