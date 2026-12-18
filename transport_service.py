"""BaeGo TDX MaaS route proxy.

Register once in backend/main.py (after app = FastAPI()):
    from transport_service import router as transport_router
    app.include_router(transport_router)

Requires: httpx, python-dotenv
Secrets are read from backend/.env or backend process environment.
Do not place secrets in Flutter or commit backend/.env.
"""

import asyncio
import os
import time
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Query

load_dotenv(Path(__file__).resolve().parent / ".env")

router = APIRouter(prefix="/transport", tags=["Transport"])

# YouBike uses the same /transport prefix; do not change main.py.
from bike_service import router as bike_router
router.include_router(bike_router)

TOKEN_URL = (
    "https://tdx.transportdata.tw/auth/realms/TDXConnect/"
    "protocol/openid-connect/token"
)
ROUTING_URL = "https://tdx.transportdata.tw/api/maas/routing"

MODES = {
    "all": "4,5,6,7,8,9",
    "bus": "5",
    "mrt": "6,7",
    "bus_mrt": "5,6,7",
    "rail": "4,6,7",
    "ferry": "8",
}

# Small in-memory caches suitable for a student demo (per Python process).
# Multiple workers / reloads do not share these caches.
TOKEN_EXPIRY_MARGIN_SECONDS = 60
ROUTES_TTL_SECONDS = 10 * 60
RATE_LIMIT_FALLBACK_SECONDS = 120
MAX_CACHE_ENTRIES = 200
_cached_token: str | None = None
_token_expiry = 0.0
_route_cache: dict[tuple, tuple[float, dict[str, Any]]] = {}
_limited_until = 0.0
_token_lock = asyncio.Lock()
_request_lock = asyncio.Lock()


def _retry_seconds(header: str | None) -> int:
    """Use bounded numeric Retry-After; HTTP dates fall back to 120 s."""
    if header and header.strip().isdigit():
        return max(5, min(int(header), 900))
    return RATE_LIMIT_FALLBACK_SECONDS


async def _get_token(client: httpx.AsyncClient) -> str:
    global _cached_token, _token_expiry
    client_id = os.getenv("TDX_CLIENT_ID", "").strip()
    client_secret = os.getenv("TDX_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=503,
            detail="尚未設定 TDX_CLIENT_ID / TDX_CLIENT_SECRET；請檢查 backend/.env。",
        )

    async with _token_lock:
        if _cached_token and time.monotonic() < _token_expiry:
            return _cached_token
        try:
            response = await client.post(
                TOKEN_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                },
            )
            response.raise_for_status()
            payload = response.json()
            token = payload.get("access_token")
            if not isinstance(token, str) or not token:
                raise HTTPException(502, "TDX 沒有回傳有效的存取權杖。")
            lifetime = int(payload.get("expires_in", 300))
            _cached_token = token
            _token_expiry = time.monotonic() + max(5, lifetime - TOKEN_EXPIRY_MARGIN_SECONDS)
            return token
        except httpx.HTTPStatusError as exc:
            code = exc.response.status_code
            raise HTTPException(502, f"TDX 金鑰驗證失敗（HTTP {code}）；請確認金鑰及帳號權限。") from exc
        except (TypeError, ValueError, KeyError) as exc:
            raise HTTPException(502, "TDX 權杖資料格式無法辨識。") from exc


def _cache_key(
    origin_lat: float, origin_lon: float,
    destination_lat: float, destination_lon: float,
    mode: str, top: int, gc: float, depart: str | None,
) -> tuple:
    # Coordinate rounding (~1 m). Include selected departure in cache identity.
    return (
        round(origin_lat, 5), round(origin_lon, 5),
        round(destination_lat, 5), round(destination_lon, 5),
        mode, top, round(gc, 2), depart,
    )


def _stale_fallback(
    origin_lat: float, origin_lon: float,
    destination_lat: float, destination_lon: float,
    mode: str,
) -> dict[str, Any] | None:
    target = (
        round(origin_lat, 3), round(origin_lon, 3),
        round(destination_lat, 3), round(destination_lon, 3),
        mode,
    )
    best = None
    for k, (_, payload) in reversed(_route_cache.items()):
        if len(k) >= 5:
            k_short = (
                round(k[0], 3), round(k[1], 3),
                round(k[2], 3), round(k[3], 3),
                k[4],
            )
            if k_short == target:
                best = payload
                break
    if best is None:
        return None
    return {**best, "cached": True, "stale": True, "warning": "TDX 查詢頻率受限，暫顯示先前快取路線。"}

@router.get("/routes")
async def get_routes(
    origin_lat: float = Query(..., ge=-90, le=90),
    origin_lon: float = Query(..., ge=-180, le=180),
    destination_lat: float = Query(..., ge=-90, le=90),
    destination_lon: float = Query(..., ge=-180, le=180),
    mode: str = Query("all"),
    top: int = Query(5, ge=1, le=10),
    gc: float = Query(0.5, ge=0, le=1),
    depart: str | None = Query(None, description="台北時間 yyyy-mm-ddTHH:mm:ss"),
) -> dict[str, Any]:
    """Proxy the documented MaaS routing API; never manufacture journeys."""
    global _limited_until

    if mode not in MODES:
        raise HTTPException(400, f"不支援的交通模式，請使用：{', '.join(MODES)}")

    # TDX Swagger 指定 depart 為台北時間，不帶時區字尾。
    normalized_depart = None
    if depart:
        try:
            raw = datetime.fromisoformat(depart)
            if raw.tzinfo is not None:
                raw = raw.astimezone(timezone(timedelta(hours=8))).replace(tzinfo=None)
            normalized_depart = raw.isoformat(timespec="seconds")
        except ValueError as exc:
            raise HTTPException(422, "depart 格式需為 yyyy-mm-ddTHH:mm:ss（台北時間）") from exc

    key = _cache_key(
        origin_lat, origin_lon, destination_lat, destination_lon,
        mode, top, gc, normalized_depart,
    )

    cached = _route_cache.get(key)
    if cached and cached[0] > time.monotonic():
        return {**cached[1], "cached": True}

    if time.monotonic() < _limited_until:
        fallback = _stale_fallback(origin_lat, origin_lon, destination_lat, destination_lon, mode)
        if fallback is not None:
            return fallback
        seconds = max(1, int(_limited_until - time.monotonic()))
        raise HTTPException(
            429, "TDX 已限制查詢頻率。請稍後再查；同一行程可使用 Google Maps 備援。",
            headers={"Retry-After": str(seconds)},
        )

    # Prevent rapid concurrent taps from sending many requests to TDX.
    async with _request_lock:
        cached = _route_cache.get(key)
        if cached and cached[0] > time.monotonic():
            return {**cached[1], "cached": True}
        if time.monotonic() < _limited_until:
            seconds = max(1, int(_limited_until - time.monotonic()))
            raise HTTPException(
                429, "TDX 已限制查詢頻率。請稍後再查。",
                headers={"Retry-After": str(seconds)},
            )

        params = {
            "origin": f"{origin_lat},{origin_lon}",
            "destination": f"{destination_lat},{destination_lon}",
            "gc": gc,
            "top": top,
            "transit": MODES[mode],
            "first_mile_mode": "0",
            "last_mile_mode": "0",
        }
        if normalized_depart:
            params["depart"] = normalized_depart

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                token = await _get_token(client)
                response = await client.get(
                    ROUTING_URL,
                    params=params,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/json",
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except HTTPException:
            raise
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 429:
                delay = _retry_seconds(exc.response.headers.get("Retry-After"))
                _limited_until = time.monotonic() + delay
                raise HTTPException(
                    429,
                    "TDX 查詢次數過多（HTTP 429）。請稍後再試，不要連續切換交通方式。",
                    headers={"Retry-After": str(delay)},
                ) from exc
            if status == 404:
                return {
                    "mode": mode,
                    "count": 0,
                    "routes": [],
                    "source": "TDX MaaS",
                    "cached": False,
                    "requested_depart": normalized_depart,
                    "warning": "TDX MaaS 回傳 HTTP 404；請改用 Google Maps 備援或確認權限。",
                }
            if status in (401, 403):
                raise HTTPException(
                    502, f"TDX MaaS 拒絕存取（HTTP {status}）。請確認金鑰可使用 MaaS 服務。"
                ) from exc
            raise HTTPException(502, f"TDX 路線查詢失敗（HTTP {status}）。") from exc
        except httpx.TimeoutException as exc:
            raise HTTPException(504, "TDX 查詢逾時，請稍後再試。") from exc
        except httpx.RequestError as exc:
            raise HTTPException(502, "無法連線 TDX，請確認網路或服務狀態。") from exc
        except (ValueError, TypeError) as exc:
            raise HTTPException(502, "TDX 回傳的 JSON 格式無法解析。") from exc

        if not isinstance(payload, dict):
            raise HTTPException(502, "TDX 回傳資料格式異常。")
        if payload.get("result") != "success":
            error = payload.get("error") or {}
            message = error.get("msg", "TDX 無法完成路線查詢") if isinstance(error, dict) else "TDX 無法完成路線查詢"
            raise HTTPException(502, str(message)[:250])
        data = payload.get("data") or {}
        if not isinstance(data, dict):
            raise HTTPException(502, "TDX data 資料格式異常。")
        routes = data.get("routes") or []
        if not isinstance(routes, list):
            raise HTTPException(502, "TDX routes 資料格式異常。")

        result: dict[str, Any] = {
            "mode": mode,
            "count": len(routes),
            "routes": routes,
            "source": "TDX MaaS",
            "cached": False,
            "requested_depart": normalized_depart,
        }
        if len(_route_cache) >= MAX_CACHE_ENTRIES:
            # Keep recent cache entries and discard old entries.
            first_key = next(iter(_route_cache))
            _route_cache.pop(first_key, None)
        _route_cache[key] = (time.monotonic() + ROUTES_TTL_SECONDS, result)
        return result
