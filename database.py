"""免 PostgreSQL 輕量版 database.py：直接讀取 Downloads 裡的政府開放資料 JSON"""
import json
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ESTIMATE = {"cafe": 180, "restaurant": 350, "museum": 100, "park": 30, "shopping": 200}
_PLACES_CACHE = None


def get_connection():
    raise RuntimeError("目前為本機 JSON 模式，未啟用 PostgreSQL")


def _numeric(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _normalize_city(city):
    return "臺北市" if city in ("台北市", "臺北市") else (city or "")


def _classify(kind, name, desc):
    if kind == "restaurant":
        if any(k in name for k in ("咖啡", "珈琲", "Coffee", "coffee", "Cafe", "Café", "茶屋", "茶館", "下午茶")):
            return "cafe"
        return "restaurant"
    text = (name + " " + (desc or "")[:100]).lower()
    if any(k in text for k in ("咖啡", "珈琲", "coffee", "cafe", "茶屋")):
        return "cafe"
    if any(k in text for k in ("美術館", "博物館", "紀念館", "展覽", "文化館", "藝文", "文創", "劇場", "文化中心", "歷史館")):
        return "museum"
    if any(k in text for k in ("商圈", "老街", "購物", "百貨", "商場", "市集", "outlet")):
        return "shopping"
    if any(k in text for k in ("餐廳", "食堂", "美食", "小吃", "夜市")):
        return "restaurant"
    if kind == "event":
        return "museum"
    return "park"


def _indoor_guess(kind, name, category):
    if kind == "event":
        return any(k in name for k in ("室內", "展覽", "美術館", "博物館", "講座", "劇場"))
    if category in ("cafe", "restaurant", "shopping"):
        return True
    if category == "museum":
        return not any(k in name for k in ("園區", "老街", "戶外", "步道"))
    return False


def _first_url(xs):
    if isinstance(xs, list):
        for x in xs:
            if isinstance(x, dict) and x.get("URL"):
                return str(x["URL"])
    return None


def _datetime_or_none(v):
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _parse_file(filepath: Path, source: str, list_key: str, id_key: str, name_key: str):
    if not filepath.exists():
        return []
    raw = json.loads(filepath.read_text(encoding="utf-8-sig"))
    items = raw.get(list_key, []) if isinstance(raw, dict) else raw
    rows = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        addr = item.get("PostalAddress") or {}
        city = _normalize_city(addr.get("City") or item.get("Region"))
        if city not in ("臺北市", "新北市"):
            continue
        lat = _numeric(item.get("PositionLat") or item.get("Py"))
        lon = _numeric(item.get("PositionLon") or item.get("Px"))
        if lat is None or lon is None or not (24.6 <= lat <= 25.4 and 121.1 <= lon <= 122.1):
            continue
        name = str(item.get(name_key) or item.get("Name") or "").strip()
        source_id = str(item.get(id_key) or f"{source}-{idx:04d}").strip()
        if not name:
            continue
        start = _datetime_or_none(item.get("StartDateTime")) if source == "event" else None
        end = _datetime_or_none(item.get("EndDateTime")) if source == "event" else None
        if source == "event" and (end is None or end < datetime.now(end.tzinfo)):
            continue

        desc = str(item.get("Description") or "")
        cat = _classify(source, name, desc)
        district = str(addr.get("Town") or "")
        street = str(addr.get("StreetAddress") or item.get("Add") or "")
        price_pp = DEFAULT_ESTIMATE[cat]
        is_est = True
        if item.get("IsAccessibleForFree") is True or item.get("IsAccessibleForFree") == 1:
            price_pp, is_est = 0, False

        rows.append({
            "id": source_id,
            "name": name,
            "category": cat,
            "city": city,
            "district": district,
            "address": f"{city}{district}{street}",
            "lat": lat,
            "lon": lon,
            "indoor": _indoor_guess(source, name, cat),
            "price_per_person": price_pp,
            "price_is_estimate": is_est,
            "source_type": source,
            "description": desc[:4000],
            "website_url": item.get("WebsiteURL") or None,
            "image_url": _first_url(item.get("Images")),
            "start_time": start,
            "end_time": end,
            "service_time_info": item.get("ServiceTimeInfo") or None,
        })
    return rows


def load_places():
    """從本機 JSON 載入雙北景點（首次讀取後快取於記憶體）"""
    global _PLACES_CACHE
    if _PLACES_CACHE is not None:
        return _PLACES_CACHE

    rows = []
    # 優先讀取你原本的 gov_spots.json；若沒有則找 AttractionList.json
    if (BASE_DIR / "gov_spots.json").exists():
        rows.extend(_parse_file(BASE_DIR / "gov_spots.json", "attraction", "Attractions", "AttractionID", "AttractionName"))
    elif (BASE_DIR / "AttractionList.json").exists():
        rows.extend(_parse_file(BASE_DIR / "AttractionList.json", "attraction", "Attractions", "AttractionID", "AttractionName"))

    # 如果之後有拿到餐廳或活動 JSON，直接丟進 Downloads 就會自動匯入
    rows.extend(_parse_file(BASE_DIR / "RestaurantList.json", "restaurant", "Restaurants", "RestaurantID", "RestaurantName"))
    rows.extend(_parse_file(BASE_DIR / "EventList.json", "event", "Events", "EventID", "EventName"))

    print(f"🇹🇼 本機 JSON 模式已載入雙北資料：{len(rows)} 筆")
    _PLACES_CACHE = rows
    return rows


def load_transport(kind=None):
    """未啟用 PostgreSQL 時回傳空清單（台北 YouBike 仍會正常抓即時資料）"""
    return []