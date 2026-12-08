"""Nearby YouBike stations; live Taipei data when possible, DB snapshot fallback.

The Taipei government open feed is NOT a cycling routing service. Never
interpret straight-line distances as cycling travel distance/time.
"""
import asyncio
import math
import time
from datetime import datetime, timezone, timedelta
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query

from database import load_transport

router = APIRouter(tags=['YouBike'])
TAIPEI_LIVE_URL = 'https://tcgbusfs.blob.core.windows.net/dotapp/youbike/v2/youbike_immediate.json'
LIVE_TTL = 90
_live_cache: list[dict[str, Any]] = []
_live_until = 0.0
_live_lock = asyncio.Lock()
TZ_TAIPEI = timezone(timedelta(hours=8))


def _distance_km(lat1, lon1, lat2, lon2):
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


async def _taipei_live():
    global _live_cache, _live_until
    if time.monotonic() < _live_until:
        return _live_cache
    async with _live_lock:
        if time.monotonic() < _live_until:
            return _live_cache
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.get(TAIPEI_LIVE_URL)
            response.raise_for_status()
            raw = response.json()
        if not isinstance(raw, list):
            raise ValueError('Unexpected YouBike response format')
        live = []
        for x in raw:
            if not isinstance(x, dict):
                continue
            lat = _to_float(x.get('latitude', x.get('lat')))
            lon = _to_float(x.get('longitude', x.get('lng')))
            if lat is None or lon is None:
                continue
            live.append({
                'id': str(x.get('sno', '')),
                'name': str(x.get('sna', '')),
                'lat': lat,
                'lon': lon,
                'address': x.get('ar'),
                'bikes_available': _to_int(x.get('available_rent_bikes', x.get('sbi'))),
                'docks_available': _to_int(x.get('available_return_bikes', x.get('bemp'))),
                'updated_at': x.get('mday'),
                'service_status': x.get('act'),
                'source': 'taipei_live',
                'is_live': True,
            })
        _live_cache = live
        _live_until = time.monotonic() + LIVE_TTL
        return live


@router.get('/youbike-nearby')
async def nearby_youbike(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(1.0, ge=0.1, le=5.0),
    limit: int = Query(5, ge=1, le=20),
):
    """Look up nearby YouBike stations, prefer live Taipei feed.

    Other regions fall back to stored snapshots; snapshot bicycle/dock counts
    are deliberately omitted so they cannot be mistaken for real availability.
    """
    live_error = None
    candidates = []
    try:
        candidates = await _taipei_live()
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError, TypeError) as exc:
        live_error = type(exc).__name__

    # If live Taipei feed has stations within range, return only live results.
    live_near = []
    for station in candidates:
        d = _distance_km(lat, lon, station['lat'], station['lon'])
        if d <= radius_km:
            live_near.append({**station, 'distance_km_straight': round(d, 3)})
    if live_near:
        live_near.sort(key=lambda s: s['distance_km_straight'])
        return {'stations': live_near[:limit], 'source': 'taipei_live',
                'is_live': True, 'note': '數量為查詢當下資訊；未來出發時需重新確認。'}

    # DB snapshots are useful for station locations only, not current counts.
    try:
        stations = await asyncio.to_thread(load_transport, 'youbike')
    except Exception as exc:
        raise HTTPException(503, 'YouBike 站點資料暫時無法讀取') from exc
    nearby = []
    for s in stations:
        if s.get('lat') is None or s.get('lon') is None:
            continue
        d = _distance_km(lat, lon, float(s['lat']), float(s['lon']))
        if d > radius_km:
            continue
        nearby.append({
            'id': s.get('id'), 'name': s.get('name'),
            'lat': s.get('lat'), 'lon': s.get('lon'),
            'address': s.get('address'),
            'bikes_available': None, 'docks_available': None,
            'updated_at': s.get('snapshot_time').isoformat() if hasattr(s.get('snapshot_time'), 'isoformat') else s.get('snapshot_time'),
            'distance_km_straight': round(d, 3),
            'source': 'database_station_snapshot', 'is_live': False,
        })
    nearby.sort(key=lambda s: s['distance_km_straight'])
    return {'stations': nearby[:limit], 'source': 'database_station_snapshot',
            'is_live': False,
            'note': '僅有歷史站點位置，無法確認目前車輛／空位；請以官方 App 為準。',
            'live_error': live_error}
