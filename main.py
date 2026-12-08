<<<<<<< HEAD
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
from database import load_places, load_transport, get_connection
from pydantic import BaseModel, Field
from recommendation_policy import (
    AI_MODES, CATEGORY_LABELS, allowed_places, effective_preferences,
    sequence_label, mode_selection_error, date_flow_valid, score_mode_order,
)

app = FastAPI()
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from transport_service import router as transport_router

app.include_router(transport_router)

# ★ API Key 只從環境變數讀取，程式碼裡不要放任何金鑰
#   啟動前先設定：export GEMINI_API_KEY="你的金鑰"
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "") if genai else ""

# ★ 是否啟用 OpenStreetMap 擴充（Overpass 抓真實 POI + Nominatim 解析任意目的地）
#   預設關閉；確認網路可用後，啟動前設定：export ENABLE_OSM=1
# Government-only place retrieval. Do not fetch POIs from Overpass.
ENABLE_OSM = False

# ==========================================
# 1. 雙北各行政區與熱門地標精準座標表
# ==========================================
TAIPEI_NEW_TAIPEI_COORDS = {
    # 台北市
    "台北車站": (25.0478, 121.5170), "中正": (25.0324, 121.5183),
    "大同": (25.0560, 121.5100), "大稻埕": (25.0560, 121.5100),
    "中山": (25.0526, 121.5204), "松山": (25.0500, 121.5576),
    "大安": (25.0267, 121.5435), "東區": (25.0416, 121.5509),
    "公館": (25.0149, 121.5342), "萬華": (25.0352, 121.4998),
    "西門": (25.0422, 121.5081), "信義": (25.0330, 121.5654),
    "101": (25.0339, 121.5645), "士林": (25.0928, 121.5246),
    "北投": (25.1368, 121.5065), "內湖": (25.0830, 121.5904),
    "南港": (25.0553, 121.6071), "文山": (24.9897, 121.5705),
    "貓空": (24.9688, 121.5883),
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
    # 預設
    "台北": (25.0478, 121.5170), "臺北": (25.0478, 121.5170),
}

# ==========================================
# 2. 官方資料候選池（載入 PostgreSQL government_places）
# ==========================================
TAIPEI_NEW_TAIPEI_PLACES = []


def refresh_government_places():
    """Government open data for Taipei and New Taipei only (no hard-coded POIs)."""
    global TAIPEI_NEW_TAIPEI_PLACES
    rows = load_places()
    places = []
    seen_location_names = set()
    for r in rows:
        if r["lat"] is None or r["lon"] is None:
            continue
        # Government sources may list the same event/place more than once.
        # Only collapse obvious duplicates with same name and nearby location.
        norm_name = re.sub(r"[\s　()（）]", "", r["name"]).lower()
        duplicate_key = (r["city"], norm_name, round(float(r["lat"]), 2), round(float(r["lon"]), 2))
        if duplicate_key in seen_location_names:
            continue
        seen_location_names.add(duplicate_key)
        places.append({
            "id": r["id"], "name": r["name"],
            "lat": float(r["lat"]), "lon": float(r["lon"]),
            "category": r["category"], "indoor": bool(r["indoor"]),
            "source": "government", "source_type": r["source_type"],
            "city": r["city"], "district": r.get("district"),
            "address": r.get("address"),
            "description": r.get("description"),
            "website_url": r.get("website_url"),
            "image_url": r.get("image_url"),
            "service_time_info": r.get("service_time_info"),
            "price_per_person": r["price_per_person"],
            "price_is_estimate": r["price_is_estimate"],
            "quiet_score_estimate": (4 if r["category"] in ("cafe","museum","park") else 2),
            "photo_score_estimate": (4 if r["category"] in ("museum","park") else 3),
            "start_time": r.get("start_time"),
            "end_time": r.get("end_time"),
        })
    TAIPEI_NEW_TAIPEI_PLACES = places
    return places


# ==========================================
# 3. 規劃參數（可依實測調整）
# ==========================================
DEFAULT_COORDS = (25.0478, 121.5170)
GREATER_TAIPEI_BBOX = (24.6, 25.35, 121.2, 122.05)  # lat_min, lat_max, lon_min, lon_max

# near：目的地「周邊」半徑 km；corridor：出發地→目的地「沿途」帶寬 km
# max_from_dest：任何一站離目的地的硬上限 km；max_hop：周邊各站之間的最大間距 km
# max_trip_km：出發地到目的地的直線距離上限（超過就代表這種交通方式不適合）
TRANSPORT_PROFILE = {
    "開車":     {"speed": 28.0, "near": 6.0, "corridor": 3.0, "max_from_dest": 18.0, "max_hop": 10.0, "max_trip_km": 70.0},
    "機車":     {"speed": 30.0, "near": 5.0, "corridor": 2.5, "max_from_dest": 15.0, "max_hop": 8.0,  "max_trip_km": 45.0},
    "大眾運輸": {"speed": 20.0, "near": 4.0, "corridor": 2.0, "max_from_dest": 12.0, "max_hop": 6.0,  "max_trip_km": 50.0},
    "步行":     {"speed": 4.5,  "near": 1.5, "corridor": 0.8, "max_from_dest": 3.0,  "max_hop": 1.5,  "max_trip_km": 3.0},
}
MAX_TRAVEL_RATIO = 0.45  # 單程交通時間不得超過總時間的 45%

PREF_TO_CATEGORY = {
    "咖啡廳": "cafe", "室內展覽": "museum", "美食": "restaurant",
    "戶外散步": "park", "逛街購物": "shopping",
}

# ---- 花費估算（NT$，每人；皆為粗估，票價與價位請定期核對）----
# 類型預設值：cafe=飲品+甜點；restaurant=一餐；park=小點心/飲料
CATEGORY_COST_PP = {"cafe": 180, "museum": 100, "shopping": 250, "restaurant": 400, "park": 50}
# 個別景點（名稱含關鍵字即套用）：門票、體驗費或明顯偏離類型預設的地點
PLACE_COST_PP = [
    ("故宮", 350), ("101", 600), ("湯屋", 500), ("纜車", 300), ("動物園", 100),
    ("臺北市立美術館", 30), ("新北市立美術館", 30), ("當代藝術館", 50),
    ("國立臺灣博物館", 30), ("紅毛城", 80), ("十三行", 80), ("黃金博物館", 80),
    ("陶瓷博物館", 80), ("林本源", 80), ("摩天輪", 200), ("藍染", 300), ("手拉坏", 350),
    ("北投溫泉博物館", 0), ("華山1914", 50), ("松山文創", 50), ("剝皮寮", 0),
]
CATEGORY_STAY_MINS = {"cafe": 60, "museum": 90, "shopping": 90, "restaurant": 75, "park": 60}
CATEGORY_NOTE = {
    "cafe": "找個舒服的角落聊聊天、歇歇腳",
    "museum": "慢慢逛展，找一件彼此都喜歡的作品",
    "shopping": "逛逛選物與小店，替彼此挑個小禮物",
    "restaurant": "好好吃一頓，聊聊今天的心得",
    "park": "散步吹風、拍拍照，放慢腳步",
}

# 每次規劃隨機抽一個「氛圍主題」給 Gemini，讓同樣條件也會有不同風格
THEMES = [
    "文青慢活，注重空間與氛圍", "美食探索，吃得盡興", "浪漫散步與夜景感",
    "自然放鬆，遠離人潮", "文化藝術小旅行", "輕鬆好玩的小冒險",
    "在地生活感，像當地人一樣逛", "復古懷舊，老街與老屋",
]

# 讓每個景點都有穩定 id（Gemini 只能用 id 選點，不能自己發明地點）


class PlanRequest(BaseModel):
    start_location: str = "台北車站"
    destination: str = "幫我探索"
    transport: str = "開車"
    budget: str = "NT$ 2,000"
    duration: str = "6 小時"
    preferences: List[str] = ["咖啡廳"]
    rainy_indoor_priority: bool = True
    is_rainy: bool = False
    weather_available: bool = True  # 預報超出範圍/服務失敗時不得誤當晴天
    quiet_priority: bool = False
    photo_priority: bool = False
    # 以下為選填：「重新規劃」時把上一次行程各站的 id 帶回來，這次就會避開它們
    exclude_ids: List[str] = Field(default_factory=list)
    ai_mode: str = "date_flow"
    excluded_categories: List[str] = Field(default_factory=list)
    # 測試用：固定亂數種子（正式環境留空，每次都會不同）
    seed: Optional[int] = None
    # 台灣時間，ISO8601（Flutter DateTime.toIso8601String）
    departure_time: Optional[datetime] = None
    end_time: Optional[datetime] = None  # 行程必須在此時間前結束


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


def estimate_travel_minutes(km: float, transport: str) -> int:
    speed = TRANSPORT_PROFILE.get(transport, {"speed": 25.0})["speed"]
    return max(3, round((km * 1.3 / speed) * 60))


def _to_xy(lat: float, lon: float, lat0: float):
    return lon * 111.32 * math.cos(math.radians(lat0)), lat * 110.57


def route_metrics(p, a, b):
    """
    點 p 相對於「出發地 a → 目的地 b」線段的位置。
    回傳 (t, d_line)：t 為沿線進度（0=出發地、1=目的地，超出代表在線段外），
    d_line 為到線段的垂直距離（km）。
    """
    lat0 = (a[0] + b[0]) / 2
    ax, ay = _to_xy(a[0], a[1], lat0)
    bx, by = _to_xy(b[0], b[1], lat0)
    px, py = _to_xy(p[0], p[1], lat0)
    dx, dy = bx - ax, by - ay
    seg2 = dx * dx + dy * dy
    if seg2 < 1e-6:  # 出發地與目的地幾乎同一點
        return 0.0, math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / seg2
    tc = min(1.0, max(0.0, t))
    return t, math.hypot(px - (ax + tc * dx), py - (ay + tc * dy))


# ==========================================
# 5. 地點解析（出發地 / 目的地文字 → 座標）
# ==========================================
def _normalize(text: str) -> str:
    return (text or "").replace("臺", "台").strip()


def lookup_coords(location: str):
    """先比對行政區/地標表（取最長命中），再比對景點名稱。找不到回傳 None。"""
    clean = _normalize(location)
    if len(clean) < 2:
        return None
    best = None
    for name, coords in TAIPEI_NEW_TAIPEI_COORDS.items():
        if name in clean and (best is None or len(name) > len(best[0])):
            best = (name, coords)
    if best:
        return best[1]
    for p in TAIPEI_NEW_TAIPEI_PLACES:
        if clean in p["name"] or p["name"] in clean:
            return (p["lat"], p["lon"])
    return None


def get_taipei_coords(location: str):
    """給 /weather 用：找不到就用台北車站。"""
    return lookup_coords(location) or DEFAULT_COORDS


def _in_greater_taipei(lat: float, lon: float) -> bool:
    la0, la1, lo0, lo1 = GREATER_TAIPEI_BBOX
    return la0 <= lat <= la1 and lo0 <= lon <= lo1


async def geocode_nominatim(query: str):
    """（需 ENABLE_OSM=1）用 OpenStreetMap Nominatim 解析任意地名。"""
    try:
        async with httpx.AsyncClient(
            timeout=6.0, headers={"User-Agent": "BaeGo/1.0 (date-planner)"}
        ) as client:
            res = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": query, "format": "jsonv2", "limit": 1,
                        "countrycodes": "tw", "accept-language": "zh-TW"},
            )
            data = res.json()
            if data:
                lat, lon = float(data[0]["lat"]), float(data[0]["lon"])
                if _in_greater_taipei(lat, lon):
                    return (lat, lon)
    except Exception as e:
        print("⚠️ Nominatim 解析失敗:", e)
    return None


async def resolve_location(text: str):
    """回傳 ((lat, lon), 是否成功解析)。"""
    coords = lookup_coords(text)
    if coords:
        return coords, True
    if ENABLE_OSM and _normalize(text):
        geo = await geocode_nominatim(_normalize(text))
        if geo:
            return geo, True
    return DEFAULT_COORDS, False


# 政府資料模式：不透過 OpenStreetMap 查詢或自動補充候選景點。


# ==========================================
# 7. 花費估算：每站花費 + 交通費（含回程）
# ==========================================
def place_cost_pp(p: dict) -> int:
    """單一景點每人預估花費。"""
    # Government records may supply a verified zero-cost flag; otherwise show an estimate.
    if p.get("price_per_person") is not None:
        return int(p["price_per_person"])
    for kw, cost in PLACE_COST_PP:
        if kw in p["name"]:
            return cost
    return CATEGORY_COST_PP.get(p["category"], 150)


def place_cost_total(p: dict) -> int:
    """單一景點雙人預估花費。"""
    return place_cost_pp(p) * 2


def parse_budget(text: str) -> int:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0


PARKING_PER_STOP = {"開車": 60, "機車": 20}


def leg_cost(km: float, transport: str) -> int:
    """單程交通費（雙人）。步行 0；大眾運輸每人約 15 + 1.2/km；機車一台油錢；開車油錢+耗損。"""
    road = km * 1.3
    if transport == "步行":
        return 0
    if transport == "大眾運輸":
        return int(round(2 * (15 + 1.2 * road)))
    if transport == "機車":
        return int(round(1.2 * road))
    return int(round(3.0 * road))


def route_legs(ordered: list, start) -> list:
    """出發地 → 各站 → 回到出發地，每段的直線距離（km）。"""
    pts = [start] + [(p["lat"], p["lon"]) for p in ordered] + [start]
    return [haversine_km(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1)]


def transport_cost(ordered: list, start, transport: str) -> int:
    legs = route_legs(ordered, start)
    return sum(leg_cost(k, transport) for k in legs) + PARKING_PER_STOP.get(transport, 0) * len(ordered)


def travel_minutes_oneway(ordered: list, start, transport: str) -> int:
    legs = route_legs(ordered, start)[:-1]  # 不含回程
    return sum(estimate_travel_minutes(k, transport) for k in legs)


def transport_reserve(start, dest, n: int, transport: str) -> int:
    """選點前先替交通費預留一筆：出發→目的地往返 + 各站之間的短程移動 + 停車。"""
    d = haversine_km(start[0], start[1], dest[0], dest[1])
    return int(2 * leg_cost(d, transport) + max(0, n - 1) * leg_cost(1.5, transport)
               + PARKING_PER_STOP.get(transport, 0) * n)


# ==========================================
# 8. 候選地點篩選：沿途順路 or 目的地周邊
# ==========================================
def build_candidates(pool: list, start, dest, has_dest: bool, prof: dict, n: int):
    """
    有指定目的地：只保留「目的地周邊 near」或「出發→目的地沿途 corridor」的景點，
                且任何景點離目的地都不得超過 max_from_dest。
    無指定目的地：以出發地為中心探索。
    候選太少時，逐步放寬半徑（max_from_dest 的硬上限不放寬）。
    回傳 (候選清單, 模式)：ok=足夠；few=範圍內景點不足；fallback=範圍內完全沒有。
    """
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

    if cands:  # 放寬後仍不足：寧可縮減站數，也不拉進離目的地太遠的地點
        return cands, ("ok" if len(cands) >= n else "few")

    # 連硬上限內都沒有任何景點（極端偏遠）：才退而求其次取最近的景點
    ranked = sorted(pool, key=lambda p: haversine_km(dest[0], dest[1], p["lat"], p["lon"]))
    cands = []
    for p in ranked[: n + 2]:
        d = haversine_km(dest[0], dest[1], p["lat"], p["lon"])
        cands.append({**p, "d_dest": d, "t": 0.0, "fit": d, "near": True})
    return cands, "fallback"


# ==========================================
# 9. 近期推薦記憶（讓同樣條件每次都不一樣）
# ==========================================
_RECENT: dict = {}
_RECENT_MAX_KEYS = 300


def _history_key(req: PlanRequest):
    return (_normalize(req.start_location), _normalize(req.destination), req.transport)


def get_recent(req: PlanRequest) -> Counter:
    """最近 5 次相同條件推薦過的景點 id → 出現次數。"""
    c: Counter = Counter()
    for ids in _RECENT.get(_history_key(req), []):
        c.update(ids)
    return c


def get_recent_sets(req: PlanRequest) -> list:
    """最近 5 次相同條件的「整組行程」（用來避免這次和上次一模一樣）。"""
    return [frozenset(ids) for ids in _RECENT.get(_history_key(req), [])]


def remember_plan(req: PlanRequest, ids: list):
    key = _history_key(req)
    if key not in _RECENT:
        if len(_RECENT) >= _RECENT_MAX_KEYS:
            _RECENT.pop(next(iter(_RECENT)))
        _RECENT[key] = deque(maxlen=5)
    _RECENT[key].append(list(ids))


# ==========================================
# 10. 多元選點（演算法版，也是 AI 失敗時的備援）
# ==========================================
def _pick_once(cands: list, n: int, desired: set, indoor_mode: bool, stop_budget: Optional[int],
               prof: dict, want_meal: bool, rng: random.Random, recent: Counter,
               cost_weight: float = 0.0) -> list:
    chosen: list = []
    pool = list(cands)
    cat_cap = max(1, math.ceil(n / 2))
    total = 0

    def score(p, strict: bool):
        cost = place_cost_total(p)
        if stop_budget is not None and total + cost > stop_budget:
            return None                                       # 預算是硬限制，兩階段都不放寬
        cats = [c["category"] for c in chosen]
        if strict:
            if cats.count(p["category"]) >= cat_cap:
                return None
            if p["near"]:
                # 目的地周邊的站，彼此不能相隔太遠（沿途站另由路線帶寬約束）
                near_chosen = [c for c in chosen if c["near"]]
                if near_chosen and min(haversine_km(c["lat"], c["lon"], p["lat"], p["lon"]) for c in near_chosen) > prof["max_hop"]:
                    return None
            elif sum(1 for c in chosen if not c["near"]) >= n // 2:
                # 沿途順路的站最多 n//2 個，確保至少一半的行程真的在目的地周邊
                return None
        s = -0.6 * p["fit"]                                   # 越順路/越靠近目的地越好
        if p["category"] in desired:
            s += 3.0 if p["category"] not in cats else 1.0    # 每個偏好類型先各出現一次
        s -= 4.0 * cats.count(p["category"])                  # 同類型重複扣分 → 多元
        if want_meal and p["category"] == "restaurant" and "restaurant" not in cats:
            s += 1.5                                          # 長行程要有正餐
        if indoor_mode and not p["indoor"]:
            s -= 8.0
        elif not indoor_mode and len(chosen) >= 2 and all(c["indoor"] == p["indoor"] for c in chosen):
            s -= 1.0                                          # 室內外適度搭配
        ref = [c for c in chosen if c["near"]] if p["near"] else []
        if ref:
            s -= 0.5 * min(haversine_km(c["lat"], c["lon"], p["lat"], p["lon"]) for c in ref)
        s -= 4.5 * recent.get(p["id"], 0)                     # 最近推薦過 → 這次盡量換新的
        s -= cost_weight * cost / 100.0                       # 省錢模式才會用到
        if p.get("source") == "osm":
            s -= 1.0                                          # 同分時優先內建精選
        return s + rng.uniform(0, 3.0)                        # 隨機擾動 → 每次結果不同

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
    """回傳 (是否超預算, 是否交通太久, 總花費, 地點花費, 交通花費)。"""
    ordered = order_stops(picks, start)
    stop_cost = sum(place_cost_total(p) for p in picks)
    t_cost = transport_cost(ordered, start, transport)
    total = stop_cost + t_cost
    over = bool(budget) and total > budget
    over_time = travel_minutes_oneway(ordered, start, transport) > MAX_TRAVEL_RATIO * total_mins
    return over, over_time, total, stop_cost, t_cost


def pick_stops(cands, n, desired, indoor_mode, budget, stop_budget, start,
               prof, transport, total_mins, want_meal, rng, recent, recent_sets=(), tries=40):
    """
    多次隨機貪婪挑選。篩選順序：①不超預算 → ②交通時間合理 → ③類型越多元越有機會，
    符合條件的組合中「隨機」取一組（保留每次的變化）。
    預算內湊不出來時改用省錢模式，並回報 over_budget=True 讓呼叫端提示使用者。
    """
    results = []
    for _ in range(tries):
        picks = _pick_once(cands, n, desired, indoor_mode, stop_budget, prof, want_meal, rng, recent)
        if len(picks) < n:
            continue
        over, over_time, total, _, _ = evaluate_plan(picks, start, transport, budget, total_mins)
        results.append(((over, over_time), picks, total))

    if results:
        best_key = min(k for k, _, _ in results)
        if not best_key[0]:  # 找到不超預算的組合
            group = [p for k, p, _ in results if k == best_key]
            fresh = [g for g in group if frozenset(c["id"] for c in g) not in recent_sets]
            group = fresh or group                      # 盡量不要和最近幾次整組相同
            weights = [len({c["category"] for c in g}) ** 2 for g in group]
            return rng.choices(group, weights=weights, k=1)[0], {
                "over_budget": False, "over_time": bool(best_key[1])}

    # 預算內湊不出來 → 省錢模式：盡量挑便宜的，並告知使用者預算偏低
    cheap = []
    for _ in range(tries):
        picks = _pick_once(cands, n, desired, indoor_mode, None, prof, want_meal, rng, recent,
                           cost_weight=3.0)
        if picks:
            over, over_time, total, _, _ = evaluate_plan(picks, start, transport, budget, total_mins)
            cheap.append((total, picks, over_time))
    if not cheap:
        return [], {"over_budget": True, "over_time": False}
    total, picks, over_time = min(cheap, key=lambda x: x[0])
    return picks, {"over_budget": bool(budget) and total > budget, "over_time": over_time}


def validate_selection(picks: list, n: int, prof: dict, start, transport: str,
                       budget: int, total_mins: int, recent_sets=()) -> Optional[str]:
    """檢查 AI 的選點。通過回傳 None，否則回傳「哪裡不符」的說明（會回饋給 AI 重試）。"""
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
    """沿途景點依進度排序，目的地周邊景點再用最近鄰串起來。"""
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
# 11. Gemini：只負責「從候選清單挑選」＋ 寫標題/理由/小提醒
# ==========================================
def build_shortlist(cands: list, rng: random.Random, recent: Counter, per_cat: int = 4) -> list:
    """每個類型先取最順路的前 8 名，剔除近期推薦過的，再隨機抽 per_cat 個，最後打散順序。"""
    by_cat: dict = {}
    for p in sorted(cands, key=lambda p: (p.get("source") == "osm", p["fit"])):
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
        f"你是台灣雙北約會行程規劃師「BaeGo 陪走」。請從【候選地點清單】中，挑選剛好 {n} 個地點組成一趟約會行程。\n\n"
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
# Google Routes 僅在後端有 GOOGLE_MAPS_API_KEY 時使用。
# 此服務會產生計費請求，請在 Google Cloud 設定配額與預算提醒。
GOOGLE_ROUTES_URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
TAIPEI_TZ = timezone(timedelta(hours=8))


def _local_departure(value: Optional[datetime]) -> datetime:
    """將使用者選定的時間轉為台灣時間；缺省用現在加 10 分鐘。"""
    if value is None:
        return datetime.now(TAIPEI_TZ) + timedelta(minutes=10)
    if value.tzinfo is None:
        return value.replace(tzinfo=TAIPEI_TZ)
    return value.astimezone(TAIPEI_TZ)


async def _google_leg_minutes(start, dest, transport: str, when: datetime):
    """可選的 Google Routes API；失敗時回傳 None，不虛構 Google 分鐘數。"""
    key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not key or transport not in ("開車", "步行"):
        return None
    mode = "DRIVE" if transport == "開車" else "WALK"
    body = {
        "origin": {"location": {"latLng": {"latitude": start[0], "longitude": start[1]}}},
        "destination": {"location": {"latLng": {"latitude": dest[0], "longitude": dest[1]}}},
        "travelMode": mode,
    }
    # DRIVE 支援指定未來出發時刻；步行不使用此參數。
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
        # 不記錄密鑰；配額或權限問題僅寫入後端紀錄，仍可用預估數字規劃。
        print(f"Google Routes 無法取得路程（{type(exc).__name__}），改用模型估算")
        return None


async def build_timeline(ordered: list, start, transport: str, total_mins: int,
                         departure_at: datetime, hints: dict, fixed_stays: bool = False):
    """依出發日期與每站交通/停留時間排程；回傳每段時間來源供 UI 標示。"""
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
        live = await _google_leg_minutes(cur, (p["lat"], p["lon"]), transport, t)
        if live is not None:
            mins, km = live
            source = "google_routes"
            used_google = True
        depart = t
        arrival = t + timedelta(minutes=mins)
        wait_minutes = 0
        hours = _simple_daily_hours(p)
        if hours is not None:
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
            "wait_before_open_minutes": wait_minutes,
            "travel_distance_km": round(km, 2),
            "travel_time_source": source,
            "opening_hours_status": _opening_status(p, arrival, leaves),
            "opening_hours_verified_live": False,
            "stay_minutes": stay,
            "name": p["name"],
            "stay": f"停留 {stay // 60} 小時" if stay % 60 == 0 else f"停留 {stay} 分鐘",
            "travel": (f"{transport}約 {mins} 分" + ("（Google Routes）" if source == "google_routes" else "（估算）")),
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


# ==========================================
# 12b. 限時行程：保守的營業時間解析 + 候選路線最佳化
# ==========================================
def _simple_daily_hours(place: dict):
    """Only accept unambiguous daily HH:MM-HH:MM, not weekday schedules.

    Unparseable/complex business hours return None; don't claim they're open.
    """
    raw = str(place.get("service_time_info") or "").strip()
    if not raw or len(raw) > 100:
        return None
    if any(x in raw for x in ("星期", "週", "周", "禮拜", "公休", "休館", "休息", "例假", "假日", "每日不同")):
        return None
    if "24小時" in raw or "24 小時" in raw:
        return (0, 1440)
    # Only plain one time range; reject multiple lines, extra ranges, opaque strings.
    m = re.fullmatch(r"\s*(?:每日|每天|營業時間[:：]?)?\s*([01]?\d|2[0-3]):([0-5]\d)\s*[-–—~～至]\s*([01]?\d|2[0-3]):([0-5]\d)\s*", raw)
    if not m:
        return None
    a = int(m[1]) * 60 + int(m[2])
    b = int(m[3]) * 60 + int(m[4])
    if b <= a:  # overnight/ambiguous, avoid false certainty
        return None
    return a, b


def _opening_status(place: dict, arrives: datetime, leaves: datetime) -> str:
    """confirmed_by_simple_text means text-only match, NOT verified live opening."""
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
                              deadline: datetime, stay_mins: list):
    """Estimate travel (not live timetables) and choose feasible order within time window."""
    current = depart
    pos = start
    sum_minutes = 0
    unknown = 0
    for place, stay in zip(order, stay_mins):
        km = haversine_km(pos[0], pos[1], place["lat"], place["lon"])
        minutes = estimate_travel_minutes(km, transport)
        arrive = current + timedelta(minutes=minutes)
        hours = _simple_daily_hours(place)
        if hours is not None:
            opens = arrive.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=hours[0])
            if arrive < opens:
                arrive = opens  # wait for listed opening hour
        leave = arrive + timedelta(minutes=stay)
        if leave > deadline:
            return None
        status = _opening_status(place, arrive, leave)
        if status == "outside_hours":
            return None
        unknown += status == "unverified"
        current = leave
        pos = (place["lat"], place["lon"])
        sum_minutes += minutes
    return (sum_minutes, unknown, current)


def _best_order_within_window(chosen: list, start, transport: str,
                              depart: datetime, deadline: datetime, hints: dict,
                              alternatives: Optional[list] = None,
                              budget: int = 0, desired: Optional[set] = None,
                              ai_mode: str = "balanced", enforce_date_flow: bool = False):
    """Search both replacement venues and their order, not only the original order.

    Bounded to 10 distinct candidates / 5 stops for predictable demo latency.
    Uses *estimated* travel; does not claim a live TDX timetable or open-now status.
    """
    if not chosen:
        return [], {}
    desired = desired or set()
    # Preserve original picks and add nearby, budget-friendly alternatives.
    pool = []
    seen = set()
    extras = sorted(alternatives or [], key=lambda p: (
        _simple_daily_hours(p) is None,
        p.get("category") not in desired,
        (place_cost_total(p) if ai_mode == "budget" else p.get("fit", 999)),
        (p.get("fit", 999) if ai_mode == "budget" else place_cost_total(p)),
    ))
    # For date flow, put both required endpoint types in the bounded optimizer pool.
    # They are still subject to budget, opening hours and the deadline.
    endpoint_candidates = []
    if enforce_date_flow:
        for needed in ("cafe", "restaurant"):
            match = next((p for p in list(chosen) + extras if p["category"] == needed), None)
            if match is not None:
                endpoint_candidates.append(match)
    for p in endpoint_candidates + list(chosen) + extras:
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
            # Maintain the two-person budget, including the estimated return trip.
            if budget and sum(place_cost_total(p) for p in order) + transport_cost(list(order), start, transport) > budget:
                continue
            default_stays = [max(30, min(120, int(hints.get(p["id"]) or CATEGORY_STAY_MINS.get(p["category"], 60)))) for p in order]
            result = _route_score_and_schedule(order, start, transport, depart, deadline, default_stays)
            stays = default_stays
            if result is None:
                stays = [30] * len(order)
                result = _route_score_and_schedule(order, start, transport, depart, deadline, stays)
            if result is None:
                continue
            minutes, unknown, finish = result
            matched_prefs = len({p["category"] for p in order} & desired)
            # Max stops comes from outer loop; within a count, prefer known posted
            # hours, user preferences, fewer travel minutes, then earlier finish.
            price = sum(place_cost_total(p) for p in order) + transport_cost(list(order), start, transport)
            score = score_mode_order(order, minutes, price, ai_mode, desired, unknown, finish)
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
    return {"message": "BaeGo API 啟動成功！"}


@app.get("/places")
def get_places(city: Optional[str] = None, category: Optional[str] = None,
               keyword: Optional[str] = None, limit: int = Query(default=100, ge=1, le=1000)):
    """Search only imported government data. Query params: city/category/keyword/limit."""
    try:
        rows = refresh_government_places()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"資料庫連線失敗：{exc}") from exc
    if city:
        normalized = city.replace('台', '臺')
        if normalized not in ('臺北市', '新北市'):
            raise HTTPException(status_code=400, detail='city 僅支援臺北市或新北市')
        rows = [p for p in rows if p['city'] == normalized]
    if category:
        rows = [p for p in rows if p['category'] == category]
    if keyword:
        kw = keyword.strip().lower()
        rows = [p for p in rows if kw in p['name'].lower() or kw in (p.get('address') or '').lower()]
    return [
        {"id": p["id"], "name": p["name"], "category": p["category"],
         "price": int(p["price_per_person"]), "price_is_estimate": p["price_is_estimate"],
         "city": p["city"], "district": p["district"], "address": p["address"],
         "lat": p["lat"], "lon": p["lon"], "source_type": p["source_type"],
         "source": "government", "website_url": p["website_url"], "image_url": p["image_url"]}
        for p in rows[:limit]
    ]


@app.get("/data-stats")
def data_stats():
    """Verify number of government records by city and dataset."""
    try:
        rows = refresh_government_places()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"資料庫連線失敗：{exc}") from exc
    extra = {}
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT kind,COUNT(*) AS count FROM baego_transport_stations GROUP BY kind')
                extra['transport_stations']={r['kind']:r['count'] for r in cur.fetchall()}
                cur.execute('SELECT source_type,COUNT(*) AS count FROM baego_reference_records GROUP BY source_type')
                extra['reference_records']={r['source_type']:r['count'] for r in cur.fetchall()}
    except Exception:
        extra['status']='附加資料尚未匯入'
    return {"total": len(rows),
            "by_city": dict(Counter(p["city"] for p in rows)),
            "by_source": dict(Counter(p["source_type"] for p in rows)),
            "by_category": dict(Counter(p["category"] for p in rows)),
            "supplemental": extra}


@app.get("/weather")
async def get_weather(
    location: str = "台北",
    date: Optional[str] = None,
    hour: int = Query(default=12, ge=0, le=23),
):
    """Selected date/hour forecast for itinerary planning (Asia/Taipei).

    Open-Meteo typically forecasts up to 16 calendar days including today.
    Missing/too-distant forecasts are explicitly unknown, never today's weather.
    """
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

    lat, lon = get_taipei_coords(location)
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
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
        # WMO weather codes: 51-67 rain/drizzle, 80-82 showers, 95+ thunderstorms;
        # probability >=50 is also a reason to favor indoor activities.
        rainy_codes = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67,
                       80, 81, 82, 95, 96, 99}
        condition = "rainy" if int(code) in rainy_codes or float(prob) >= 50 else (
            "sunny" if int(code) in (0, 1) else "cloudy"
        )
        return {
            "location": location, "date": selected.isoformat(), "hour": hour,
            "temperature": round(float(temp)), "rain_prob": round(float(prob)),
            "condition": condition, "available": True, "source": "Open-Meteo",
            "forecast": True,
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as exc:
        # Service failures should not be silently classified as sunny.
        return {
            "location": location, "date": selected.isoformat(), "hour": hour,
            "temperature": None, "rain_prob": None, "condition": "unknown",
            "available": False, "source": "Open-Meteo",
            "message": "暫時無法取得所選時間的天氣預報，請稍後再試。",
        }


@app.get('/transport/stations')
def transport_stations(kind: str = 'mrt', location: str = '台北車站', radius_km: float = Query(default=2.0,ge=0.1,le=20), limit: int = Query(default=20,ge=1,le=100)):
    if kind not in ('mrt', 'youbike'):
        raise HTTPException(status_code=400, detail='kind 僅支援 mrt 或 youbike')
    point = lookup_coords(location)
    if point is None:
        raise HTTPException(status_code=400, detail='找不到地點，請輸入已知雙北地名')
    try:
        stations = load_transport(kind)
    except Exception as exc:
        raise HTTPException(status_code=503,detail='尚未匯入交通資料，請執行 import_extra_data.py') from exc
    result=[]
    for st in stations:
        km=haversine_km(point[0],point[1],st['lat'],st['lon'])
        if km <= radius_km:
            st['straight_line_km']=round(km,2)
            if kind=='youbike':
                st['snapshot_only']=True
            result.append(st)
    return sorted(result,key=lambda x:x['straight_line_km'])[:limit]


@app.get('/reference-records')
def reference_records(kind: str = 'park_new_taipei', keyword: str = '', limit: int = Query(default=50,ge=1,le=200)):
    """Records that lack coordinates/dates; these are NOT used for itinerary routing."""
    if kind not in ('park_new_taipei','exhibition_tfam'):
        raise HTTPException(status_code=400, detail='kind 不支援')
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""SELECT record_id AS id,source_type,name,city,district,address,detail,
                          has_coordinates FROM baego_reference_records
                          WHERE source_type=%s AND (%s='' OR name ILIKE %s)
                          ORDER BY name LIMIT %s""",(kind,keyword,'%'+keyword+'%',limit))
                return list(cur.fetchall())
    except Exception as exc:
        raise HTTPException(status_code=503,detail='尚未匯入附加資料') from exc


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
    if conflicts:
        labels = "、".join(CATEGORY_LABELS[c] for c in sorted(conflicts))
        warnings.append(f"已依你的設定排除{labels}，略過衝突的首頁偏好")
    if excluded_categories:
        labels = "、".join(CATEGORY_LABELS[c] for c in sorted(excluded_categories))
        warnings.append(f"已依設定排除：{labels}")
    if not req.weather_available:
        warnings.append("所選日期的天氣預報暫不可用，行程未套用雨天篩選")

    # 0. Load real government POIs every request; fail clearly if import not finished.
    try:
        dataset = refresh_government_places()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"政府資料庫讀取失敗：{exc}") from exc
    if not dataset:
        raise HTTPException(status_code=503, detail="government_places 為空，請先執行 import_data.py")

    # 1. 解析出發地 / 目的地
    start, start_ok = await resolve_location(req.start_location)
    if not start_ok:
        warnings.append(f"找不到出發地「{req.start_location}」，已以台北車站為起點")

    has_dest = bool(req.destination.strip()) and ("探索" not in req.destination)
    if has_dest:
        dest, dest_ok = await resolve_location(req.destination)
        if not dest_ok:
            has_dest, dest = False, start
            warnings.append(f"找不到目的地「{req.destination}」，已改為出發地周邊探索")
    else:
        dest = start

    # 1b. 目的地離出發地太遠，這種交通方式到不了（例如步行）
    if has_dest:
        d_sd = haversine_km(start[0], start[1], dest[0], dest[1])
        if d_sd > prof["max_trip_km"]:
            alt = next((t for t in ("大眾運輸", "機車", "開車")
                        if TRANSPORT_PROFILE[t]["max_trip_km"] >= d_sd), None)
            msg = (f"從「{req.start_location}」到「{req.destination}」直線約 {d_sd:.1f} 公里，"
                   f"{req.transport}太遠")
            msg += f"，建議改用{alt}" if alt else ""
            warnings.append(msg + "；已先改為出發地周邊的行程")
            has_dest, dest = False, start
    anchor_name = req.destination.strip() if has_dest else req.start_location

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
    if not 60 <= total_mins <= 12 * 60:
        raise HTTPException(status_code=400, detail="結束時間須晚於出發時間 1 至 12 小時")
    total_hours = max(1, math.ceil(total_mins / 60))
    if departure_at < datetime.now(TAIPEI_TZ) - timedelta(minutes=1):
        raise HTTPException(status_code=400, detail="出發時間不能早於現在，請重新選擇")

    # 3. 候選池 = PostgreSQL 匯入的政府開放資料，限雙北。
    # Hard exclusion happens BEFORE candidate construction (including geographic fallback).
    pool = allowed_places(dataset, excluded_categories)
    if not pool:
        raise HTTPException(status_code=422, detail="排除設定後沒有可用景點，請恢復部分活動類型")
    id_to_name = {p["id"]: p["name"] for p in pool}
    cands, mode = build_candidates(pool, start, dest, has_dest, prof, n)
    # Conservative store filtering: exclude only when a simple daily-hours range
    # cannot overlap the chosen date/time window. Complex/unknown hours are retained.
    def might_be_open(place):
        hours = _simple_daily_hours(place)
        if hours is None or departure_at.date() != deadline.date():
            return True
        open_from = departure_at.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=hours[0])
        open_until = departure_at.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=hours[1])
        return open_from < deadline and open_until > departure_at
    cands = [place for place in cands if might_be_open(place)]
    # Heuristic ratings are NOT measured noise/crowd/photography values.
    if req.quiet_priority or req.photo_priority:
        for p in cands:
            adjust = 0.0
            if req.quiet_priority:
                adjust += max(0, p.get('quiet_score_estimate', 3) - 3) * 0.8
            if req.photo_priority:
                adjust += max(0, p.get('photo_score_estimate', 3) - 3) * 0.8
            p['fit'] -= adjust
    if mode == "few":
        warnings.append(
            f"「{anchor_name}」周邊的景點資料較少，已縮減為 {len(cands)} 站"
            "（可改變出發地或交通方式）"
        )
    elif mode == "fallback":
        warnings.append(f"「{anchor_name}」周邊找不到合適景點，已改選最近的地點，距離可能較遠")

    # 4. 變化：避開使用者要求排除的、以及最近推薦過的地點
    recent = get_recent(req)
    excluded = set(req.exclude_ids)
    for pid in excluded:
        recent[pid] += 3
    if excluded:
        filtered = [p for p in cands if p["id"] not in excluded]
        if len(filtered) >= min(n, len(cands)):
            cands = filtered
    n = min(n, len(cands))

    # 5. 預算：先替交通費預留，剩下的才是「地點」可用額度（硬限制）
    #    預算太低、湊不出 n 站時，會一站一站減少（最少 2 站），直到符合預算
    budget = parse_budget(req.budget)
    recent_sets = get_recent_sets(req)
    # Skip excluded homepage preferences (exclusion always wins).
    n_planned = n
    while True:
        reserve = transport_reserve(start, dest, n, req.transport)
        stop_budget = max(0, budget - reserve) if budget else None
        chosen, info = pick_stops(cands, n, desired, indoor_mode, budget, stop_budget, start,
                                  prof, req.transport, total_mins, total_hours >= 5, rng,
                                  recent, recent_sets)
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

    # Date flow is a strong rule only when cafe and restaurant are both available.
    flow_available = ("cafe" not in excluded_categories and "restaurant" not in excluded_categories
                      and any(p["category"] == "cafe" for p in cands)
                      and any(p["category"] == "restaurant" for p in cands)
                      and n >= 2)
    if req.ai_mode == "date_flow" and not flow_available:
        warnings.append("約會節奏所需的咖啡廳或餐廳不足，已改採一般順路規劃")
    # 6. 請 Gemini 從「可負擔」的候選清單挑選（最多重試一次，並把驗證失敗原因回饋給它）
    theme = rng.choice(THEMES)
    afford = [p for p in cands if stop_budget is None or place_cost_total(p) <= stop_budget]
    shortlist = build_shortlist(afford, rng, recent)
    if req.ai_mode == "date_flow" and flow_available:
        # Guarantee that both endpoints can reach Gemini shortlist when affordable.
        for cat in ("cafe", "restaurant"):
            if not any(p["category"] == cat for p in shortlist):
                match = next((p for p in afford if p["category"] == cat), None)
                if match is not None:
                    shortlist.append(match)
    avoid_names = [id_to_name[i] for i in list(recent)[:8] if i in id_to_name]
    if GEMINI_API_KEY and len(shortlist) >= n and not info["over_budget"]:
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

    # 7. 依路線排序、推算時間軸、計算花費
    # Search replacement venues too: an original pick that closes early should
    # not force the entire itinerary to disappear if a suitable alternative exists.
    ordered, optimized_stays = _best_order_within_window(
        chosen, start, req.transport, departure_at, deadline, hints,
        alternatives=[p for p in cands if p["id"] not in excluded and
                      (not stop_budget or place_cost_total(p) <= stop_budget)],
        budget=budget, desired=desired, ai_mode=req.ai_mode,
        enforce_date_flow=req.ai_mode == "date_flow" and flow_available,
    )
    if not ordered and req.ai_mode == "date_flow" and flow_available:
        warnings.append("指定時間／預算內無法安排咖啡廳開場與餐廳結尾，已改為可行路線")
        ordered, optimized_stays = _best_order_within_window(
            chosen, start, req.transport, departure_at, deadline, hints,
            alternatives=[p for p in cands if p["id"] not in excluded and
                          (not stop_budget or place_cost_total(p) <= stop_budget)],
            budget=budget, desired=desired, ai_mode="balanced",
        )
    if any(p["category"] in excluded_categories for p in ordered):
        raise HTTPException(status_code=500, detail="推薦結果違反排除設定，已停止回傳")
    if len(ordered) < len(chosen):
        warnings.append(f"為符合時間窗與營業時段，景點數已由 {len(chosen)} 站調整為 {len(ordered)} 站")
    if not ordered:
        warnings.append("目前時間窗與景點營業時間條件下，沒有可確認排入的景點；請延長時間或調整目的地")
    items, total_km, total_travel, final_time, used_google = await build_timeline(
        ordered, start, req.transport, total_mins, departure_at, optimized_stays,
        fixed_stays=True,
    )
    # Google travel times may differ from the optimization's estimates. Re-check
    # both deadline and listed opening hours after calculating actual travel times.
    # If the real driving/walking duration makes a visit invalid, drop that stop.
    while items:
        outside_index = next((i for i, item in enumerate(items)
                              if item["opening_hours_status"] == "outside_hours"), None)
        if outside_index is not None:
            removed = ordered.pop(outside_index)
            warnings.append(f"「{removed['name']}」無法在所列營業時段內完成，已從行程移除")
        elif final_time > deadline:
            removed = ordered.pop()
            warnings.append(f"實際路程超出結束時間，已移除「{removed['name']}」")
        else:
            break
        items, total_km, total_travel, final_time, used_google = await build_timeline(
            ordered, start, req.transport, total_mins, departure_at, optimized_stays,
            fixed_stays=True,
        )
    if req.ai_mode == "date_flow" and flow_available and items and not date_flow_valid(items):
        warnings.append("實際路程／營業時間調整後無法維持咖啡廳開場及餐廳結尾")
    if any(item.get("category") in excluded_categories for item in items):
        raise HTTPException(status_code=500, detail="推薦結果違反排除設定，已停止回傳")
    if any(item.get("opening_hours_status") == "unverified" for item in items):
        warnings.append("部分店家營業時間格式不明或尚未提供，請在出發前確認")
    if final_time > departure_at + timedelta(minutes=total_mins):
        warnings.append("本行程含停留與交通時間，可能超過所選總時數；請縮短停留或減少景點")
    if req.transport == "大眾運輸":
        warnings.append("公共運輸時間目前為估算；點交通指引可另外查 TDX 指定時刻班次")
    elif req.transport == "機車":
        warnings.append("機車交通時間目前為估算，未使用汽車車程冒充機車車程")
    try:
        metro_stations = load_transport('mrt') if req.transport == '大眾運輸' else []
    except Exception:
        metro_stations = []
    for item in items:
        if metro_stations:
            nearest = min(metro_stations, key=lambda st: haversine_km(item['lat'], item['lon'], st['lat'], st['lon']))
            nearby_km = haversine_km(item['lat'], item['lon'], nearest['lat'], nearest['lon'])
            if nearby_km <= 2.0:
                item['nearest_mrt'] = {'name': nearest['name'], 'walk_distance_km_estimate': round(nearby_km * 1.3, 2)}
        item["note"] = notes.get(item["id"]) or CATEGORY_NOTE.get(item["category"], "")

    stop_cost = sum(place_cost_total(p) for p in ordered)
    t_cost = transport_cost(ordered, start, req.transport)
    total_cost = stop_cost + t_cost
    within_budget = (not budget) or total_cost <= budget
    if not within_budget:
        warnings.append(
            f"預算偏低：已選最省方案，預估仍需約 NT${total_cost:,}（預算 NT${budget:,}）"
        )
    if info.get("over_time"):
        warnings.append("交通時間佔比偏高，建議縮小範圍或改用更快的交通方式")

    remember_plan(req, [p["id"] for p in ordered])

    if ai_ok and ai_ok.get("title"):
        title = str(ai_ok["title"])
    else:
        title = f"{anchor_name}雨天約會行程" if indoor_mode else f"{anchor_name}專屬約會行程"
    if ai_ok and ai_ok.get("reason"):
        reason_text = str(ai_ok["reason"])
    elif indoor_mode:
        reason_text = f"精選「{anchor_name}」周邊雨天室內景點、路線順暢"
    else:
        reason_text = f"精選「{anchor_name}」{'沿途與周邊' if has_dest else '周邊'}的多元景點，路線順暢不繞路"

    return {
        "title": title,
        "duration": req.duration,
        "estimated_cost": f"約 NT$ {round(total_cost / 10) * 10:,}（含交通）",
        "transport_summary": f"{req.transport} + 步行",
        "route_summary": f"交通共約 {total_km:.1f} 公里・約 {total_travel} 分（{'部分 Google Routes' if used_google else '模型估算'}）",
        "reason": reason_text,
        "stops": items,
        "departure_time": departure_at.isoformat(timespec="seconds"),
        "requested_end_time": deadline.isoformat(timespec="seconds"),
        "optimization": "candidate_replacement_and_permutation_time_window_estimated_travel",
        "opening_hours_note": "僅能檢查格式明確的每日營業時段；其他店家營業時間尚未驗證",
        "estimated_finish_time": final_time.isoformat(timespec="seconds"),
        "travel_time_source": "mixed_google_and_estimate" if used_google else "estimated",
        "travel_times_are_estimates": any(x["travel_time_source"] == "estimated" for x in items),
        # 以下為新增欄位（舊版 Flutter 會直接忽略，不影響運作）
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
        "place_data_source": "政府公開資料 / PostgreSQL",
        "theme": theme,
        "warning": "；".join(warnings) if warnings else None,
    }
=======
from datetime import datetime, timedelta
import json
import math
import os
import random
import re
from typing import List
from fastapi import FastAPI
from pydantic import BaseModel
import httpx
from google import genai
from google.genai import types

app = FastAPI()

# ★ 如果要啟用 Gemini AI，請把這裡換成你在 Google AI Studio 申請的 API Key
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "AQ.Ab8RN6JfkVpKnPU0vIxAFYPG26RAiDGAMbA9TG_mo3VKZiKd-A")

# ==========================================
# 1. 雙北各行政區與熱門地標精準座標表
# ==========================================
TAIPEI_NEW_TAIPEI_COORDS = {
    # 台北市
    "台北車站": (25.0478, 121.5170), "中正": (25.0324, 121.5183),
    "大同": (25.0560, 121.5100), "大稻埕": (25.0560, 121.5100),
    "中山": (25.0526, 121.5204), "松山": (25.0500, 121.5576),
    "大安": (25.0267, 121.5435), "東區": (25.0416, 121.5509),
    "公館": (25.0149, 121.5342), "萬華": (25.0352, 121.4998),
    "西門": (25.0422, 121.5081), "信義": (25.0330, 121.5654),
    "101": (25.0339, 121.5645), "士林": (25.0928, 121.5246),
    "北投": (25.1368, 121.5065), "內湖": (25.0830, 121.5904),
    "南港": (25.0553, 121.6071), "文山": (24.9897, 121.5705),
    "貓空": (24.9688, 121.5883),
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
    # 預設
    "台北": (25.0478, 121.5170), "臺北": (25.0478, 121.5170),
}

# ==========================================
# 2. 雙北全區真實約會景點資料庫
# ==========================================
TAIPEI_NEW_TAIPEI_PLACES = [
    # --- 台北市：中正 / 台北車站 ---
    {"name": "華山1914文化創意產業園區", "lat": 25.0441, "lon": 121.5294, "category": "museum", "indoor": True},
    {"name": "Simple Kaffa 興波咖啡", "lat": 25.0442, "lon": 121.5293, "category": "cafe", "indoor": True},
    {"name": "國立臺灣博物館", "lat": 25.0428, "lon": 121.5150, "category": "museum", "indoor": True},
    {"name": "京站時尚廣場 Q square", "lat": 25.0493, "lon": 121.5183, "category": "shopping", "indoor": True},

    # --- 台北市：中山 / 大同 / 大稻埕 ---
    {"name": "誠品生活南西店", "lat": 25.0526, "lon": 121.5204, "category": "shopping", "indoor": True},
    {"name": "台北當代藝術館 MOCA", "lat": 25.0507, "lon": 121.5190, "category": "museum", "indoor": True},
    {"name": "Fika Fika Cafe", "lat": 25.0531, "lon": 121.5356, "category": "cafe", "indoor": True},
    {"name": "大稻埕貨櫃市集", "lat": 25.0566, "lon": 121.5078, "category": "park", "indoor": False},
    {"name": "迪化街文創選物聚落", "lat": 25.0558, "lon": 121.5096, "category": "shopping", "indoor": True},
    {"name": "幻猻家珈琲 Pallas Café", "lat": 25.0562, "lon": 121.5105, "category": "cafe", "indoor": True},

    # --- 台北市：信義 / 松山 ---
    {"name": "松山文創園區", "lat": 25.0439, "lon": 121.5605, "category": "museum", "indoor": True},
    {"name": "微風南山 Breeze NAN SHAN", "lat": 25.0342, "lon": 121.5663, "category": "shopping", "indoor": True},
    {"name": "台北101觀景台與購物中心", "lat": 25.0339, "lon": 121.5645, "category": "shopping", "indoor": True},
    {"name": "象山親山步道（夜景）", "lat": 25.0273, "lon": 121.5707, "category": "park", "indoor": False},
    {"name": "Ten Thousand Coffee 微風南山", "lat": 25.0341, "lon": 121.5662, "category": "cafe", "indoor": True},

    # --- 台北市：大安 / 東區 / 公館 ---
    {"name": "大安森林公園", "lat": 25.0297, "lon": 121.5363, "category": "park", "indoor": False},
    {"name": "榕錦時光生活園區", "lat": 25.0308, "lon": 121.5256, "category": "cafe", "indoor": True},
    {"name": "永康街質感選物與美食", "lat": 25.0322, "lon": 121.5297, "category": "restaurant", "indoor": True},
    {"name": "寶藏巖國際藝術村", "lat": 25.0108, "lon": 121.5318, "category": "museum", "indoor": False},
    {"name": "公館商圈與特色咖啡廳", "lat": 25.0149, "lon": 121.5342, "category": "cafe", "indoor": True},

    # --- 台北市：萬華 / 西門 ---
    {"name": "西門紅樓創意市集", "lat": 25.0420, "lon": 121.5069, "category": "museum", "indoor": True},
    {"name": "新富町文化市場", "lat": 25.0366, "lon": 121.5015, "category": "museum", "indoor": True},
    {"name": "蜂大咖啡", "lat": 25.0427, "lon": 121.5059, "category": "cafe", "indoor": True},
    {"name": "剝皮寮歷史街區", "lat": 25.0369, "lon": 121.5021, "category": "park", "indoor": False},

    # --- 台北市：士林 / 北投 ---
    {"name": "國立故宮博物院", "lat": 25.1024, "lon": 121.5485, "category": "museum", "indoor": True},
    {"name": "臺北市立美術館", "lat": 25.0724, "lon": 121.5249, "category": "museum", "indoor": True},
    {"name": "士林官邸公園", "lat": 25.0933, "lon": 121.5322, "category": "park", "indoor": False},
    {"name": "北投溫泉博物館", "lat": 25.1365, "lon": 121.5072, "category": "museum", "indoor": True},
    {"name": "臺北市立圖書館北投分館", "lat": 25.1364, "lon": 121.5063, "category": "museum", "indoor": True},
    {"name": "北投地熱谷", "lat": 25.1379, "lon": 121.5117, "category": "park", "indoor": False},

    # --- 台北市：內湖 / 南港 / 文山貓空 ---
    {"name": "美麗華百樂園摩天輪", "lat": 25.0833, "lon": 121.5575, "category": "shopping", "indoor": True},
    {"name": "碧湖公園湖畔散步", "lat": 25.0825, "lon": 121.5844, "category": "park", "indoor": False},
    {"name": "瓶蓋工廠台北製造所", "lat": 25.0528, "lon": 121.6048, "category": "museum", "indoor": True},
    {"name": "CITYLINK 南港店", "lat": 25.0525, "lon": 121.6068, "category": "shopping", "indoor": True},
    {"name": "貓空纜車與景觀茶坊", "lat": 24.9688, "lon": 121.5883, "category": "cafe", "indoor": True},
    {"name": "臺北市立動物園", "lat": 24.9983, "lon": 121.5810, "category": "park", "indoor": False},

    # --- 新北市：板橋 ---
    {"name": "Mega City 板橋大遠百", "lat": 25.0134, "lon": 121.4670, "category": "shopping", "indoor": True},
    {"name": "那裡的咖啡店 The Place", "lat": 25.0136, "lon": 121.4664, "category": "cafe", "indoor": True},
    {"name": "板橋435藝文特區", "lat": 25.0238, "lon": 121.4526, "category": "museum", "indoor": True},
    {"name": "林本源園邸（林家花園）", "lat": 25.0112, "lon": 121.4547, "category": "park", "indoor": False},

    # --- 新北市：新莊 / 輔大 ---
    {"name": "宏匯廣場 HONHUI PLAZA", "lat": 25.0596, "lon": 121.4494, "category": "shopping", "indoor": True},
    {"name": "國家電影及視聽文化中心", "lat": 25.0553, "lon": 121.4488, "category": "museum", "indoor": True},
    {"name": "中港大排親水步道", "lat": 25.0504, "lon": 121.4525, "category": "park", "indoor": False},
    {"name": "日豐企業社（文青汽車百貨咖啡廳）", "lat": 25.0461, "lon": 121.4491, "category": "cafe", "indoor": True},

    # --- 新北市：淡水 / 八里 ---
    {"name": "滬尾藝文休閒園區", "lat": 25.1763, "lon": 121.4306, "category": "shopping", "indoor": True},
    {"name": "淡水紅毛城", "lat": 25.1754, "lon": 121.4329, "category": "museum", "indoor": True},
    {"name": "朝日夫婦（淡水河畔刨冰咖啡）", "lat": 25.1743, "lon": 121.4342, "category": "cafe", "indoor": True},
    {"name": "淡水金色水岸與漁人碼頭", "lat": 25.1695, "lon": 121.4418, "category": "park", "indoor": False},
    {"name": "八里左岸公園", "lat": 25.1585, "lon": 121.4335, "category": "park", "indoor": False},
    {"name": "十三行博物館", "lat": 25.1574, "lon": 121.4055, "category": "museum", "indoor": True},

    # --- 新北市：三峽 ---
    {"name": "三峽老街（紅磚拱廊散步）", "lat": 24.9333, "lon": 121.3695, "category": "shopping", "indoor": False},
    {"name": "甘樂食堂（百年古厝文創餐酒）", "lat": 24.9347, "lon": 121.3705, "category": "restaurant", "indoor": True},
    {"name": "李梅樹紀念館", "lat": 24.9367, "lon": 121.3665, "category": "museum", "indoor": True},
    {"name": "禾乃川國產豆製所（老醫院改建咖啡）", "lat": 24.9338, "lon": 121.3698, "category": "cafe", "indoor": True},
    {"name": "三峽藍染遊客服務中心（DIY體驗）", "lat": 24.9329, "lon": 121.3693, "category": "museum", "indoor": True},

    # --- 新北市：鶯歌 ---
    {"name": "新北市立美術館", "lat": 24.9518, "lon": 121.3578, "category": "museum", "indoor": True},
    {"name": "新北市立鶯歌陶瓷博物館", "lat": 24.9494, "lon": 121.3522, "category": "museum", "indoor": True},
    {"name": "鶯歌陶瓷老街（手拉坏體驗）", "lat": 24.9522, "lon": 121.3489, "category": "shopping", "indoor": False},
    {"name": "星巴克鶯歌門市（紅磚古蹟咖啡）", "lat": 24.9531, "lon": 121.3504, "category": "cafe", "indoor": True},

    # --- 新北市：三重 / 蘆洲 / 中和 / 永和 ---
    {"name": "新北大都會公園", "lat": 25.0566, "lon": 121.4810, "category": "park", "indoor": False},
    {"name": "空軍三重一村（眷村文創園區）", "lat": 25.0598, "lon": 121.4998, "category": "museum", "indoor": True},
    {"name": "Global Mall 環球新北中和", "lat": 25.0070, "lon": 121.4748, "category": "shopping", "indoor": True},
    {"name": "國立臺灣圖書館與四號公園", "lat": 25.0012, "lon": 121.5126, "category": "park", "indoor": False},
    {"name": "比漾廣場 Beyond Plaza", "lat": 25.0067, "lon": 121.5067, "category": "shopping", "indoor": True},

    # --- 新北市：新店 / 烏來 ---
    {"name": "誠品生活新店（裕隆城）", "lat": 24.9788, "lon": 121.5461, "category": "shopping", "indoor": True},
    {"name": "碧潭風景區（天鵝船散步）", "lat": 24.9571, "lon": 121.5364, "category": "park", "indoor": False},
    {"name": "烏來老街與台車", "lat": 24.8655, "lon": 121.5515, "category": "restaurant", "indoor": False},
    {"name": "烏來瀑布與景觀咖啡", "lat": 24.8475, "lon": 121.5512, "category": "cafe", "indoor": True},
    {"name": "烏來湯屋溫泉體驗", "lat": 24.8640, "lon": 121.5510, "category": "museum", "indoor": True},

    # --- 新北市：林口 ---
    {"name": "MITSUI OUTLET PARK 林口", "lat": 25.0706, "lon": 121.3649, "category": "shopping", "indoor": True},
    {"name": "林口昕境廣場", "lat": 25.0734, "lon": 121.3688, "category": "shopping", "indoor": True},
    {"name": "竹林山觀音寺庭園", "lat": 25.0837, "lon": 121.3886, "category": "park", "indoor": False},

    # --- 新北市：九份 / 瑞芳 / 金山 ---
    {"name": "九份老街（阿妹茶樓景觀）", "lat": 25.1095, "lon": 121.8452, "category": "cafe", "indoor": True},
    {"name": "黃金博物館", "lat": 25.1082, "lon": 121.8586, "category": "museum", "indoor": True},
    {"name": "報時山景觀台（海景散步）", "lat": 25.1157, "lon": 121.8576, "category": "park", "indoor": False},
    {"name": "朱銘美術館", "lat": 25.2470, "lon": 121.6114, "category": "museum", "indoor": False},
    {"name": "金山老街與溫泉泡腳", "lat": 25.2217, "lon": 121.6378, "category": "restaurant", "indoor": True},
]


class PlanRequest(BaseModel):
    start_location: str = "台北車站"
    destination: str = "幫我探索"
    transport: str = "開車"
    budget: str = "NT$ 2,000"
    duration: str = "6 小時"
    preferences: List[str] = ["咖啡廳"]
    rainy_indoor_priority: bool = True
    is_rainy: bool = False


def get_taipei_coords(location: str):
    clean_loc = location.replace("臺", "台").strip()
    for name, coords in TAIPEI_NEW_TAIPEI_COORDS.items():
        if name in clean_loc:
            return coords
    return (25.0478, 121.5170)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    )
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_travel_minutes(km: float, transport: str) -> int:
    speed_kmh = {"開車": 28.0, "機車": 30.0, "大眾運輸": 20.0, "步行": 4.5}.get(transport, 25.0)
    return max(3, round((km * 1.3 / speed_kmh) * 60))


def ask_gemini_to_plan(req: PlanRequest, target_area: str, is_indoor_mode: bool, num_stops: int):
    """請 Gemini AI 針對目標區域與總時間推薦真實存在的約會地點"""
    if not GEMINI_API_KEY or GEMINI_API_KEY == "貼上你的API_KEY":
        return None

    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
你是台灣雙北約會行程規劃師「BaeGo 陪走」。請針對「{target_area}」周邊，規劃 {num_stops} 個真實存在、適合約會且順路的地點。

【使用者條件】
- 出發地：{req.start_location}
- 目標區域：{target_area}（所有地點都必須在 {target_area} 附近）
- 交通方式：{req.transport}
- 預算：{req.budget}
- 總時間：{req.duration}（共 {num_stops} 站）
- 活動偏好：{", ".join(req.preferences)}
- 雨天室內優先：{"是，請優先推薦室內景點" if is_indoor_mode else "否"}

請嚴格回傳 JSON 格式，包含以下欄位：
- title: 10字以內的行程標題
- estimated_cost: 預估雙人總花費（需符合使用者預算 {req.budget}）
- reason: 35字以內的推薦原因
- stops: 包含 {num_stops} 個物件的陣列，每個物件要有 name, lat (數字), lon (數字), stay_mins (整數分鐘數，例如 90), category ("cafe"/"museum"/"shopping"/"restaurant"/"park")
"""
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        return json.loads(response.text)
    except Exception as e:
        print("❌ Gemini API 呼叫失敗，改用雙北資料庫:", e)
        return None


@app.get("/")
def read_root():
    return {"message": "BaeGo API 啟動成功！"}


@app.get("/weather")
async def get_weather(location: str = "台北"):
    lat, lon = get_taipei_coords(location)
    async with httpx.AsyncClient(timeout=10.0) as client:
        weather_res = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,weather_code",
                "hourly": "precipitation_probability",
                "timezone": "Asia/Taipei",
                "forecast_days": 1,
            },
        )
        w_data = weather_res.json()

    temp = round(w_data["current"]["temperature_2m"])
    code = w_data["current"]["weather_code"]
    rain_prob = w_data["hourly"]["precipitation_probability"][datetime.now().hour]
    condition = "sunny" if code <= 1 else ("cloudy" if code <= 48 else "rainy")

    return {
        "location": location,
        "latitude": lat,
        "longitude": lon,
        "temperature": temp,
        "rain_prob": rain_prob,
        "condition": condition,
    }


@app.post("/plan")
async def create_plan(req: PlanRequest):
    is_indoor_mode = req.is_rainy and req.rainy_indoor_priority
    start_lat, start_lon = get_taipei_coords(req.start_location)

    has_specific_dest = bool(req.destination.strip()) and ("探索" not in req.destination)
    target_area = req.destination.strip() if has_specific_dest else req.start_location
    target_lat, target_lon = get_taipei_coords(target_area)

    # 1. 依據總時間動態決定站點數與出發時間
    match = re.search(r"\d+", req.duration)
    total_hours = int(match.group()) if match else 6

    if total_hours <= 3:
        num_stops, start_hour = 2, 13
    elif total_hours <= 6:
        num_stops, start_hour = 3, 12
    elif total_hours <= 8:
        num_stops, start_hour = 4, 11
    else:
        num_stops, start_hour = 5, 10

    # 2. 優先呼叫 Gemini AI
    ai_result = ask_gemini_to_plan(req, target_area, is_indoor_mode, num_stops)
    raw_stops = ai_result.get("stops", []) if ai_result else []

    # 3. 若未啟用 AI，從雙北資料庫依「偏好權重 + 室內優先 + 隨機變化」挑選
    if len(raw_stops) < num_stops:
        pref_map = {
            "咖啡廳": "cafe", "室內展覽": "museum", "美食": "restaurant",
            "戶外散步": "park", "逛街購物": "shopping",
        }
        desired_cats = {pref_map[p] for p in req.preferences if p in pref_map}

        def place_score(p):
            dist = haversine_km(target_lat, target_lon, p["lat"], p["lon"])
            indoor_penalty = 8.0 if (is_indoor_mode and not p["indoor"]) else 0.0
            pref_bonus = -5.0 if p["category"] in desired_cats else 0.0
            jitter = random.uniform(0, 1.5)
            return dist + indoor_penalty + pref_bonus + jitter

        sorted_places = sorted(TAIPEI_NEW_TAIPEI_PLACES, key=place_score)
        default_stay_mins = max(60, min(150, int((total_hours * 60 - num_stops * 20) / num_stops)))
        default_stay_mins = max(60, round(default_stay_mins / 30) * 30)

        raw_stops = [
            {
                "name": p["name"],
                "lat": p["lat"],
                "lon": p["lon"],
                "stay_mins": default_stay_mins,
                "category": p["category"],
            }
            for p in sorted_places[:num_stops]
        ]

    # 4. 依真實交通時間與停留時間動態推算時間軸
    stops = []
    curr_lat, curr_lon = start_lat, start_lon
    curr_time = datetime.now().replace(hour=start_hour, minute=0, second=0, microsecond=0)
    total_km, total_mins = 0.0, 0

    for idx, p in enumerate(raw_stops[:num_stops]):
        p_lat = float(p.get("lat", target_lat))
        p_lon = float(p.get("lon", target_lon))
        dist_km = haversine_km(curr_lat, curr_lon, p_lat, p_lon)
        travel_mins = estimate_travel_minutes(dist_km, req.transport)
        total_km += dist_km * 1.3
        total_mins += travel_mins
        curr_lat, curr_lon = p_lat, p_lon

        if idx > 0:
            curr_time += timedelta(minutes=travel_mins)
            rem = curr_time.minute % 5
            if rem != 0:
                curr_time += timedelta(minutes=(5 - rem))

        stay_mins = int(p.get("stay_mins", 90))
        stay_hours = stay_mins / 60
        stay_text = f"停留 {int(stay_hours)} 小時" if stay_mins % 60 == 0 else f"停留 {stay_hours:.1f} 小時"

        stops.append({
            "time": curr_time.strftime("%H:%M"),
            "name": p["name"],
            "stay": stay_text,
            "travel": f"{req.transport}約 {travel_mins} 分",
            "category": p.get("category", "cafe"),
        })

        curr_time += timedelta(minutes=stay_mins)

    title = (ai_result.get("title") if ai_result else None) or (
        f"{target_area}雨天約會行程" if is_indoor_mode else f"{target_area}專屬約會行程"
    )
    cost = (ai_result.get("estimated_cost") if ai_result else None) or f"約 {req.budget}"
    reason = (ai_result.get("reason") if ai_result else None) or (
        f"精選「{target_area}」周邊雨天室內景點、路線順暢"
        if is_indoor_mode
        else f"精選「{target_area}」周邊符合「{'、'.join(req.preferences)}」偏好的真實順路景點"
    )

    return {
        "title": title,
        "duration": req.duration,
        "estimated_cost": cost,
        "transport_summary": f"{req.transport} + 步行",
        "route_summary": f"共 {total_km:.1f} 公里・約 {total_mins} 分",
        "reason": reason,
        "stops": stops,
    }
>>>>>>> 6b57244a0de2efe647bd82de2af6297574cd9f42
