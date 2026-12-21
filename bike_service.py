"""全臺附近 YouBike 站點查詢：臺北市走市府即時公開資料，其他縣市透過 TDX 查詢即時車位。"""
import asyncio
import math
import os
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Query

from database import load_transport

load_dotenv(Path(__file__).resolve().parent / ".env")

router = APIRouter(tags=["YouBike"])
TAIPEI_LIVE_URL = "https://tcgbusfs.blob.core.windows.net/dotapp/youbike/v2/youbike_immediate.json"
TDX_TOKEN_URL = "https://tdx.transportdata.tw/auth/realms/TDXConnect/protocol/openid-connect/token"
TDX_BIKE_BASE = "https://tdx.transportdata.tw/api/basic/v2/Bike"

LIVE_TTL = 90
_city_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_cache_lock = asyncio.Lock()
_tdx_token: str | None = None
_tdx_token_until = 0.0

# 全臺設有 YouBike 的縣市代表座標與 TDX 城市代碼
YOUBIKE_CITIES: list[tuple[str, float, float]] = [
    ("Taipei", 25.0478, 121.5170),
    ("NewTaipei", 25.0120, 121.4657),
    ("Taoyuan", 24.9936, 121.3010),
    ("Hsinchu", 24.8066, 120.9686),
    ("HsinchuCounty", 24.8387, 121.0177),
    ("Miaoli", 24.5602, 120.8214),
    ("Taichung", 24.1477, 120.6736),
    ("Chiayi", 23.4801, 120.4491),
    ("Tainan", 22.9999, 120.2269),
    ("Kaohsiung", 22.6273, 120.3014),
    ("Pingtung", 22.6762, 120.4929),
    ("Taitung", 22.7583, 121.1444),
]


def _distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a = math.sin(math.radians(lat2 - lat1) / 2) ** 2 + (
        math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
        * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 6371 * 2 * math.asin(min(1.0, math.sqrt(a)))


def _to_int(x):
    try:
        return int(x)
    except (ValueError, TypeError):
        return None


def _to_float(x):
    try:
        return float(x)
    except (ValueError, TypeError):
        return None


def _candidate_cities(lat: float, lon: float) -> list[str]:
    """依經緯度找出距離最近的 1～2 個 YouBike 縣市代碼（涵蓋跨縣市交界處）。"""
    ranked = sorted(
        [(city, _distance_km(lat, lon, c_lat, c_lon)) for city, c_lat, c_lon in YOUBIKE_CITIES],
        key=lambda x: x[1],
    )
    return [city for city, dist in ranked if dist <= 55.0][:2]


async def _get_tdx_token(client: httpx.AsyncClient) -> str | None:
    global _tdx_token, _tdx_token_until
    if _tdx_token and time.monotonic() < _tdx_token_until:
        return _tdx_token
    client_id = os.getenv("TDX_CLIENT_ID", "").strip()
    client_secret = os.getenv("TDX_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return None
    res = await client.post(
        TDX_TOKEN_URL,
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        },
    )
    res.raise_for_status()
    payload = res.json()
    token = payload.get("access_token")
    if not token:
        return None
    _tdx_token = str(token)
    _tdx_token_until = time.monotonic() + max(30, int(payload.get("expires_in", 300)) - 60)
    return _tdx_token


async def _fetch_taipei_live() -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=12) as client:
        response = await client.get(TAIPEI_LIVE_URL)
        response.raise_for_status()
        raw = response.json()
    if not isinstance(raw, list):
        raise ValueError("Unexpected Taipei YouBike response format")
    live = []
    for x in raw:
        if not isinstance(x, dict):
            continue
        lat = _to_float(x.get("latitude", x.get("lat")))
        lon = _to_float(x.get("longitude", x.get("lng")))
        if lat is None or lon is None:
            continue
        live.append({
            "id": str(x.get("sno", "")),
            "name": str(x.get("sna", "")),
            "lat": lat,
            "lon": lon,
            "address": x.get("ar"),
            "bikes_available": _to_int(x.get("available_rent_bikes", x.get("sbi"))),
            "docks_available": _to_int(x.get("available_return_bikes", x.get("bemp"))),
            "updated_at": x.get("mday"),
            "service_status": x.get("act"),
            "source": "taipei_live",
            "is_live": True,
        })
    return live


from tdx_cache import tdx_cache

async def _fetch_tdx_city_live_cached(city: str):
        return await tdx_cache.get_or_fetch(endpoint=f'bike_city_{city.lower()}', params={'city': city}, fetcher=lambda c=city: _fetch_tdx_city_live(c), ttl_seconds=1800)

async def _fetch_tdx_city_live(city: str) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=15) as client:
        token = await _get_tdx_token(client)
        if not token:
            return []
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        st_res, av_res = await asyncio.gather(
            client.get(f"{TDX_BIKE_BASE}/Station/City/{city}", params={"$format": "JSON"}, headers=headers),
            client.get(f"{TDX_BIKE_BASE}/Availability/City/{city}", params={"$format": "JSON"}, headers=headers),
        )
        st_res.raise_for_status()
        av_res.raise_for_status()
        stations = st_res.json()
        avails = av_res.json()

    avail_map = {
        str(a.get("StationUID", "")): a
        for a in (avails if isinstance(avails, list) else [])
        if isinstance(a, dict)
    }
    live = []
    for s in (stations if isinstance(stations, list) else []):
        if not isinstance(s, dict):
            continue
        pos = s.get("StationPosition") or {}
        lat = _to_float(pos.get("PositionLat"))
        lon = _to_float(pos.get("PositionLon"))
        if lat is None or lon is None:
            continue
        uid = str(s.get("StationUID", ""))
        name_obj = s.get("StationName") or {}
        addr_obj = s.get("StationAddress") or {}
        av = avail_map.get(uid) or {}
        live.append({
            "id": uid,
            "name": str(name_obj.get("Zh_tw") or uid),
            "lat": lat,
            "lon": lon,
            "address": addr_obj.get("Zh_tw"),
            "bikes_available": _to_int(av.get("AvailableRentBikes")),
            "docks_available": _to_int(av.get("AvailableReturnBikes")),
            "updated_at": av.get("UpdateTime"),
            "service_status": av.get("ServiceStatus"),
            "source": f"tdx_{city.lower()}_live",
            "is_live": True,
        })
    return live


async def _get_city_stations(city: str) -> list[dict[str, Any]]:
    cached = _city_cache.get(city)
    if cached and time.monotonic() < cached[0]:
        return cached[1]
    async with _cache_lock:
        cached = _city_cache.get(city)
        if cached and time.monotonic() < cached[0]:
            return cached[1]
        data = await (_fetch_taipei_live() if city == "Taipei" else _fetch_tdx_city_live(city))
        _city_cache[city] = (time.monotonic() + LIVE_TTL, data)
        return data


@router.get("/youbike-nearby")
async def nearby_youbike(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(1.0, ge=0.1, le=5.0),
    limit: int = Query(5, ge=1, le=20),
):
    """查詢全臺任意座標周邊的 YouBike 即時站點與可借還車輛數。"""
    live_error = None
    target_cities = _candidate_cities(lat, lon)
    live_near: list[dict[str, Any]] = []

    for city in target_cities:
        try:
            stations = await _get_city_stations(city)
            for st in stations:
                d = _distance_km(lat, lon, st["lat"], st["lon"])
                if d <= radius_km:
                    live_near.append({**st, "distance_km_straight": round(d, 3)})
        except (httpx.RequestError, httpx.HTTPStatusError, ValueError, TypeError) as exc:
            live_error = type(exc).__name__

    if live_near:
        live_near.sort(key=lambda s: s["distance_km_straight"])
        return {
            "stations": live_near[:limit],
            "source": live_near[0]["source"],
            "is_live": True,
            "note": "數量為查詢當下資訊；未來出發時需重新確認。",
        }

    # 無即時站點時的資料庫備援
    try:
        stations = await asyncio.to_thread(load_transport, "youbike")
    except Exception as exc:
        raise HTTPException(503, "YouBike 站點資料暫時無法讀取") from exc

    nearby = []
    for s in stations:
        if s.get("lat") is None or s.get("lon") is None:
            continue
        d = _distance_km(lat, lon, float(s["lat"]), float(s["lon"]))
        if d > radius_km:
            continue
        nearby.append({
            "id": s.get("id"),
            "name": s.get("name"),
            "lat": s.get("lat"),
            "lon": s.get("lon"),
            "address": s.get("address"),
            "bikes_available": None,
            "docks_available": None,
            "updated_at": s.get("snapshot_time").isoformat() if hasattr(s.get("snapshot_time"), "isoformat") else s.get("snapshot_time"),
            "distance_km_straight": round(d, 3),
            "source": "database_station_snapshot",
            "is_live": False,
        })
    nearby.sort(key=lambda s: s["distance_km_straight"])
    return {
        "stations": nearby[:limit],
        "source": "database_station_snapshot",
        "is_live": False,
        "note": "此區域目前無 YouBike 站點或暫無即時車輛資訊。",
        "live_error": live_error,
    }