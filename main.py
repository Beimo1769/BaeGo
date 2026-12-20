from urllib.parse import urlparse
import asyncio
import json
import math
import os
import random
import re
import time
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
from itertools import permutations
from typing import List, Optional
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

import httpx
from fastapi import FastAPI
try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None
from fastapi import HTTPException, Query
from database import (
    load_places,
    load_transport,
    get_connection,
    find_location_by_name,
    search_places_sql,
)
from pydantic import BaseModel, Field
from route_optimizer import TransitSession, improve_public_transit_order
from baego_features_v5 import matching_preferences, normalized_preferences, CATEGORY_HINT, best_fitting_places
from recommendation_policy import (
    AI_MODES, CATEGORY_LABELS, allowed_places, effective_preferences,
    sequence_label, mode_selection_error, date_flow_valid, score_mode_order,
)

app = FastAPI()
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://baego-1.onrender.com"],
    allow_origin_regex=r"https://.*\.onrender\.com",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

from transport_service import router as transport_router

app.include_router(transport_router)

# ★ API Key 只從環境變數讀取，程式碼裡不要放任何金鑰
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "") if genai else ""

# ★ 允許在本地 22 萬筆資料庫查無地標時，透過 Nominatim 解析全臺任意地址/地標
ENABLE_NOMINATIM_GEOCODE = True
from fastapi.responses import Response

@app.get("/image-proxy")
async def image_proxy(url: str = Query(..., min_length=1)):
    from urllib.parse import urlparse, unquote, parse_qs
    cors_headers = {"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=86400"}
    if not url.startswith(("https://", "http://")):
        return Response(status_code=400, content=b"Invalid URL", headers=cors_headers)
    parsed = urlparse(url)
    headers = {
        "User-Agent": "BaeGoTravelApp/3.0 (https://baego-1.onrender.com; baego.support@example.com)",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Referer": f"{parsed.scheme}://{parsed.netloc}/",
    }
    async def _try_wiki():
        m = re.search(r"/wiki/Special:FilePath/([^?]+)", url)
        if not m:
            return None
        fname = unquote(unquote(m.group(1)))
        width = parse_qs(parsed.query).get("width", ["960"])[0]
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
            resp = await client.get(
                "https://commons.wikimedia.org/w/api.php",
                params={"action": "query", "titles": f"File:{fname}", "prop": "imageinfo", "iiprop": "url", "iiurlwidth": width, "format": "json"},
            )
            resp.raise_for_status()
            for page in resp.json().get("query", {}).get("pages", {}).values():
                infos = page.get("imageinfo") or []
                if infos:
                    target = infos[0].get("thumburl") or infos[0].get("url")
                    if target:
                        ir = await client.get(target)
                        ir.raise_for_status()
                        return ir.content, ir.headers.get("content-type", "image/jpeg")
        return None
    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers=headers) as client:
            res = await client.get(url)
            res.raise_for_status()
            return Response(content=res.content, media_type=res.headers.get("content-type", "image/jpeg"), headers=cors_headers)
    except Exception as exc:
        if "wikimedia.org" in parsed.netloc:
            try:
                fb = await _try_wiki()
                if fb:
                    return Response(content=fb[0], media_type=fb[1], headers=cors_headers)
            except Exception:
                pass
            return Response(status_code=404, content=b"Wikimedia image unavailable", headers=cors_headers)
        return Response(status_code=502, content=str(exc).encode("utf-8"), headers=cors_headers)


# ==========================================
# 1. 全臺 22 縣市、行政區與熱門地標座標表
# ==========================================
TAIWAN_COORDS = {
    # 臺北市
    "台北車站": (25.0478, 121.5170), "臺北車站": (25.0478, 121.5170),
    "中正": (25.0324, 121.5183), "大同": (25.0560, 121.5100),
    "大稻埕": (25.0560, 121.5100), "中山": (25.0526, 121.5204),
    "松山": (25.0500, 121.5576), "大安": (25.0267, 121.5435),
    "東區": (25.0416, 121.5509), "公館": (25.0149, 121.5342),
    "萬華": (25.0352, 121.4998), "西門": (25.0422, 121.5081),
    "信義": (25.0330, 121.5654), "101": (25.0339, 121.5645),
    "士林": (25.0928, 121.5246), "北投": (25.1368, 121.5065),
    "內湖": (25.0830, 121.5904), "南港": (25.0553, 121.6071),
    "文山": (24.9897, 121.5705), "貓空": (24.9688, 121.5883),
    "台北": (25.0478, 121.5170), "臺北": (25.0478, 121.5170),
    # 新北市
    "板橋": (25.0134, 121.4670), "新北": (25.0134, 121.4670),
    "新莊": (25.0420, 121.4480), "輔大": (25.0353, 121.4324),
    "淡水": (25.1720, 121.4380), "八里": (25.1585, 121.4335),
    "三峽": (24.9344, 121.3690), "鶯歌": (24.9530, 121.3530),
    "三重": (25.0615, 121.4881), "蘆洲": (25.0849, 121.4737),
    "中和": (25.0020, 121.4980), "永和": (25.0079, 121.5169),
    "新店": (24.9676, 121.5417), "烏來": (24.8655, 121.5515),
    "土城": (24.9722, 121.4434), "樹林": (24.9906, 121.4205),
    "汐止": (25.0672, 121.6606), "林口": (25.0710, 121.3650),
    "瑞芳": (25.1090, 121.8062), "九份": (25.1099, 121.8452),
    "金山": (25.2217, 121.6378), "萬里": (25.1795, 121.6894),
    "深坑": (25.0022, 121.6159), "平溪": (25.0258, 121.7389),
    # 基隆・桃園・新竹・苗栗
    "基隆": (25.1316, 121.7387), "基隆廟口": (25.1282, 121.7436),
    "桃園": (24.9892, 121.3135), "桃園車站": (24.9892, 121.3135),
    "中壢": (24.9537, 121.2257), "青埔": (25.0133, 121.2147),
    "大溪": (24.8806, 121.2869), "龍潭": (24.8639, 121.2165),
    "新竹": (24.8016, 120.9716), "新竹車站": (24.8016, 120.9716),
    "竹北": (24.8387, 121.0177), "內灣": (24.7052, 121.1822),
    "苗栗": (24.5700, 120.8225), "三義": (24.4150, 120.7717),
    "南庄": (24.5997, 120.9989),
    # 臺中・彰化・南投・雲林
    "台中": (24.1373, 120.6869), "臺中": (24.1373, 120.6869),
    "台中車站": (24.1373, 120.6869), "臺中車站": (24.1373, 120.6869),
    "逢甲": (24.1788, 120.6467), "一中街": (24.1492, 120.6848),
    "勤美": (24.1511, 120.6636), "西屯": (24.1631, 120.6406),
    "豐原": (24.2541, 120.7231), "高美濕地": (24.3119, 120.5497),
    "彰化": (24.0816, 120.5385), "鹿港": (24.0566, 120.4348),
    "員林": (23.9592, 120.5700),
    "南投": (23.9157, 120.6639), "埔里": (23.9663, 120.9696),
    "日月潭": (23.8573, 120.9159), "清境": (24.0583, 121.1628),
    "溪頭": (23.6725, 120.7977),
    "雲林": (23.7092, 120.4313), "斗六": (23.7117, 120.5411),
    "虎尾": (23.7081, 120.4313), "北港": (23.5678, 120.3045),
    # 嘉義・臺南・高雄・屏東
    "嘉義": (23.4791, 120.4411), "嘉義車站": (23.4791, 120.4411),
    "文化路夜市": (23.4796, 120.4497), "阿里山": (23.5101, 120.8028),
    "台南": (22.9971, 120.2126), "臺南": (22.9971, 120.2126),
    "台南車站": (22.9971, 120.2126), "臺南車站": (22.9971, 120.2126),
    "安平": (23.0016, 120.1606), "中西區": (22.9922, 120.1973),
    "國華街": (22.9935, 120.1966), "奇美博物館": (22.9347, 120.2260),
    "高雄": (22.6396, 120.3021), "高雄車站": (22.6396, 120.3021),
    "左營": (22.6875, 120.3075), "駁二": (22.6201, 120.2816),
    "西子灣": (22.6258, 120.2643), "旗津": (22.6132, 120.2672),
    "美麗島": (22.6314, 120.3019), "巨蛋": (22.6659, 120.3024),
    "屏東": (22.6693, 120.4862), "墾丁": (21.9462, 120.7995),
    "恆春": (22.0041, 120.7440), "東港": (22.4651, 120.4485),
    # 宜蘭・花蓮・臺東・離島
    "宜蘭": (24.7546, 121.7582), "羅東": (24.6778, 121.7746),
    "礁溪": (24.8271, 121.7753), "頭城": (24.8591, 121.8225),
    "花蓮": (23.9929, 121.6012), "花蓮車站": (23.9929, 121.6012),
    "七星潭": (24.0285, 121.6285), "太魯閣": (24.1583, 121.6217),
    "瑞穗": (23.4976, 121.3769), "玉里": (23.3316, 121.3117),
    "台東": (22.7936, 121.1232), "臺東": (22.7936, 121.1232),
    "台東車站": (22.7936, 121.1232), "池上": (23.1262, 121.2194),
    "知本": (22.6923, 121.0114),
    "澎湖": (23.5712, 119.5793), "馬公": (23.5655, 119.5663),
    "金門": (24.4404, 118.3226), "馬祖": (26.1505, 119.9289),
    "連江": (26.1505, 119.9289),
}

# ==========================================
# 2. 官方資料候選池（載入 SQLite baego.db 全臺精選景點）
# ==========================================
TAIWAN_PLACES = []


def refresh_government_places():
    """載入 SQLite 資料庫中的全臺政府開放資料景點。"""
    global TAIWAN_PLACES
    rows = load_places()
    places = []
    seen_location_names = set()
    for r in rows:
        if r["lat"] is None or r["lon"] is None:
            continue
        norm_name = re.sub(r"[\s ()（）]", "", r["name"]).lower()
        duplicate_key = (r["city"], norm_name, round(float(r["lat"]), 2), round(float(r["lon"]), 2))
        if duplicate_key in seen_location_names:
            continue
        seen_location_names.add(duplicate_key)
        places.append({
            "id": r["id"], "name": r["name"],
            "lat": float(r["lat"]), "lon": float(r["lon"]),
            # Correct a known misclassified dessert attraction without rewriting
            # the shared SQLite database (safe for collaborators / VM sync).
            "category": ("shopping" if any(x in r["name"] for x in ("商圈", "商店街", "購物街", "夜市", "市場", "徒步區"))
                         else "cafe" if "第四信用合作社" in r["name"] else r["category"]),
            "indoor": bool(r["indoor"]),
            "source": "government", "source_type": r["source_type"],
            "city": r["city"], "district": r.get("district"),
            "address": r.get("address"),
            "description": r.get("description"),
            "website_url": r.get("website_url"),
            "image_url": r.get("image_url"),
            "service_time_info": r.get("service_time_info"),
            "price_per_person": r["price_per_person"],
            "price_is_estimate": r["price_is_estimate"],
            "quiet_score_estimate": (4 if r["category"] in ("cafe", "museum", "park") else 2),
            "photo_score_estimate": (4 if r["category"] in ("museum", "park") else 3),
            "start_time": r.get("start_time"),
            "end_time": r.get("end_time"),
        })
    TAIWAN_PLACES = places
    return places


# ==========================================
# 3. 規劃參數（可依實測調整）
# ==========================================
DEFAULT_COORDS = (25.0478, 121.5170)
TAIWAN_BBOX = (21.8, 26.5, 118.0, 122.2)  # 全臺含離島 lat_min, lat_max, lon_min, lon_max

TRANSPORT_PROFILE = {
    "開車":     {"speed": 32.0, "near": 8.0, "corridor": 4.0, "max_from_dest": 25.0, "max_hop": 12.0, "max_trip_km": 90.0},
    "機車":     {"speed": 30.0, "near": 6.0, "corridor": 3.0, "max_from_dest": 18.0, "max_hop": 9.0,  "max_trip_km": 50.0},
    "大眾運輸": {"speed": 22.0, "near": 5.0, "corridor": 2.5, "max_from_dest": 15.0, "max_hop": 7.0,  "max_trip_km": 60.0},
    "步行":     {"speed": 4.5,  "near": 1.5, "corridor": 0.8, "max_from_dest": 3.0,  "max_hop": 1.5,  "max_trip_km": 3.5},
}
MAX_TRAVEL_RATIO = 0.45

PREF_TO_CATEGORY = {
    "咖啡廳": "cafe", "室內展覽": "museum", "美食": "restaurant",
    "戶外散步": "park", "逛街購物": "shopping",
}

CATEGORY_COST_PP = {"cafe": 180, "museum": 100, "shopping": 250, "restaurant": 400, "park": 50}
PLACE_COST_PP = [
    ("故宮", 350), ("101", 600), ("湯屋", 500), ("纜車", 300), ("動物園", 100),
    ("臺北市立美術館", 30), ("新北市立美術館", 30), ("當代藝術館", 50),
    ("國立臺灣博物館", 30), ("紅毛城", 80), ("十三行", 80), ("黃金博物館", 80),
    ("陶瓷博物館", 80), ("林本源", 80), ("摩天輪", 200), ("藍染", 300), ("手拉坏", 350),
    ("北投溫泉博物館", 0), ("華山1914", 50), ("松山文創", 50), ("剝皮寮", 0),
    ("奇美博物館", 200), ("自然科學博物館", 100), ("臺灣美術館", 0), ("駁二", 50),
    ("海生館", 450), ("安平古堡", 70), ("赤崁樓", 70), ("阿里山", 300),
]
CATEGORY_STAY_MINS = {"cafe": 60, "museum": 90, "shopping": 90, "restaurant": 75, "park": 60}
CATEGORY_NOTE = {
    "cafe": "找個舒服的角落聊聊天、歇歇腳",
    "museum": "慢慢逛展，找一件彼此都喜歡的作品",
    "shopping": "逛逛選物與小店，替彼此挑個小禮物",
    "restaurant": "好好吃一頓，聊聊今天的心得",
    "park": "散步吹風、拍拍照，放慢腳步",
}

THEMES = [
    "文青慢活，注重空間與氛圍", "美食探索，吃得盡興", "浪漫散步與夜景感",
    "自然放鬆，遠離人潮", "文化藝術小旅行", "輕鬆好玩的小冒險",
    "在地生活感，像當地人一樣逛", "復古懷舊，老街與老屋",
]


class PlanRequest(BaseModel):
    start_location: str = "台北車站"
    start_lat: Optional[float] = Field(None, ge=21.0, le=27.0)
    start_lon: Optional[float] = Field(None, ge=117.0, le=123.0)
    destination: str = "幫我探索"
    transport: str = "開車"
    budget: str = "NT$ 2,000"
    duration: str = "6 小時"
    preferences: List[str] = ["咖啡廳"]
    rainy_indoor_priority: bool = True
    is_rainy: bool = False
    weather_available: bool = True
    quiet_priority: bool = False
    photo_priority: bool = False
    exclude_ids: List[str] = Field(default_factory=list)
    ai_mode: str = "date_flow"
    excluded_categories: List[str] = Field(default_factory=list)
    seed: Optional[int] = None
    departure_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    destination_mode: str = "auto"  # auto / area / endpoint
    start_at_destination: bool = False  # True: local touring starts at destination
    preferred_place_ids: List[str] = Field(default_factory=list)
    preference_mode: str = "prefer"  # prefer / must


# ==========================================
# 4. 地理工具
# ==========================================
def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    )
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


WALK_FIRST_KM = 0.8  # 很短的路段先按步行計算，不假裝每段都有公車


def leg_mode(km: float, transport: str) -> str:
    if transport == "大眾運輸" and km <= WALK_FIRST_KM:
        return "步行"
    return transport


def estimate_travel_minutes(km: float, transport: str) -> int:
    mode = leg_mode(km, transport)
    speed = TRANSPORT_PROFILE.get(mode, {"speed": 25.0})["speed"]
    moving_minutes = math.ceil((km * 1.3 / speed) * 60)
    # This is NOT a real transit schedule. When MaaS is unavailable, add a
    # conservative boarding/access buffer instead of claiming a 4-minute bus ride.
    access_buffer = 8 if mode == "大眾運輸" else 0
    return max(1 if km < 0.1 else 2, moving_minutes + access_buffer)


def _to_xy(lat: float, lon: float, lat0: float):
    return lon * 111.32 * math.cos(math.radians(lat0)), lat * 110.57


def route_metrics(p, a, b):
    lat0 = (a[0] + b[0]) / 2
    ax, ay = _to_xy(a[0], a[1], lat0)
    bx, by = _to_xy(b[0], b[1], lat0)
    px, py = _to_xy(p[0], p[1], lat0)
    dx, dy = bx - ax, by - ay
    seg2 = dx * dx + dy * dy
    if seg2 < 1e-6:
        return 0.0, math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / seg2
    tc = min(1.0, max(0.0, t))
    return t, math.hypot(px - (ax + tc * dx), py - (ay + tc * dy))


# ==========================================
# 5. 地點解析（全臺地標表 → 22 萬筆 SQLite → Nominatim）
# ==========================================
def _normalize(text: str) -> str:
    return (text or "").replace("臺", "台").strip()


def lookup_coords(location: str):
    """依序比對全臺地標表、已載入景點、以及 SQLite 22 萬筆資料表。"""
    raw = (location or "").strip()
    clean = _normalize(raw)
    if len(clean) < 2:
        return None

    best = None
    for name, coords in TAIWAN_COORDS.items():
        norm_key = _normalize(name)
        if norm_key in clean and (best is None or len(norm_key) > len(best[0])):
            best = (norm_key, coords)
    if best:
        return best[1]

    for p in TAIWAN_PLACES:
        norm_p = _normalize(p["name"])
        if clean in norm_p or norm_p in clean:
            return (p["lat"], p["lon"])

    try:
        hit = find_location_by_name(raw)
        if hit:
            return (hit["lat"], hit["lon"])
    except Exception:
        pass

    return None


def get_taiwan_coords(location: str):
    """給 /weather 用：找不到就預設台北車站。"""
    return lookup_coords(location) or DEFAULT_COORDS


def _in_taiwan(lat: float, lon: float) -> bool:
    la0, la1, lo0, lo1 = TAIWAN_BBOX
    return la0 <= lat <= la1 and lo0 <= lon <= lo1


async def geocode_nominatim(query: str):
    """用 OpenStreetMap Nominatim 解析全臺任意地址或地標。"""
    try:
        async with httpx.AsyncClient(
            timeout=5.0, headers={"User-Agent": "BaeGo/1.0 (taiwan-date-planner)"}
        ) as client:
            res = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": query, "format": "jsonv2", "limit": 1,
                        "countrycodes": "tw", "accept-language": "zh-TW"},
            )
            data = res.json()
            if data:
                lat, lon = float(data[0]["lat"]), float(data[0]["lon"])
                if _in_taiwan(lat, lon):
                    return (lat, lon)
    except Exception as e:
        print("⚠️ Nominatim 解析失敗:", e)
    return None


async def resolve_location(text: str):
    """回傳 ((lat, lon), 是否成功解析)。"""
    coords = lookup_coords(text)
    if coords:
        return coords, True
    if ENABLE_NOMINATIM_GEOCODE and _normalize(text):
        geo = await geocode_nominatim(text.strip())
        if geo:
            return geo, True
    return DEFAULT_COORDS, False


# ==========================================
# 7. 花費估算：每站花費 + 交通費（含回程）
# ==========================================
def place_cost_pp(p: dict) -> int:
    if p.get("price_per_person") is not None:
        return int(p["price_per_person"])
    for kw, cost in PLACE_COST_PP:
        if kw in p["name"]:
            return cost
    return CATEGORY_COST_PP.get(p["category"], 150)


def place_cost_total(p: dict) -> int:
    return place_cost_pp(p) * 2


def parse_budget(text: str) -> int:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0


PARKING_PER_STOP = {"開車": 60, "機車": 20}


def leg_cost(km: float, transport: str) -> int:
    transport = leg_mode(km, transport)
    road = km * 1.3
    if transport == "步行":
        return 0
    if transport == "大眾運輸":
        return int(round(2 * (15 + 1.2 * road)))
    if transport == "機車":
        return int(round(1.2 * road))
    return int(round(3.0 * road))


def route_legs(ordered: list, start, endpoint=None) -> list:
    # 探索模式不指定終點：不強加回程；指定目的地：一定計算最後一段。
    pts = [start] + [(p["lat"], p["lon"]) for p in ordered]
    if endpoint is not None:
        pts.append(endpoint)
    return [haversine_km(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1)]


def transport_cost(ordered: list, start, transport: str, endpoint=None) -> int:
    legs = route_legs(ordered, start, endpoint)
    return sum(leg_cost(k, transport) for k in legs) + PARKING_PER_STOP.get(transport, 0) * len(ordered)


def travel_minutes_oneway(ordered: list, start, transport: str, endpoint=None) -> int:
    legs = route_legs(ordered, start, endpoint)
    return sum(estimate_travel_minutes(k, transport) for k in legs)


def transport_reserve(start, dest, n: int, transport: str) -> int:
    d = haversine_km(start[0], start[1], dest[0], dest[1])
    # An explicit destination is an endpoint, not an assumed return trip.
    return int(leg_cost(d, transport) + max(0, n - 1) * leg_cost(1.5, transport)
               + PARKING_PER_STOP.get(transport, 0) * n)


# ==========================================
# 8. 候選地點篩選：沿途順路 or 目的地周邊（含地理距離限制）
# ==========================================
def build_candidates(pool: list, start, dest, has_dest: bool, prof: dict, n: int):
    min_needed = max(n + 3, 8)
    cands: list = []
    for scale in (1.0, 1.5, 2.2):
        cands = []
        for p in pool:
            d_dest = haversine_km(dest[0], dest[1], p["lat"], p["lon"])
            if d_dest > prof["max_from_dest"]:
                continue
            if has_dest:
                t, d_line = route_metrics((p["lat"], p["lon"]), start, dest)
                near = d_dest <= prof["near"] * scale
                on_route = -0.05 <= t <= 1.05 and d_line <= prof["corridor"] * scale
                if not (near or on_route):
                    continue
                fit = min(d_dest, d_line) if on_route else d_dest
                is_near = d_dest <= prof["near"]
            else:
                if d_dest > prof["near"] * 1.5 * scale:
                    continue
                t, fit, is_near = 0.0, d_dest, True
            cands.append({**p, "d_dest": d_dest, "t": t, "fit": fit, "near": is_near})
        if len(cands) >= min_needed:
            return cands, "ok"

    if cands:
        return cands, ("ok" if len(cands) >= n else "few")

    ranked = sorted(pool, key=lambda p: haversine_km(dest[0], dest[1], p["lat"], p["lon"]))
    cands = []
    for p in ranked[: n + 2]:
        d = haversine_km(dest[0], dest[1], p["lat"], p["lon"])
        cands.append({**p, "d_dest": d, "t": 0.0, "fit": d, "near": True})
    return cands, "fallback"


# ==========================================
# 9. 近期推薦記憶
# ==========================================
_RECENT: dict = {}
_RECENT_MAX_KEYS = 300


def _history_key(req: PlanRequest):
    return (_normalize(req.start_location), _normalize(req.destination), req.transport)


def get_recent(req: PlanRequest) -> Counter:
    c: Counter = Counter()
    for ids in _RECENT.get(_history_key(req), []):
        c.update(ids)
    return c


def get_recent_sets(req: PlanRequest) -> list:
    return [frozenset(ids) for ids in _RECENT.get(_history_key(req), [])]


def remember_plan(req: PlanRequest, ids: list):
    key = _history_key(req)
    if key not in _RECENT:
        if len(_RECENT) >= _RECENT_MAX_KEYS:
            _RECENT.pop(next(iter(_RECENT)))
        _RECENT[key] = deque(maxlen=5)
    _RECENT[key].append(list(ids))


# ==========================================
# 10. 多元選點（演算法版）
# ==========================================
def _pick_once(cands: list, n: int, desired: set, indoor_mode: bool, stop_budget: Optional[int],
               prof: dict, want_meal: bool, rng: random.Random, recent: Counter,
               cost_weight: float = 0.0, preferences=(), preferred_ids=()) -> list:
    chosen: list = []
    pool = list(cands)
    cat_cap = max(1, math.ceil(n / 2))
    total = 0

    def score(p, strict: bool):
        cost = place_cost_total(p)
        if stop_budget is not None and total + cost > stop_budget:
            return None
        cats = [c["category"] for c in chosen]
        if strict:
            if cats.count(p["category"]) >= cat_cap:
                return None
            if p["near"]:
                near_chosen = [c for c in chosen if c["near"]]
                if near_chosen and min(haversine_km(c["lat"], c["lon"], p["lat"], p["lon"]) for c in near_chosen) > prof["max_hop"]:
                    return None
            elif sum(1 for c in chosen if not c["near"]) >= n // 2:
                return None
        s = -0.6 * p["fit"]
        s += 8.0 * len(matching_preferences(p, preferences))
        if str(p["id"]) in preferred_ids:
            s += 35.0
        if p["category"] in desired:
            s += 3.0 if p["category"] not in cats else 1.0
        s -= 4.0 * cats.count(p["category"])
        if want_meal and p["category"] == "restaurant" and "restaurant" not in cats:
            # Strongly prefer one actual dining venue when a real candidate exists.
            # Do not bypass opening hours, time, geography or budget constraints.
            s += 18.0
        if indoor_mode and not p["indoor"]:
            s -= 8.0
        elif not indoor_mode and len(chosen) >= 2 and all(c["indoor"] == p["indoor"] for c in chosen):
            s -= 1.0
        ref = [c for c in chosen if c["near"]] if p["near"] else []
        if ref:
            s -= 0.5 * min(haversine_km(c["lat"], c["lon"], p["lat"], p["lon"]) for c in ref)
        s -= 4.5 * recent.get(p["id"], 0)
        s -= cost_weight * cost / 100.0
        return s + rng.uniform(0, 3.0)

    for _ in range(n):
        best, best_s = None, -1e9
        for strict in (True, False):
            for p in pool:
                s = score(p, strict)
                if s is not None and s > best_s:
                    best, best_s = p, s
            if best:
                break
        if not best:
            break
        chosen.append(best)
        pool.remove(best)
        total += place_cost_total(best)
    return chosen


def evaluate_plan(picks: list, start, transport: str, budget: int, total_mins: int):
    ordered = order_stops(picks, start)
    stop_cost = sum(place_cost_total(p) for p in picks)
    t_cost = transport_cost(ordered, start, transport)
    total = stop_cost + t_cost
    over = bool(budget) and total > budget
    over_time = travel_minutes_oneway(ordered, start, transport) > MAX_TRAVEL_RATIO * total_mins
    return over, over_time, total, stop_cost, t_cost


def pick_stops(cands, n, desired, indoor_mode, budget, stop_budget, start,
               prof, transport, total_mins, want_meal, rng, recent, recent_sets=(), tries=40,
                preferences=(), preferred_ids=()):
    results = []
    for _ in range(tries):
        picks = _pick_once(cands, n, desired, indoor_mode, stop_budget, prof, want_meal, rng, recent,
                           preferences=preferences, preferred_ids=preferred_ids)
        if len(picks) < n:
            continue
        over, over_time, total, _, _ = evaluate_plan(picks, start, transport, budget, total_mins)
        results.append(((over, over_time), picks, total))

    if results:
        best_key = min(k for k, _, _ in results)
        if not best_key[0]:
            group = [p for k, p, _ in results if k == best_key]
            fresh = [g for g in group if frozenset(c["id"] for c in g) not in recent_sets]
            group = fresh or group
            weights = [len({c["category"] for c in g}) ** 2 for g in group]
            return rng.choices(group, weights=weights, k=1)[0], {
                "over_budget": False, "over_time": bool(best_key[1])}

    cheap = []
    for _ in range(tries):
        picks = _pick_once(cands, n, desired, indoor_mode, None, prof, want_meal, rng, recent,
                           cost_weight=3.0, preferences=preferences, preferred_ids=preferred_ids)
        if picks:
            over, over_time, total, _, _ = evaluate_plan(picks, start, transport, budget, total_mins)
            cheap.append((total, picks, over_time))
    if not cheap:
        return [], {"over_budget": True, "over_time": False}
    total, picks, over_time = min(cheap, key=lambda x: x[0])
    return picks, {"over_budget": bool(budget) and total > budget, "over_time": over_time}


def validate_selection(picks: list, n: int, prof: dict, start, transport: str,
                       budget: int, total_mins: int, recent_sets=()) -> Optional[str]:
    if len(picks) != n:
        return f"必須剛好選 {n} 個「不重複且存在於清單」的 id，你只給了 {len(picks)} 個有效的"
    if frozenset(p["id"] for p in picks) in recent_sets:
        return "這組地點和最近推薦過的行程一模一樣，請換一組不同的組合"
    cat_cap = max(1, math.ceil(n / 2))
    if any(v > cat_cap for v in Counter(p["category"] for p in picks).values()):
        return f"同一類型最多只能選 {cat_cap} 個"
    if sum(1 for p in picks if not p["near"]) > n // 2:
        return f"「沿途順路」的地點最多只能選 {n // 2} 個，其餘要選「目的地周邊」"
    near_picks = [p for p in picks if p["near"]]
    if len(near_picks) > 1:
        for p in near_picks:
            nearest = min(haversine_km(p["lat"], p["lon"], q["lat"], q["lon"]) for q in near_picks if q is not p)
            if nearest > prof["max_hop"]:
                return "目的地周邊的地點彼此距離太遠，請選更集中的組合"
    over, over_time, total, stop_cost, t_cost = evaluate_plan(picks, start, transport, budget, total_mins)
    if over:
        return (f"地點花費 NT${stop_cost} + 交通費約 NT${t_cost} = NT${total}，超過預算 NT${budget}，"
                "請改選較便宜的地點")
    if over_time:
        return "單程交通時間太長，請選更集中、更近的地點"
    return None


def order_stops(stops: list, start) -> list:
    en_route = sorted([s for s in stops if not s["near"]], key=lambda s: s["t"])
    anchors = [s for s in stops if s["near"]]
    chain = list(en_route)
    cur = (chain[-1]["lat"], chain[-1]["lon"]) if chain else start
    while anchors:
        nxt = min(anchors, key=lambda s: haversine_km(cur[0], cur[1], s["lat"], s["lon"]))
        anchors.remove(nxt)
        chain.append(nxt)
        cur = (nxt["lat"], nxt["lon"])
    return chain


# ==========================================
# 11. Gemini 選點與推薦說明
# ==========================================
def build_shortlist(cands: list, rng: random.Random, recent: Counter, per_cat: int = 4) -> list:
    by_cat: dict = {}
    for p in sorted(cands, key=lambda p: p["fit"]):
        by_cat.setdefault(p["category"], []).append(p)
    out = []
    for lst in by_cat.values():
        top = lst[:8]
        fresh = [p for p in top if recent.get(p["id"], 0) == 0]
        base = fresh if len(fresh) >= per_cat else top
        out += rng.sample(base, min(per_cat, len(base)))
    rng.shuffle(out)
    return out


async def ask_gemini(req: PlanRequest, n: int, shortlist: list, anchor_name: str,
                     has_dest: bool, indoor_mode: bool, total_hours: int,
                     stop_budget: Optional[int], reserve: int, theme: str,
                     avoid_names: list, feedback: Optional[str]):
    if not GEMINI_API_KEY:
        return None
    cat_cap = max(1, math.ceil(n / 2))
    lines = "\n".join(
        f"- {p['id']}｜{p['name']}｜{p['category']}｜{'室內' if p['indoor'] else '戶外'}"
        f"｜離{anchor_name} {p['d_dest']:.1f} km｜{'目的地周邊' if p['near'] else '沿途順路'}"
        f"｜雙人約 NT${place_cost_total(p)}"
        for p in shortlist
    )
    budget_rule = (
        f"4. 預算是硬性上限：所選 {n} 個地點的「雙人約」花費加總不得超過 NT${stop_budget}"
        f"（總預算 {req.budget}，已預留約 NT${reserve} 交通費）。\n"
        if stop_budget is not None else "4. 使用者未限制預算，但仍請合理控制花費。\n"
    )
    avoid = f"\n- 最近已推薦過、請盡量避開：{'、'.join(avoid_names)}" if avoid_names else ""
    retry = f"\n\n【上一次的答案有問題，請修正】{feedback}" if feedback else ""
    prompt = (
        f"你是台灣約會與旅遊行程規劃師「BaeGo 陪走」。請從【候選地點清單】中，挑選剛好 {n} 個地點組成一趟約會行程。\n\n"
        "【使用者條件】\n"
        f"- 出發地：{req.start_location}\n"
        f"- 目的地：{req.destination if has_dest else '未指定（以出發地周邊探索）'}\n"
        f"- 交通方式：{req.transport}\n"
        f"- 雙人預算：{req.budget}\n"
        f"- 總時間：{req.duration}\n"
        f"- 活動偏好：{'、'.join(req.preferences)}\n"
        f"- AI 模式：{AI_MODES.get(req.ai_mode, '平衡推薦')}\n"
        f"- 排除類別（不得選用）：{'、'.join(req.excluded_categories) or '無'}\n"
        f"- 雨天室內優先：{'是，請避免戶外景點' if indoor_mode else '否'}\n"
        f"- 本次行程氛圍主題：{theme}（僅作風格參考，仍須符合偏好與規則）{avoid}\n\n"
        "【挑選規則】\n"
        "1. 只能使用清單內的 id，不可新增、改名或自行編造地點與座標。\n"
        f"2. 行程要多元：同一類型最多 {cat_cap} 個，並搭配吃/喝/逛/走、室內/戶外的不同體驗。\n"
        f"3. 要順路：至少一半以上要選「目的地周邊」，「沿途順路」的最多選 {n // 2} 個，彼此不要繞遠。\n"
        f"{budget_rule}"
        f"5. {'總時間較長，請安排一個 restaurant 作為正餐。' if total_hours >= 5 else '時間較短，以輕鬆不趕為原則。'}\n"
        "6. 盡量符合活動偏好；排除規則優先於首頁偏好。\n"
        "7. 約會節奏：若清單有咖啡廳與餐廳，請以咖啡廳開場、餐廳結尾；省錢優先：總額越低越好；順路優先：縮短移動；多元體驗：盡量不同類型。\n\n"
        f"【候選地點清單】\n{lines}{retry}\n\n"
        "請只回傳 JSON，格式如下：\n"
        '{"title": "10字以內標題", "reason": "35字以內推薦原因", '
        '"stops": [{"id": "清單中的id", "stay_mins": 整數分鐘, "note": "20字以內的玩法小提醒"}]}'
    )
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json", temperature=1.0
                ),
            ),
            timeout=25,
        )
        return json.loads(response.text)
    except Exception as e:
        print("❌ Gemini 呼叫失敗:", e)
        return None


def parse_ai_picks(ai: dict, by_id: dict, n: int):
    picked, hints, notes, seen = [], {}, {}, set()
    for s in (ai or {}).get("stops", []):
        pid = s.get("id") if isinstance(s, dict) else None
        if pid in by_id and pid not in seen:
            seen.add(pid)
            picked.append(by_id[pid])
            try:
                hints[pid] = int(s.get("stay_mins"))
            except (TypeError, ValueError):
                pass
            if s.get("note"):
                notes[pid] = str(s["note"])
    return picked[:n], hints, notes


# ==========================================
# 12. 時間軸
# ==========================================
GOOGLE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
TAIPEI_TZ = timezone(timedelta(hours=8))


def _local_departure(value: Optional[datetime]) -> datetime:
    if value is None:
        return datetime.now(TAIPEI_TZ) + timedelta(minutes=10)
    if value.tzinfo is None:
        return value.replace(tzinfo=TAIPEI_TZ)
    return value.astimezone(TAIPEI_TZ)


async def _google_leg_minutes(start, dest, transport: str, when: datetime):
    key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not key or transport not in ("開車", "步行"):
        return None
    mode = "DRIVE" if transport == "開車" else "WALK"
    body = {
        "origin": {"location": {"latLng": {"latitude": start[0], "longitude": start[1]}}},
        "destination": {"location": {"latLng": {"latitude": dest[0], "longitude": dest[1]}}},
        "travelMode": mode,
    }
    if mode == "DRIVE" and when > datetime.now(TAIPEI_TZ):
        body["departureTime"] = when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            res = await client.post(
                GOOGLE_ROUTES_URL, json=body,
                headers={
                    "X-Goog-Api-Key": key,
                    "X-Goog-FieldMask": "routes.duration,routes.distanceMeters",
                    "Content-Type": "application/json",
                },
            )
            res.raise_for_status()
            options = res.json().get("routes", [])
            if not options:
                return None
            first = options[0]
            seconds = float(str(first["duration"]).removesuffix("s"))
            meters = float(first["distanceMeters"])
            if seconds < 0 or meters < 0:
                return None
            return max(1, math.ceil(seconds / 60)), meters / 1000
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as exc:
        print(f"Google Routes 無法取得路程（{type(exc).__name__}），改用模型估算")
        return None


async def build_timeline(ordered: list, start, transport: str, total_mins: int,
                         departure_at: datetime, hints: dict, fixed_stays: bool = False,
                         transit_session: Optional[TransitSession] = None):
    preliminary = []
    cur = start
    for p in ordered:
        km = haversine_km(cur[0], cur[1], p["lat"], p["lon"])
        preliminary.append(estimate_travel_minutes(km, transport))
        cur = (p["lat"], p["lon"])
    travel_estimate = sum(preliminary)
    weights = [hints.get(p["id"]) or CATEGORY_STAY_MINS.get(p["category"], 75) for p in ordered]
    avail = max(30 * len(ordered), total_mins - travel_estimate)
    scale = min(1.8, avail / max(1, sum(weights)))
    stays = ([max(30, int(w)) for w in weights] if fixed_stays else
             [int(min(180, max(30, round(w * scale / 15) * 15))) for w in weights])

    t = departure_at
    cur = start
    items = []
    total_km = 0.0
    total_travel = 0
    used_google = False
    for p, stay in zip(ordered, stays):
        straight_km = haversine_km(cur[0], cur[1], p["lat"], p["lon"])
        km = straight_km * 1.3
        mins = estimate_travel_minutes(straight_km, transport)
        source = "estimated"
        actual_mode = leg_mode(straight_km, transport)
        if transport == "大眾運輸" and actual_mode != "步行" and transit_session is not None:
            leg = await transit_session.leg(cur, (p["lat"], p["lon"]), t)
            if leg is not None:
                mins = leg.minutes
                source = leg.source
        elif transport in ("開車", "步行"):
            live = await _google_leg_minutes(cur, (p["lat"], p["lon"]), transport, t)
            if live is not None:
                mins, km = live
                source = "google_routes"
                used_google = True
        depart = t
        arrival = t + timedelta(minutes=mins)
        wait_minutes = 0
        hours = _simple_daily_hours(p)
        if hours is not None and not _is_officially_closed(p, arrival):
            opens = arrival.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=hours[0])
            if arrival < opens:
                wait_minutes = math.ceil((opens - arrival).total_seconds() / 60)
                arrival = opens
        leaves = arrival + timedelta(minutes=stay)
        cost_pp = place_cost_pp(p)
        items.append({
            "time": arrival.strftime("%H:%M"),
            "arrival_time": arrival.isoformat(timespec="seconds"),
            "departure_from_previous": depart.isoformat(timespec="seconds"),
            "leave_time": leaves.isoformat(timespec="seconds"),
            "travel_minutes": mins,
            "leg_transport_mode": actual_mode,
            "wait_before_open_minutes": wait_minutes,
            "travel_distance_km": round(km, 2),
            "travel_distance_is_estimate": source != "google_routes",
            "travel_time_source": source,
            "opening_hours_status": _opening_status(p, arrival, leaves),
            "opening_hours_verified_live": False,
            "opening_hours_source": (_official_venue_hours(p) or {}).get("source_url"),
            "stay_minutes": stay,
            "name": p["name"],
            "stay": f"停留 {stay // 60} 小時" if stay % 60 == 0 else f"停留 {stay} 分鐘",
            "travel": (f"{actual_mode}約 {mins} 分" +
                       ("（TDX MaaS）" if source == "tdx_maas" else
                        "（Google Routes）" if source == "google_routes" else "（估算）")),
            "category": p["category"],
            "lat": p["lat"], "lon": p["lon"], "id": p["id"],
            "address": p.get("address"), "city": p.get("city"),
            "source_type": p.get("source_type"),
            "source": p.get("source", "government"),
            "price_is_estimate": bool(p.get("price_is_estimate", True)),
            "website_url": p.get("website_url"),
            "image_url": p.get("image_url"),
            "service_time_info": p.get("service_time_info"),
            "cost_pp": cost_pp, "cost_total": cost_pp * 2,
            "cost": f"雙人約 NT$ {cost_pp * 2:,}" if cost_pp else "免費",
        })
        t = leaves
        cur = (p["lat"], p["lon"])
        total_km += km
        total_travel += mins
    return items, total_km, total_travel, t, used_google


async def destination_transfer(last_position, endpoint, transport: str, when: datetime,
                               transit_session: Optional[TransitSession] = None) -> dict:
    """行程末段至固定目的地；無外部 API 時明確標為估算，不臆造公車班次。"""
    straight_km = haversine_km(last_position[0], last_position[1], endpoint[0], endpoint[1])
    mode = leg_mode(straight_km, transport)
    km = straight_km * 1.3
    minutes = estimate_travel_minutes(straight_km, transport)
    source = "estimated"
    if transport == "大眾運輸" and mode != "步行" and transit_session is not None:
        leg = await transit_session.leg(last_position, endpoint, when)
        if leg is not None:
            minutes = leg.minutes
            source = leg.source
    elif transport in ("步行", "開車"):
        live = await _google_leg_minutes(last_position, endpoint, transport, when)
        if live is not None:
            minutes, km = live
            source = "google_routes"
    return {
        "travel_minutes": minutes,
        "travel_distance_km": round(km, 2),
        "travel_distance_is_estimate": source != "google_routes",
        "travel_time_source": source,
        "leg_transport_mode": mode,
        "departure_time": when.isoformat(timespec="seconds"),
        "arrival_time": (when + timedelta(minutes=minutes)).isoformat(timespec="seconds"),
        "cost_estimate": leg_cost(straight_km, transport),
    }


# ==========================================
# 12b. 限時行程：保守的營業時間解析 + 候選路線最佳化
# ==========================================
# Only official, source-attributed exceptions; never generalize a market's hours
# to every individual stall. No database mutation is required.
OFFICIAL_VENUE_HOURS = {
    "臺中市:第二市場": {"hours": (7 * 60, 15 * 60), "closed_weekday": 0,
                 "source_url": "https://www.economic.taichung.gov.tw/47934/post"},
}


def _official_venue_hours(place: dict):
    name = str(place.get("name", "")).replace("臺", "台").strip()
    city = str(place.get("city", "")).replace("臺", "台")
    # Exact venue name only. Avoid matching e.g. "第二市場附近餐廳".
    if city == "台中市" and name in ("第二市場", "臺中第二市場", "台中第二市場"):
        return OFFICIAL_VENUE_HOURS["臺中市:第二市場"]
    return None


def _is_officially_closed(place: dict, arrives: datetime):
    data = _official_venue_hours(place)
    return bool(data and arrives.weekday() == data["closed_weekday"])


def _simple_daily_hours(place: dict):
    official = _official_venue_hours(place)
    if official:
        return official["hours"]
    raw = str(place.get("service_time_info") or "").strip()
    if not raw or len(raw) > 100:
        return None
    if any(x in raw for x in ("星期", "週", "周", "禮拜", "公休", "休館", "休息", "例假", "假日", "每日不同")):
        return None
    if "24小時" in raw or "24 小時" in raw:
        return (0, 1440)
    m = re.fullmatch(r"\s*(?:每日|每天|營業時間[:：]?)?\s*([01]?\d|2[0-3]):([0-5]\d)\s*[-–—~～至]\s*([01]?\d|2[0-3]):([0-5]\d)\s*", raw)
    if not m:
        return None
    a = int(m[1]) * 60 + int(m[2])
    b = int(m[3]) * 60 + int(m[4])
    if b <= a:
        return None
    return a, b


def _opening_status(place: dict, arrives: datetime, leaves: datetime) -> str:
    if _is_officially_closed(place, arrives):
        return "outside_hours"
    hours = _simple_daily_hours(place)
    if hours is None:
        return "unverified"
    a, b = hours
    if arrives.date() != leaves.date():
        return "outside_hours"
    begin = arrives.hour * 60 + arrives.minute
    end = leaves.hour * 60 + leaves.minute
    return "matches_listed_hours" if a <= begin and end <= b else "outside_hours"


def _route_score_and_schedule(order: list, start, transport: str, depart: datetime,
                              deadline: datetime, stay_mins: list, endpoint=None):
    current = depart
    pos = start
    sum_minutes = 0
    unknown = 0
    for place, stay in zip(order, stay_mins):
        km = haversine_km(pos[0], pos[1], place["lat"], place["lon"])
        minutes = estimate_travel_minutes(km, transport)
        arrive = current + timedelta(minutes=minutes)
        if _is_officially_closed(place, arrive):
            return None
        hours = _simple_daily_hours(place)
        if hours is not None:
            opens = arrive.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=hours[0])
            if arrive < opens:
                arrive = opens
        leave = arrive + timedelta(minutes=stay)
        if leave > deadline:
            return None
        status = _opening_status(place, arrive, leave)
        if status == "outside_hours":
            return None
        unknown += status == "unverified"
        # At night, daytime-oriented public markets are not suitable even if
        # the government dataset omitted opening hours. Exact known official
        # market hours are handled above; this is only a weak score penalty.
        if status == "unverified" and arrive.hour >= 18 and "市場" in str(place.get("name", "")) and "夜市" not in str(place.get("name", "")):
            unknown += 3
        current = leave
        pos = (place["lat"], place["lon"])
        sum_minutes += minutes
    if endpoint is not None:
        km = haversine_km(pos[0], pos[1], endpoint[0], endpoint[1])
        last_minutes = estimate_travel_minutes(km, transport)
        current += timedelta(minutes=last_minutes)
        sum_minutes += last_minutes
        if current > deadline:
            return None
    return (sum_minutes, unknown, current)


def _experience_kind(place: dict) -> str:
    """Different categories can still represent the same experience (e.g., two night markets)."""
    name = str(place.get("name", ""))
    if "夜市" in name:
        return "night_market"
    return str(place.get("category", "other"))


def _experience_repeats(places: list) -> int:
    kinds = [_experience_kind(p) for p in places]
    return len(kinds) - len(set(kinds))


def _destination_mode(req: PlanRequest, has_dest: bool) -> str:
    if req.destination_mode not in ("auto", "area", "endpoint"):
        raise HTTPException(422, detail="destination_mode 只支援 auto、area、endpoint")
    if not has_dest:
        return "explore"
    if req.destination_mode != "auto":
        return req.destination_mode
    # Known leisure districts are destinations users commonly want time to explore.
    leisure_area_names = ("勤美", "審計新村", "駁二", "西門町", "逢甲", "大稻埕", "淡水老街", "安平老街")
    return "area" if any(key in req.destination for key in leisure_area_names) else "endpoint"


def _best_order_within_window(chosen: list, start, transport: str,
                              depart: datetime, deadline: datetime, hints: dict,
                              alternatives: Optional[list] = None,
                              budget: int = 0, desired: Optional[set] = None,
                              ai_mode: str = "balanced", enforce_date_flow: bool = False,
                              endpoint=None, preferred_ids=(), preferences=()):
    if not chosen:
        return [], {}
    desired = desired or set()
    pool = []
    seen = set()
    favorite_ids_for_order = set(map(str, preferred_ids))
    extras = sorted(alternatives or [], key=lambda p: (
        str(p["id"]) not in favorite_ids_for_order,
        -len(matching_preferences(p, preferences)),
        _simple_daily_hours(p) is None,
        p.get("category") not in desired,
        (place_cost_total(p) if ai_mode == "budget" else p.get("fit", 999)),
        (p.get("fit", 999) if ai_mode == "budget" else place_cost_total(p)),
    ))
    # Reserve room for at least one plausible place from each requested category.
    # Without this, the top 10 may consist mainly of nearby restaurants / night markets.
    endpoint_candidates = []
    if not enforce_date_flow and desired:
        for category in sorted(desired):
            matching = next((p for p in extras if p.get("category") == category), None)
            if matching is not None:
                endpoint_candidates.append(matching)
    if enforce_date_flow:
        for needed in ("cafe", "restaurant"):
            match = next((p for p in list(chosen) + extras if p["category"] == needed), None)
            if match is not None:
                endpoint_candidates.append(match)
    for p in endpoint_candidates + [p for p in extras if str(p["id"]) in favorite_ids_for_order] + list(chosen) + extras:
        if p["id"] not in seen:
            seen.add(p["id"])
            pool.append(p)
        if len(pool) >= 10:
            break
    max_count = min(len(chosen), len(pool), 5)
    for count in range(max_count, 0, -1):
        best = None
        for order in permutations(pool, count):
            if enforce_date_flow and not date_flow_valid(order):
                continue
            if budget and sum(place_cost_total(p) for p in order) + transport_cost(list(order), start, transport, endpoint) > budget:
                continue
            default_stays = [max(30, min(120, int(hints.get(p["id"]) or CATEGORY_STAY_MINS.get(p["category"], 60)))) for p in order]
            result = _route_score_and_schedule(order, start, transport, depart, deadline, default_stays, endpoint)
            stays = default_stays
            if result is None:
                stays = [30] * len(order)
                result = _route_score_and_schedule(order, start, transport, depart, deadline, stays, endpoint)
            if result is None:
                continue
            minutes, unknown, finish = result
            price = sum(place_cost_total(p) for p in order) + transport_cost(list(order), start, transport, endpoint)
            score = score_mode_order(order, minutes, price, ai_mode, desired, unknown, finish)
            if ai_mode in ("route", "balanced", "variety"):
                # A little more travel is acceptable for fulfilling preferences,
                # but avoid trading a huge detour for category variety.
                coverage = len({p["category"] for p in order} & desired)
                missing = max(0, min(len(desired), len(order)) - coverage)
                repeats = _experience_repeats(list(order))
                adjusted_minutes = minutes + missing * 12 + repeats * 15
                if ai_mode == "route":
                    score = (adjusted_minutes, missing, repeats, price, unknown, finish)
                elif ai_mode == "balanced":
                    score = (missing, repeats, adjusted_minutes, unknown, price, finish)
                else:
                    score = (missing, repeats, *score)
            # Prefer wishlist inclusion and matched interests before secondary route score.
            # Do not bypass budget, time window, opening hours, or excluded categories.
            score = (-sum(str(p["id"]) in favorite_ids_for_order for p in order),
                     -len(set().union(*(matching_preferences(p, preferences) for p in order))),
                     *score)
            # 同分時鼓勵較低折返路程；順路模式已將終點路段計入 minutes。
            if endpoint is not None:
                distance = sum(route_legs(list(order), start, endpoint))
                score = (*score, distance)
            if best is None or score < best[0]:
                best = (score, list(order), {p["id"]: stay for p, stay in zip(order, stays)})
        if best is not None:
            return best[1], best[2]
    return [], {}


# ==========================================
# 13. API
# ==========================================
@app.get("/")
def read_root():
    return {"message": "BaeGo 全臺版 API 啟動成功！"}


@app.get("/places")
def get_places(city: Optional[str] = None, category: Optional[str] = None,
               keyword: Optional[str] = None, include_all: bool = False,
               limit: int = Query(default=100, ge=1, le=1000)):
    """查詢 SQLite 全臺開放資料；預設查詢精選景點池，設定 include_all=true 可查全表 22 萬筆。"""
    normalized_city = city.replace("台", "臺").strip() if city else None
    if include_all:
        rows = search_places_sql(city=normalized_city, category=category, keyword=keyword, limit=limit)
    else:
        try:
            rows = refresh_government_places()
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"資料庫連線失敗：{exc}") from exc
        if normalized_city:
            rows = [p for p in rows if normalized_city in p["city"]]
        if category:
            rows = [p for p in rows if p["category"] == category]
        if keyword:
            kw = keyword.strip().lower()
            rows = [p for p in rows if kw in p["name"].lower() or kw in (p.get("address") or "").lower()]
        rows = rows[:limit]

    return [
        {"id": p["id"], "name": p["name"], "category": p["category"],
         "price": int(p["price_per_person"]), "price_is_estimate": p["price_is_estimate"],
         "city": p["city"], "district": p["district"], "address": p["address"],
         "lat": p["lat"], "lon": p["lon"], "source_type": p["source_type"],
         "source": "government", "website_url": p["website_url"], "image_url": p["image_url"]}
        for p in rows
    ]


# BAEGO_CITY_ROUTE_V3
@app.get("/explore/recommendations")
def explore_recommendations(city: str = Query(..., min_length=1),
                            limit_per_group: int = Query(default=12, ge=1, le=30)):
    """Return real local curated attractions/food/cafes. No invented POIs or hours."""
    normalized = city.strip().replace("台", "臺")
    try:
        all_places = refresh_government_places()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"無法載入景點資料：{exc}") from exc
    valid = [p for p in all_places if normalized in (p.get("city") or "").replace("台", "臺")]
    # 原始景點資料曾將「公館商圈」等地誤標成 cafe。
    # 探索頁需依真實地點的性質分類，並保留商圈為獨立橫列。
    groups = {"景點與文化": [], "在地美食": [], "咖啡與甜點": [], "商圈與街區": []}
    commercial_terms = ("商圈", "商店街", "購物街", "市集", "老街", "市場", "夜市", "徒步區", "街區", "商場", "百貨")
    coffee_terms = ("咖啡", "珈琲", "coffee", "cafe", "café", "喫茶", "甜點", "蛋糕", "烘焙", "茶屋", "甜品", "冰淇淋", "豆花")
    # 門市名稱才可作為店家判斷依據；不再把全體 cafe 分類都當咖啡館。
    def explore_group(place):
        category = str(place.get("category") or "")
        name = str(place.get("name") or "").lower()
        if any(x in name for x in commercial_terms):
            return "商圈與街區"
        if category == "shopping":
            return "商圈與街區" if any(x in name for x in ("街", "商", "市")) else "景點與文化"
        if category == "cafe":
            return "咖啡與甜點" if any(x in name for x in coffee_terms) else "景點與文化"
        if category == "restaurant":
            # gov_attraction 的 restaurant 標籤可能來自政府餐飲／景點合併資料。
            # 牧場可同時有用餐與體驗；無明確餐飲資料者先放景點，避免假裝全是餐廳。
            if str(place.get("source_type") or "") == "gov_attraction":
                if any(x in name for x in ("牧場", "農場", "漁場")):
                    return "景點與文化"  # 兼具餐飲的場域仍先以景點呈現
            return "在地美食"
        if category in ("park", "museum"):
            return "景點與文化"
        return None
    valid.sort(key=lambda p: (not str(p["id"]).startswith("verified_cafe:"),
                              not bool(p.get("image_url")), not bool(p.get("description")), p.get("name", "")))
    seen = set()
    for p in valid:
        group = explore_group(p)
        if not group or len(groups[group]) >= limit_per_group or p["id"] in seen:
            continue
        seen.add(p["id"])
        groups[group].append({
            "id": p["id"], "name": p["name"], "category": p["category"],
            "city": p.get("city"), "district": p.get("district"),
            "address": p.get("address"), "description": (p.get("description") or "")[:250],
            "image_url": p.get("image_url"), "website_url": p.get("website_url"),
            "price_per_person": p.get("price_per_person"),
            "price_is_estimate": p.get("price_is_estimate"),
        })
    return {"city": city, "groups": groups, "total_found": len(valid),
            "note": "資料來自現有景點資料庫，部分店家缺少照片或營業時間，出發前請查證"}

@app.get("/data-stats")
def data_stats():
    """統計 SQLite 資料庫總筆數（22 萬筆以上）與全臺各縣市、資料來源分佈。"""
    try:
        rows = refresh_government_places()
        conn = get_connection()
        try:
            db_total = conn.execute("SELECT COUNT(*) FROM places").fetchone()[0]
            by_city = dict(conn.execute("SELECT city, COUNT(*) FROM places GROUP BY city ORDER BY COUNT(*) DESC").fetchall())
            by_source = dict(conn.execute("SELECT source_type, COUNT(*) FROM places GROUP BY source_type").fetchall())
            by_category = dict(conn.execute("SELECT category, COUNT(*) FROM places GROUP BY category").fetchall())
        finally:
            conn.close()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"SQLite 資料庫連線失敗：{exc}") from exc

    return {
        "database_total_rows": db_total,
        "curated_places_count": len(rows),
        "by_city": by_city,
        "by_source": by_source,
        "by_category": by_category,
    }


import time as _w_time
_WEATHER_CACHE = {}
_WEATHER_LIMITED_UNTIL: dict[tuple[float, float], float] = {}
_WEATHER_GLOBAL_LIMITED_UNTIL: float = 0.0

_WEATHER_DISK_CACHE_PATH = "/tmp/baego_weather_cache.json"
_WEATHER_DISK_MAX_ENTRIES = 300

def _load_weather_disk_cache() -> dict:
    try:
        path = Path(_WEATHER_DISK_CACHE_PATH)
        if not path.exists():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}

def _save_weather_disk_cache(key_tuple: tuple, payload: dict) -> None:
    try:
        if not isinstance(payload, dict) or not payload.get('available'):
            return
        disk = _load_weather_disk_cache()
        k = f"{key_tuple[0]}|{key_tuple[1]}|{key_tuple[2]}"
        disk[k] = {"ts": _w_time.time(), "payload": payload}
        if len(disk) > _WEATHER_DISK_MAX_ENTRIES:
            # 保留最新寫入的條目
            sorted_items = sorted(disk.items(), key=lambda kv: kv[1].get("ts", 0))
            disk = dict(sorted_items[-_WEATHER_DISK_MAX_ENTRIES:])
        Path(_WEATHER_DISK_CACHE_PATH).write_text(
            json.dumps(disk, ensure_ascii=False), encoding="utf-8"
        )
    except Exception as exc:
        print(f"[weather] disk cache write skipped: {exc}")

def _disk_weather_fallback(location: str, date_str: str, hour: int, reason: str, retry_after: int):
    disk = _load_weather_disk_cache()
    if not disk:
        return None
    # 1) 同地點、同日、同小時
    exact = disk.get(f"{location}|{date_str}|{hour}")
    if isinstance(exact, dict) and isinstance(exact.get("payload"), dict):
        out = dict(exact["payload"])
        out.update({"available": True, "cached": True, "stale": True, "degraded_reason": reason, "retry_after_sec": 0, "warning": "使用磁碟快取備援（同日同時段）"})
        return out
    # 2) 同地點、同日任一時段
    for k, item in reversed(list(disk.items())):
        parts = k.split('|')
        if len(parts) == 3 and parts[0] == location and parts[1] == date_str and isinstance(item, dict) and isinstance(item.get("payload"), dict):
            out = dict(item["payload"])
            out.update({"hour": hour, "available": True, "cached": True, "stale": True, "degraded_reason": reason, "retry_after_sec": 0, "warning": f"使用磁碟快取備援（同日 {parts[2]}:00）"})
            return out
    # 3) 同地點最近一筆
    for k, item in reversed(list(disk.items())):
        parts = k.split('|')
        if len(parts) == 3 and parts[0] == location and isinstance(item, dict) and isinstance(item.get("payload"), dict):
            out = dict(item["payload"])
            out.update({"date": date_str, "hour": hour, "available": True, "cached": True, "stale": True, "degraded_reason": reason, "retry_after_sec": 0, "warning": f"使用磁碟快取備援（{parts[1]} {parts[2]}:00）"})
            return out
    return None

def _weather_cache_fallback(location: str, date_str: str, hour: int, lat: float, lon: float, reason: str, retry_after: int = 0):
    now = _w_time.time()
    # 1) 同地點、同日、同小時
    exact = _WEATHER_CACHE.get((location, date_str, hour))
    if exact and isinstance(exact[1], dict):
        out = dict(exact[1])
        out.update({"cached": True, "stale": True, "degraded_reason": reason, "retry_after_sec": 0})
        return out
    # 2) 同地點、同日、最近一筆時段
    for (k_loc, k_date, k_hour), (_, cached_out) in reversed(list(_WEATHER_CACHE.items())):
        if k_loc == location and k_date == date_str and isinstance(cached_out, dict):
            out = dict(cached_out)
            out.update({"hour": hour, "cached": True, "stale": True, "degraded_reason": reason, "retry_after_sec": 0, "warning": f"改用同日快取（原 {k_hour:02d}:00）"})
            return out
    # 3) 同地點最近一筆快取
    for (k_loc, k_date, k_hour), (_, cached_out) in reversed(list(_WEATHER_CACHE.items())):
        if k_loc == location and isinstance(cached_out, dict):
            out = dict(cached_out)
            out.update({"date": date_str, "hour": hour, "cached": True, "stale": True, "degraded_reason": reason, "retry_after_sec": 0, "warning": f"改用近期快取（{k_date} {k_hour:02d}:00）"})
            return out
    return {
        "location": location, "date": date_str, "hour": hour,
        "temperature": None, "rain_prob": None, "condition": "unknown",
        "available": False, "source": "Open-Meteo",
        "error_type": reason, "retry_after_sec": 0,
        "message": "目前暫無即時預報，已保留行程建議。",
    }


@app.get("/weather")
async def get_weather(
    location: str = "台北",
    date: Optional[str] = None,
    hour: int = Query(default=12, ge=0, le=23),
):
    try:
        import os as _ow_os
        from openweather_helper import fetch_openweather as _fetch_openweather
        _ow_lat = locals().get("lat")
        _ow_lon = locals().get("lon")
        _ow_loc = locals().get("location") or locals().get("city") or ""
        _ow_date = locals().get("date") or locals().get("date_str") or ""
        _ow_hour = locals().get("hour", 0)
        _has_key = bool((_ow_os.getenv("OPENWEATHER_API_KEY") or "").strip())
        print(f"[weather] ow_hook has_key={_has_key} loc={_ow_loc} date={_ow_date} hour={_ow_hour}")
        if _has_key and _ow_lat is not None and _ow_lon is not None and _ow_date:
            _ow_out = _fetch_openweather(float(_ow_lat), float(_ow_lon), str(_ow_loc), str(_ow_date), int(_ow_hour))
            if _ow_out is not None: return _ow_out
    except Exception as _ow_exc:
        print(f"[weather] ow_hook error: {_ow_exc}")
    try:
        from openweather_helper import fetch_openweather as _fetch_openweather
        _ow_lat = locals().get('lat')
        _ow_lon = locals().get('lon')
        _ow_loc = locals().get('location') or locals().get('city') or ''
        _ow_date = locals().get('date') or locals().get('date_str') or ''
        _ow_hour = locals().get('hour', 0)
        if _ow_lat is not None and _ow_lon is not None and _ow_date:
            _ow_out = _fetch_openweather(float(_ow_lat), float(_ow_lon), str(_ow_loc), str(_ow_date), int(_ow_hour))
            if _ow_out is not None:
                return _ow_out
    except Exception:
        pass
    """查詢全臺任意地點指定日期與小時的天氣預報（Open-Meteo）。"""
    from datetime import date as date_type

    today = datetime.now(TAIPEI_TZ).date()
    try:
        selected = date_type.fromisoformat(date) if date else today
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail="date 格式應為 YYYY-MM-DD") from exc

    days_ahead = (selected - today).days
    if days_ahead < 0:
        raise HTTPException(status_code=400, detail="不能查詢已過去日期的未來天氣預報")
    if days_ahead > 15:
        return {
            "location": location, "date": selected.isoformat(), "hour": hour,
            "temperature": None, "rain_prob": None, "condition": "unknown",
            "available": False, "source": "Open-Meteo",
            "message": "所選日期超出目前可用的 16 天天氣預報範圍，尚無可信預報。",
        }

    lat, lon = get_taiwan_coords(location)
    global _WEATHER_GLOBAL_LIMITED_UNTIL
    _w_key = (location, selected.isoformat(), hour)
    _w_hit = _WEATHER_CACHE.get(_w_key)
    if _w_hit and (_w_time.time() - _w_hit[0]) < 1800:
        return _w_hit[1]
    coord_key = (round(float(lat), 2), round(float(lon), 2))
    now_ts = _w_time.time()
    limited_until = max(_WEATHER_GLOBAL_LIMITED_UNTIL, _WEATHER_LIMITED_UNTIL.get(coord_key, 0.0))
    if now_ts < limited_until:
        rem = max(1, int(limited_until - now_ts))
        return _weather_cache_fallback(location, selected.isoformat(), hour, lat, lon, "HTTPStatusError_429_COOLDOWN", rem)
    try:
        payload = None
        for _w_try in range(2):
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    response = await client.get(
                        "https://api.open-meteo.com/v1/forecast",
                        params={
                            "latitude": lat, "longitude": lon,
                            "hourly": "temperature_2m,weather_code,precipitation_probability",
                            "timezone": "Asia/Taipei", "forecast_days": days_ahead + 1,
                        },
                    )
                    response.raise_for_status()
                    payload = response.json()
                    break
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 429:
                    ra_hdr = exc.response.headers.get('Retry-After', '').strip()
                    try:
                        ra = max(30, min(180, int(float(ra_hdr))))
                    except ValueError:
                        ra = 60
                    streak = globals().get("_WEATHER_429_STREAK", 0) + 1
                    globals()["_WEATHER_429_STREAK"] = streak
                    if streak == 1:
                        ra = min(ra, 60)
                    elif streak == 2:
                        ra = min(max(ra, 90), 120)
                    else:
                        ra = min(max(ra, 120), 180)
                    _WEATHER_LIMITED_UNTIL[coord_key] = _w_time.time() + ra
                    _WEATHER_GLOBAL_LIMITED_UNTIL = max(_WEATHER_GLOBAL_LIMITED_UNTIL, _w_time.time() + ra)
                    print(f'[weather] 429 cooldown {ra}s for {location} {coord_key}')
                    raise
                if _w_try == 1:
                    raise
                await asyncio.sleep(0.5)
            except httpx.HTTPError:
                if _w_try == 1:
                    raise
                await asyncio.sleep(0.5)
        hourly = payload.get("hourly") or {}
        timestamps = hourly.get("time") or []
        target = f"{selected.isoformat()}T{hour:02d}:00"
        if target not in timestamps:
            raise ValueError("預報缺少指定時段")
        idx = timestamps.index(target)
        temp = hourly["temperature_2m"][idx]
        code = hourly["weather_code"][idx]
        prob = hourly["precipitation_probability"][idx]
        if temp is None or code is None or prob is None:
            raise ValueError("預報欄位缺值")
        rainy_codes = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67,
                       80, 81, 82, 95, 96, 99}
        condition = "rainy" if int(code) in rainy_codes or float(prob) >= 50 else (
            "sunny" if int(code) in (0, 1) else "cloudy"
        )
        _w_out = {
            "location": location, "date": selected.isoformat(), "hour": hour,
            "temperature": round(float(temp)), "rain_prob": round(float(prob)),
            "condition": condition, "available": True, "source": "Open-Meteo",
            "forecast": True,
        }
        _WEATHER_CACHE[_w_key] = (_w_time.time(), _w_out)
        _save_weather_disk_cache(_w_key, _w_out)
        return _w_out
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as exc:
        status_code = getattr(getattr(exc, 'response', None), 'status_code', None)
        rem = max(0, int(max(_WEATHER_GLOBAL_LIMITED_UNTIL, _WEATHER_LIMITED_UNTIL.get(coord_key, 0.0)) - _w_time.time()))
        reason = f'HTTPStatusError_{status_code}' if status_code else type(exc).__name__
        print(f'[weather] fallback {location} {selected} {hour}: {reason}: {exc}')
        return _weather_cache_fallback(location, selected.isoformat(), hour, lat, lon, reason, rem)

@app.get('/transport/stations')
def transport_stations(kind: str = 'mrt', location: str = '台北車站', radius_km: float = Query(default=2.0, ge=0.1, le=20), limit: int = Query(default=20, ge=1, le=100)):
    if kind not in ('mrt', 'youbike'):
        raise HTTPException(status_code=400, detail='kind 僅支援 mrt 或 youbike')
    point = lookup_coords(location)
    if point is None:
        raise HTTPException(status_code=400, detail='找不到地點，請輸入已知臺灣地名或景點')
    try:
        stations = load_transport(kind)
    except Exception as exc:
        raise HTTPException(status_code=503, detail='尚未匯入交通資料') from exc
    result = []
    for st in stations:
        km = haversine_km(point[0], point[1], st['lat'], st['lon'])
        if km <= radius_km:
            st['straight_line_km'] = round(km, 2)
            if kind == 'youbike':
                st['snapshot_only'] = True
            result.append(st)
    return sorted(result, key=lambda x: x['straight_line_km'])[:limit]


@app.post("/plan")
async def create_plan(req: PlanRequest):
    indoor_mode = req.is_rainy and req.rainy_indoor_priority
    prof = TRANSPORT_PROFILE.get(req.transport, TRANSPORT_PROFILE["開車"])
    rng = random.Random(req.seed) if req.seed is not None else random.Random()
    warnings: list = []
    if req.ai_mode not in AI_MODES:
        raise HTTPException(status_code=422, detail="不支援的 AI 推薦模式")
    unknown_excluded = set(req.excluded_categories) - CATEGORY_LABELS.keys()
    if unknown_excluded:
        raise HTTPException(status_code=422, detail="不支援的排除類別：" + ", ".join(sorted(unknown_excluded)))
    excluded_categories = set(req.excluded_categories)
    desired, conflicts = effective_preferences(req.preferences, PREF_TO_CATEGORY, excluded_categories)
    detailed_interests = normalized_preferences(req.preferences)
    for interest in detailed_interests:
        hint = CATEGORY_HINT.get(interest)
        if hint and hint not in excluded_categories:
            desired.add(hint)
    if conflicts:
        labels = "、".join(CATEGORY_LABELS[c] for c in sorted(conflicts))
        warnings.append(f"已依你的設定排除{labels}，略過衝突的首頁偏好")
    if excluded_categories:
        labels = "、".join(CATEGORY_LABELS[c] for c in sorted(excluded_categories))
        warnings.append(f"已依設定排除：{labels}")
    if not req.weather_available:
        warnings.append("所選日期的天氣預報暫不可用，行程未套用雨天篩選")

    # 0. 載入 SQLite 全臺精選景點池
    try:
        dataset = refresh_government_places()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"資料庫讀取失敗：{exc}") from exc
    if not dataset:
        raise HTTPException(status_code=503, detail="資料庫為空，請先執行 python build_db.py")

    # 1. 解析全臺出發地 / 目的地
    if (req.start_lat is None) != (req.start_lon is None):
        raise HTTPException(422, detail="目前位置需同時提供緯度與經度")
    if req.start_lat is not None and req.start_lon is not None:
        start, start_ok = (req.start_lat, req.start_lon), True
    else:
        start, start_ok = await resolve_location(req.start_location)
    if not start_ok:
        raise HTTPException(422, detail=f"無法辨識出發地「{req.start_location}」；請輸入地標、地址或使用目前位置定位")

    has_dest = bool(req.destination.strip()) and ("探索" not in req.destination)
    if has_dest:
        dest, dest_ok = await resolve_location(req.destination)
        if not dest_ok:
            raise HTTPException(422, detail=f"找不到指定目的地「{req.destination}」，請輸入較完整的地點名稱或地址")
    else:
        dest = start

    if req.start_lat is not None and not _in_taiwan(start[0], start[1]):
        raise HTTPException(422, detail="目前位置不在支援的台灣地理範圍內")
    if req.start_at_destination:
        if not has_dest:
            raise HTTPException(422, detail="從目的地當地開始玩時，必須指定目的地")
        start = dest
        warnings.append("已從目的地當地開始規劃，不計入從原出發地前往該城市的長途交通")

    if req.preference_mode not in ("prefer", "must"):
        raise HTTPException(422, detail="preference_mode 僅支援 prefer 或 must")

    # 1b. 全臺版不應悄悄把跨縣市目的地改成出發地。
    if has_dest:
        d_sd = haversine_km(start[0], start[1], dest[0], dest[1])
        if d_sd > prof["max_trip_km"]:
            if req.transport in ("步行", "機車"):
                raise HTTPException(
                    status_code=422,
                    detail=(f"從「{req.start_location}」到「{req.destination}」直線約 {d_sd:.1f} 公里，"
                            f"超過本次{req.transport}行程的建議範圍；請調整目的地或交通方式。"),
                )
            warnings.append(
                f"跨區行程直線約 {d_sd:.1f} 公里；將保留指定目的地，"
                "並把長途交通時間納入評估，請留意總時數及車次。"
            )
    anchor_name = req.destination.strip() if has_dest else req.start_location
    destination_mode = _destination_mode(req, has_dest)
    # Visiting a leisure district is distinct from simply arriving at its coordinate.
    destination_stay_minutes = 0 if (destination_mode == "area" and req.start_at_destination) else (45 if destination_mode == "area" else 0)

    # 2. 依總時間決定站點數與出發時間
    match = re.search(r"\d+", req.duration)
    total_hours = int(match.group()) if match else 6
    if req.end_time:
        planned_minutes = (_local_departure(req.end_time) - _local_departure(req.departure_time)).total_seconds() / 60
        total_hours = max(1, math.ceil(planned_minutes / 60))
    total_mins = total_hours * 60
    if total_hours <= 3:
        n = 2
    elif total_hours <= 6:
        n = 3
    elif total_hours <= 8:
        n = 4
    else:
        n = 5
    departure_at = _local_departure(req.departure_time)
    deadline = _local_departure(req.end_time) if req.end_time else departure_at + timedelta(minutes=total_mins)
    total_mins = round((deadline - departure_at).total_seconds() / 60)
    if not 30 <= total_mins < 24 * 60 or departure_at.date() != deadline.date():
        raise HTTPException(status_code=400, detail="每次僅支援同一天 30 分鐘至 23 小時 59 分鐘；跨日請逐天分開規劃")
    total_hours = max(1, math.ceil(total_mins / 60))
    if departure_at < datetime.now(TAIPEI_TZ) - timedelta(minutes=1):
        raise HTTPException(status_code=400, detail="出發時間不能早於現在，請重新選擇")

    # 3. 候選池 = 全臺政府開放資料（依出發地/目的地半徑篩選，不會跨縣市亂跳）
    pool = allowed_places(dataset, excluded_categories)
    if not pool:
        raise HTTPException(status_code=422, detail="排除設定後沒有可用景點，請恢復部分活動類型")
    id_to_name = {p["id"]: p["name"] for p in pool}
    cands, mode = build_candidates(pool, start, dest, has_dest, prof, n)
    if destination_mode == "area" and has_dest:
        # Near-destination exploration, not arbitrary en-route detours.
        nearby = [p for p in cands if p.get("d_dest", 999) <= prof["near"] * 1.8]
        if len(nearby) >= 2:
            cands = nearby


    def might_be_open(place):
        official = _official_venue_hours(place)
        if official and (departure_at.weekday() == official["closed_weekday"]):
            return False
        hours = _simple_daily_hours(place)
        if hours is None or departure_at.date() != deadline.date():
            return True
        open_from = departure_at.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=hours[0])
        open_until = departure_at.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=hours[1])
        return open_from < deadline and open_until >= departure_at + timedelta(minutes=30)

    cands = [place for place in cands if might_be_open(place)]
    favorite_ids = set(map(str, req.preferred_place_ids))
    by_id = {str(p["id"]): p for p in pool}
    unavailable_favorites = [pid for pid in favorite_ids if pid not in by_id]
    if unavailable_favorites:
        warnings.append(f"有 {len(unavailable_favorites)} 個清單地點已不存在或被排除")
    selected_favorites = []
    for pid in favorite_ids:
        p = by_id.get(pid)
        if p is None or not might_be_open(p):
            continue
        km = haversine_km(dest[0], dest[1], p["lat"], p["lon"])
        if km > prof["max_from_dest"]:
            warnings.append(f"想去清單的「{p['name']}」距離目的地太遠，未納入本次候選")
            continue
        copy = next((q for q in cands if q["id"] == p["id"]), None)
        if copy is None:
            copy = {**p, "d_dest": km, "t": 0.0, "fit": km, "near": True}
            cands.append(copy)
        selected_favorites.append(copy)
    if selected_favorites:
        cands = best_fitting_places(cands, req.preferences, favorite_ids)
    elif detailed_interests:
        cands = best_fitting_places(cands, req.preferences)
    if req.quiet_priority or req.photo_priority:
        for p in cands:
            adjust = 0.0
            if req.quiet_priority:
                adjust += max(0, p.get("quiet_score_estimate", 3) - 3) * 0.8
            if req.photo_priority:
                adjust += max(0, p.get("photo_score_estimate", 3) - 3) * 0.8
            p["fit"] -= adjust
    if mode == "few":
        warnings.append(
            f"「{anchor_name}」周邊的景點資料較少，已縮減為 {len(cands)} 站"
            "（可改變出發地或交通方式）"
        )
    elif mode == "fallback":
        warnings.append(f"「{anchor_name}」周邊找不到合適景點，已改選最近的地點，距離可能較遠")

    # 4. 避開排除與近期推薦地點
    recent = get_recent(req)
    excluded = set(req.exclude_ids)
    for pid in excluded:
        recent[pid] += 3
    if excluded:
        # 多日行程傳入的排除清單是硬性限制，不得因景點不足而回收舊景點。
        cands = [p for p in cands if str(p["id"]) not in excluded]
        if len(cands) < 2:
            raise HTTPException(status_code=422, detail="周邊尚無足夠未造訪的景點可排入新一天；請增加資料、放寬範圍或縮減旅行天數。")
    n = min(n, len(cands))

    # 5. 預算與選點
    budget = parse_budget(req.budget)
    recent_sets = get_recent_sets(req)
    n_planned = n
    while True:
        reserve = transport_reserve(start, dest, n, req.transport)
        stop_budget = max(0, budget - reserve) if budget else None
        chosen, info = pick_stops(cands, n, desired, indoor_mode, budget, stop_budget, start,
                                  prof, req.transport, total_mins, total_hours >= 5, rng,
                                  recent, recent_sets, preferences=req.preferences, preferred_ids=favorite_ids)
        if info["over_budget"] and n > 2:
            n -= 1
            continue
        break
    if len({p["category"] for p in chosen}) < min(len(chosen), len(CATEGORY_LABELS) - len(excluded_categories)):
        warnings.append("可用資料或預算限制使行程類型重複；可擴充景點或調整預算")
    if n < n_planned and not info["over_budget"]:
        warnings.append(f"預算有限，已縮減為 {n} 站以符合預算")
    source, ai_ok = "algorithm", None
    hints: dict = {}
    notes: dict = {}

    flow_available = ("cafe" not in excluded_categories and "restaurant" not in excluded_categories
                      and any(p["category"] == "cafe" for p in cands)
                      and any(p["category"] == "restaurant" for p in cands)
                      and n >= 2)
    if req.ai_mode == "date_flow" and not flow_available:
        warnings.append("約會節奏所需的咖啡廳或餐廳不足，已改採一般順路規劃")

    # 6. Gemini 智慧選點
    theme = rng.choice(THEMES)
    afford = [p for p in cands if stop_budget is None or place_cost_total(p) <= stop_budget]
    shortlist = build_shortlist(afford, rng, recent)
    if req.ai_mode == "date_flow" and flow_available:
        for cat in ("cafe", "restaurant"):
            if not any(p["category"] == cat for p in shortlist):
                match = next((p for p in afford if p["category"] == cat), None)
                if match is not None:
                    shortlist.append(match)
    avoid_names = [id_to_name[i] for i in list(recent)[:8] if i in id_to_name]
    if GEMINI_API_KEY and len(shortlist) >= n and not info["over_budget"] and not favorite_ids:
        by_id = {p["id"]: p for p in shortlist}
        feedback = None
        for _attempt in range(2):
            ai = await ask_gemini(req, n, shortlist, anchor_name, has_dest, indoor_mode,
                                  total_hours, stop_budget, reserve, theme, avoid_names, feedback)
            if not ai:
                break
            picked, h, nt = parse_ai_picks(ai, by_id, n)
            reason = validate_selection(picked, n, prof, start, req.transport, budget, total_mins, recent_sets)
            if reason is None:
                reason = mode_selection_error(picked, req.ai_mode, excluded_categories,
                                              require_date_flow=flow_available)
            if reason is None:
                chosen, source, ai_ok, hints, notes = picked, "ai", ai, h, nt
                break
            print(f"⚠️ AI 選點未通過驗證（第 {_attempt + 1} 次）：{reason}")
            feedback = reason

    if not chosen:
        warnings.append("目前條件下找不到可用的行程，請放寬預算或換個目的地")

    # 7. 路線排序與時間軸推算
    optimization_deadline = deadline - timedelta(minutes=destination_stay_minutes)
    ordered, optimized_stays = _best_order_within_window(
        chosen, start, req.transport, departure_at, optimization_deadline, hints,
        alternatives=[p for p in cands if p["id"] not in excluded and
                      (not stop_budget or place_cost_total(p) <= stop_budget)],
        budget=budget, desired=desired, ai_mode=req.ai_mode,
        enforce_date_flow=req.ai_mode == "date_flow" and flow_available,
        endpoint=dest if has_dest else None,
        preferred_ids=favorite_ids, preferences=req.preferences,
    )
    if not ordered and req.ai_mode == "date_flow" and flow_available:
        warnings.append("指定時間／預算內無法安排咖啡廳開場與餐廳結尾，已改為可行路線")
        ordered, optimized_stays = _best_order_within_window(
            chosen, start, req.transport, departure_at, optimization_deadline, hints,
            alternatives=[p for p in cands if p["id"] not in excluded and
                          (not stop_budget or place_cost_total(p) <= stop_budget)],
            budget=budget, desired=desired, ai_mode="balanced",
            endpoint=dest if has_dest else None,
            preferred_ids=favorite_ids, preferences=req.preferences,
        )
    # Keep the requested end time meaningful: if an optimized route ends much
    # earlier, try inserting feasible extra stops instead of fabricating stay time.
    # This is a bounded greedy pass; it does not claim to fill every minute.
    if ordered and (deadline - departure_at).total_seconds() >= 5 * 3600:
        extra_pool = [p for p in cands if str(p["id"]) not in excluded
                      and p["id"] not in {x["id"] for x in ordered}]
        extra_pool.sort(key=lambda p: (
            p.get("category") != "restaurant" if
                not any(x.get("category") == "restaurant" for x in ordered) else False,
            -len(matching_preferences(p, req.preferences)),
            p.get("fit", 999),
        ))
        def _candidate_schedule(route, stays):
            return _route_score_and_schedule(
                route, start, req.transport, departure_at,
                optimization_deadline, [stays[x["id"]] for x in route],
                dest if has_dest else None,
            )
        # Cap attempts and stop count: permutation search above remains unchanged.
        for _ in range(3):
            if len(ordered) >= 8:
                break
            baseline = _candidate_schedule(ordered, optimized_stays)
            if baseline is None:
                break
            last_finish = baseline[2]
            if (optimization_deadline - last_finish).total_seconds() < 65 * 60:
                break
            existing_categories = {p.get("category") for p in ordered}
            options = []
            for p in extra_pool[:45]:
                stay = max(30, min(90, int(CATEGORY_STAY_MINS.get(p["category"], 60))))
                if budget and (sum(place_cost_total(x) for x in ordered) + place_cost_total(p) +
                               transport_cost(ordered + [p], start, req.transport,
                                              dest if has_dest else None)) > budget:
                    continue
                for at in range(len(ordered) + 1):
                    trial = ordered[:at] + [p] + ordered[at:]
                    trial_stays = {**optimized_stays, p["id"]: stay}
                    score = _candidate_schedule(trial, trial_stays)
                    if score is None:
                        continue
                    trial_finish = score[2]
                    # Avoid extra trips that do not appreciably use available time.
                    gain = (trial_finish - last_finish).total_seconds() / 60
                    if gain < 15:
                        continue
                    # Prioritize real dining places and category variety, then
                    # reaching closer to (but never beyond) the user's deadline.
                    food_bonus = (p.get("category") == "restaurant" and
                                  "restaurant" not in existing_categories)
                    variety_bonus = p.get("category") not in existing_categories
                    key = (-int(food_bonus), -int(variety_bonus),
                           (optimization_deadline - trial_finish).total_seconds(),
                           score[0], score[1])
                    options.append((key, p, trial, trial_stays))
            if not options:
                break
            _, picked, ordered, optimized_stays = min(options, key=lambda x: x[0])
            extra_pool = [p for p in extra_pool if p["id"] != picked["id"]]
            warnings.append(f"行程仍有時間，已嘗試補排「{picked['name']}」以利用遊玩時段")

    # Optimization must leave time for enjoying an explicitly selected leisure district.
    transit_session = TransitSession()
    if req.transport == "大眾運輸" and len(ordered) >= 2:
        original_order = list(ordered)
        ordered, improved_by_tdx = await improve_public_transit_order(
            ordered, start, departure_at, optimization_deadline, optimized_stays,
            transit_session, date_flow=req.ai_mode == "date_flow" and flow_available,
            endpoint=dest if has_dest else None,
        )
        if improved_by_tdx:
            stays_check = [optimized_stays.get(p["id"], CATEGORY_STAY_MINS.get(p["category"], 60)) for p in ordered]
            if _route_score_and_schedule(ordered, start, req.transport, departure_at, optimization_deadline, stays_check,
                                         dest if has_dest else None) is None:
                ordered = original_order
            else:
                warnings.append("已依 TDX MaaS 可解析的公共運輸車程調整景點順序")

    if any(p["category"] in excluded_categories for p in ordered):
        raise HTTPException(status_code=500, detail="推薦結果違反排除設定，已停止回傳")
    if excluded and any(str(p["id"]) in excluded for p in ordered):
        raise HTTPException(status_code=422, detail="行程重複使用了已排除景點；請增加候選景點或調整天數。")
    if len(ordered) < len(chosen):
        warnings.append(f"為符合時間窗與營業時段，景點數已由 {len(chosen)} 站調整為 {len(ordered)} 站")
    if not ordered:
        warnings.append("目前時間窗與景點營業時間條件下，沒有可確認排入的景點；請延長時間或調整目的地")
    if destination_mode == "area" and len(ordered) < 2:
        anchor = req.destination.strip() if has_dest else req.start_location
        travel_km = haversine_km(start[0], start[1], dest[0], dest[1])
        extra = (f"目前出發地到「{anchor}」直線約 {travel_km:.0f} 公里，長途交通可能吃掉遊玩時間。"
                 if has_dest and travel_km > 25 else "目前條件下可行的景點不足。")
        raise HTTPException(status_code=422, detail=(
            f"這趟行程目前只能排出 {len(ordered)} 個停留點，不符合『在目的地附近玩』的多站探索需求。"
            + extra + "建議勾選『從目的地當地開始玩』、延長遊玩時間，或改成較近的出發地。"
        ))
    items, total_km, total_travel, final_time, used_google = await build_timeline(
        ordered, start, req.transport, total_mins, departure_at, optimized_stays,
        fixed_stays=True, transit_session=transit_session,
    )
    destination_leg = None
    while True:
        destination_leg = None
        destination_arrival = final_time
        if has_dest:
            last_position = (ordered[-1]["lat"], ordered[-1]["lon"]) if ordered else start
            destination_leg = await destination_transfer(last_position, dest, req.transport,
                                                         final_time, transit_session)
            destination_arrival = final_time + timedelta(minutes=destination_leg["travel_minutes"])
        outside_index = next((i for i, item in enumerate(items)
                              if item["opening_hours_status"] == "outside_hours"), None)
        if outside_index is not None:
            removed = ordered.pop(outside_index)
            warnings.append(f"「{removed['name']}」無法在所列營業時段內完成，已從行程移除")
        elif destination_arrival + timedelta(minutes=destination_stay_minutes) > deadline and ordered:
            removed = ordered.pop()
            warnings.append(f"包含抵達目的地的交通時間後超出結束時間，已移除「{removed['name']}」")
        else:
            break
        items, total_km, total_travel, final_time, used_google = await build_timeline(
            ordered, start, req.transport, total_mins, departure_at, optimized_stays,
            fixed_stays=True, transit_session=transit_session,
        )
    if has_dest and destination_arrival + timedelta(minutes=destination_stay_minutes) > deadline:
        raise HTTPException(422, detail="目前交通方式無法在指定時間內抵達目的地；請延長時間或更換交通方式")
    if destination_leg is not None:
        total_km += destination_leg["travel_distance_km"]
        total_travel += destination_leg["travel_minutes"]
        final_time = destination_arrival + timedelta(minutes=destination_stay_minutes)
    remaining = max(0, int((deadline - final_time).total_seconds() // 60))
    if remaining >= 60:
        warnings.append(f"距離你設定的結束時間仍有約 {remaining} 分鐘未安排；已保留為自由活動或返回交通緩衝，未虛構景點")
    if req.ai_mode == "date_flow" and flow_available and items and not date_flow_valid(items):
        warnings.append("實際路程／營業時間調整後無法維持咖啡廳開場及餐廳結尾")
    if any(item.get("category") in excluded_categories for item in items):
        raise HTTPException(status_code=500, detail="推薦結果違反排除設定，已停止回傳")
    if any(item.get("opening_hours_status") == "unverified" for item in items):
        warnings.append("部分店家營業時間格式不明或尚未提供，請在出發前確認")
    if final_time > departure_at + timedelta(minutes=total_mins):
        warnings.append("本行程含停留與交通時間，可能超過所選總時數；請縮短停留或減少景點")
    if req.transport == "大眾運輸":
        recorded_sources = [x["travel_time_source"] for x in items]
        if destination_leg is not None:
            recorded_sources.append(destination_leg["travel_time_source"])
        if not any(src == "tdx_maas" for src in recorded_sources):
            if any(x.get("leg_transport_mode") == "大眾運輸" for x in items) or (destination_leg and destination_leg.get("leg_transport_mode") == "大眾運輸"):
                warnings.append("本次無法取得可解析的 TDX MaaS 車程，公共運輸時間仍屬估算；可從交通指引確認班次")
        elif any(src != "tdx_maas" for src in recorded_sources):
            warnings.append("部分公共運輸路段尚無可解析的 TDX MaaS 車程，該路段使用估算時間")
        if transit_session.unknown_format:
            warnings.append("TDX 回傳路線，但車程欄位格式尚未辨識；需核對 MaaS 回應格式")
    elif req.transport == "機車":
        warnings.append("機車交通時間目前為估算，未使用汽車車程冒充機車車程")
    try:
        metro_stations = load_transport("mrt") if req.transport == "大眾運輸" else []
    except Exception:
        metro_stations = []
    for item in items:
        if metro_stations:
            nearest = min(metro_stations, key=lambda st: haversine_km(item["lat"], item["lon"], st["lat"], st["lon"]))
            nearby_km = haversine_km(item["lat"], item["lon"], nearest["lat"], nearest["lon"])
            if nearby_km <= 2.0:
                item["nearest_mrt"] = {"name": nearest["name"], "walk_distance_km_estimate": round(nearby_km * 1.3, 2)}
        item["note"] = notes.get(item["id"]) or CATEGORY_NOTE.get(item["category"], "")

    stop_cost = sum(place_cost_total(p) for p in ordered)
    t_cost = transport_cost(ordered, start, req.transport, dest if has_dest else None)
    total_cost = stop_cost + t_cost
    within_budget = (not budget) or total_cost <= budget
    if not within_budget:
        warnings.append(
            f"預算偏低：已選最省方案，預估仍需約 NT${total_cost:,}（預算 NT${budget:,}）"
        )
    if desired and len({p["category"] for p in ordered} & desired) < min(len(desired), len(ordered)):
        warnings.append("部分活動偏好未能納入可行路線，請嘗試放寬時間或預算")
    if _experience_repeats(ordered):
        warnings.append("行程包含相近體驗類型，可能是可行景點或預算受限")
    if info.get("over_time"):
        warnings.append("交通時間佔比偏高，建議縮小範圍或改用更快的交通方式")

    if req.preference_mode == "must":
        missing = [pid for pid in req.preferred_place_ids if str(pid) not in {str(p["id"]) for p in ordered}]
        if missing:
            warnings.append(f"想去清單有 {len(missing)} 個地點因距離、時間、預算或營業時間限制無法排入")
    remember_plan(req, [p["id"] for p in ordered])

    if ai_ok and ai_ok.get("title"):
        title = str(ai_ok["title"])
    else:
        title = f"{anchor_name}雨天小旅行" if indoor_mode else f"{anchor_name}小旅行"
    if ai_ok and ai_ok.get("reason"):
        reason_text = str(ai_ok["reason"])
    elif indoor_mode:
        reason_text = f"精選「{anchor_name}」周邊雨天室內景點、路線順暢"
    else:
        reason_text = (f"從「{req.start_location}」出發，途經景點後抵達「{anchor_name}」；交通時間含估算路段" if has_dest
                       else f"精選「{anchor_name}」周邊的多元景點，交通時間依可用資料估算")

    all_leg_sources = [x["travel_time_source"] for x in items]
    if destination_leg is not None:
        all_leg_sources.append(destination_leg["travel_time_source"])
    return {
        "title": title,
        "duration": req.duration,
        "estimated_cost": f"約 NT$ {round(total_cost / 10) * 10:,}（含交通）",
        "transport_summary": f"{req.transport} + 步行",
        "route_summary": f"交通距離估計約 {total_km:.1f} 公里・約 {total_travel} 分（"
                         + ("含 TDX MaaS 車程" if "tdx_maas" in all_leg_sources
                            else "部分 Google Routes" if used_google else "模型估算") + "）",
        "reason": reason_text,
        "stops": items,
        "additional_places": [
            {"id": p["id"], "name": p["name"], "category": p["category"],
             "city": p.get("city"), "district": p.get("district"),
             "address": p.get("address"), "image_url": p.get("image_url"),
             "description": (p.get("description") or "")[:180]}
            for p in sorted((p for p in cands if p["id"] not in {x["id"] for x in ordered}),
                            key=lambda p: (-len(matching_preferences(p, req.preferences)), p.get("fit", 999)))[:16]
        ],
        "additional_places_note": "以下為備選景點，尚未排進行程，營業時間及交通須另行確認",
        "preferred_place_ids_requested": list(req.preferred_place_ids),
        "preferred_place_ids_included": [str(p["id"]) for p in ordered if str(p["id"]) in favorite_ids],
        "preferred_place_ids_not_included": [pid for pid in req.preferred_place_ids if str(pid) not in {str(p["id"]) for p in ordered}],
        "matched_preferences": sorted(set().union(*(matching_preferences(p, req.preferences) for p in ordered))),
        "start_at_destination": req.start_at_destination,
        "departure_time": departure_at.isoformat(timespec="seconds"),
        "requested_end_time": deadline.isoformat(timespec="seconds"),
        "optimization": "preference_aware_opening_hours_and_transit_v4",
        "destination_mode": destination_mode,
        "destination_stay_minutes": destination_stay_minutes,
        "estimated_destination_leave_time": final_time.isoformat(timespec="seconds") if destination_mode == "area" else None,
        "preference_coverage": sorted({p["category"] for p in ordered} & desired),
        "experience_repeats": _experience_repeats(ordered),
        "routing_diagnostics": {"tdx_calls": transit_session.calls,
                                "tdx_schema_unrecognized": transit_session.unknown_format,
                                "tdx_enabled": transit_session.enabled,
                                "tdx_no_routes": transit_session.no_routes,
                                "tdx_failure_kind": transit_session.failure_kind,
                                "tdx_failure_stage": transit_session.failure_stage,
                                "tdx_http_status": transit_session.http_status,
                                "tdx_verified_legs": sum(x == "tdx_maas" for x in all_leg_sources)},
        "opening_hours_note": "僅使用資料中可解析的時段與少量附官方來源的場域時段；未知時段需以店家公告為準，非即時查驗",
        "destination_leg": destination_leg,
        "destination_reached": bool(has_dest and destination_leg is not None),
        "destination_arrival_is_estimate": (destination_leg is not None and destination_leg["travel_time_source"] == "estimated"),
        "estimated_destination_arrival_time": destination_arrival.isoformat(timespec="seconds") if has_dest else None,
        "estimated_finish_time": final_time.isoformat(timespec="seconds"),
        "unplanned_minutes": max(0, int((deadline - final_time).total_seconds() // 60)),
        "travel_time_source": ("tdx_maas" if all_leg_sources and all(src == "tdx_maas" for src in all_leg_sources)
                               else "mixed_tdx_and_estimate" if "tdx_maas" in all_leg_sources
                               else "mixed_google_and_estimate" if "google_routes" in all_leg_sources else "estimated"),
        "travel_times_are_estimates": "estimated" in all_leg_sources,
        "cost_breakdown": {
            "stops": stop_cost, "transport": t_cost, "total": total_cost,
            "budget": budget or None, "within_budget": within_budget,
            "note": "交通費與未經官方確認的店家消費均為模型估算；未驗證營業時間或實際路線",
        },
        "start": {"name": req.start_location, "lat": start[0], "lon": start[1]},
        "destination": {"name": anchor_name, "lat": dest[0], "lon": dest[1]},
        "source": source,
        "ai_mode": req.ai_mode,
        "ai_mode_label": AI_MODES[req.ai_mode],
        "excluded_categories": sorted(excluded_categories),
        "sequence": sequence_label(items),
        "place_data_source": "政府公開資料 / SQLite（全臺 22 萬筆資料庫）",
        "theme": theme,
        "warning": "；".join(warnings) if warnings else None,
    }
