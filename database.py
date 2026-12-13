"""全臺 SQLite 資料庫存取層：從 baego.db（20 萬筆以上真實開放資料）執行索引 SQL 查詢"""
import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "baego.db"
_PLACES_CACHE = None


def get_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise RuntimeError("找不到 baego.db，請先在終端機執行 python build_db.py 建立資料庫")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _datetime_or_none(v):
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def _row_to_place(row: sqlite3.Row) -> dict:
    start = _datetime_or_none(row["start_time"])
    end = _datetime_or_none(row["end_time"])
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "city": row["city"],
        "district": row["district"] or "",
        "address": row["address"] or "",
        "lat": float(row["lat"]),
        "lon": float(row["lon"]),
        "indoor": bool(row["indoor"]),
        "price_per_person": int(row["price_per_person"]),
        "price_is_estimate": bool(row["price_is_estimate"]),
        "source_type": row["source_type"],
        "description": row["description"] or "",
        "website_url": row["website_url"],
        "image_url": row["image_url"],
        "start_time": start,
        "end_time": end,
        "service_time_info": row["service_time_info"],
    }


def load_places():
    """透過 SQLite 索引查詢載入全臺精選景點（並驗證資料庫總規模）"""
    global _PLACES_CACHE
    if _PLACES_CACHE is not None:
        return _PLACES_CACHE

    conn = get_connection()
    try:
        total_rows = conn.execute("SELECT COUNT(*) FROM places").fetchone()[0]
        cursor = conn.execute("""
            SELECT *
            FROM places
            WHERE is_curated = 1
            ORDER BY id
        """)
        now_utc = datetime.now().astimezone()
        rows = []
        for r in cursor.fetchall():
            place = _row_to_place(r)
            if place["source_type"] == "gov_event":
                end = place["end_time"]
                if end is None or end < now_utc:
                    continue
            rows.append(place)
    finally:
        conn.close()

    print(f"🗄️ SQLite 全臺模式已連線：資料庫總筆數 {total_rows:,} 筆｜全臺推薦景點池 {len(rows):,} 筆")
    _PLACES_CACHE = rows
    return rows


def find_location_by_name(keyword: str) -> dict | None:
    """從 22 萬筆全臺資料庫中搜尋地標或店家名稱，供出發地／目的地地理編碼使用"""
    q = (keyword or "").strip()
    if not q:
        return None
    conn = get_connection()
    try:
        # 優先精確比對精選景點，再模糊搜尋全臺 22 萬筆資料
        row = conn.execute(
            "SELECT name, lat, lon, city, address FROM places WHERE name = ? ORDER BY is_curated DESC LIMIT 1",
            (q,),
        ).fetchone()
        if not row:
            row = conn.execute(
                "SELECT name, lat, lon, city, address FROM places WHERE name LIKE ? ORDER BY is_curated DESC LIMIT 1",
                (f"%{q}%",),
            ).fetchone()
        if not row:
            return None
        return {
            "name": row["name"],
            "lat": float(row["lat"]),
            "lon": float(row["lon"]),
            "city": row["city"],
            "address": row["address"] or "",
        }
    finally:
        conn.close()


def search_places_sql(city: str | None = None, category: str | None = None, keyword: str | None = None, limit: int = 50):
    """對全臺 20 萬筆完整資料表進行條件與索引查詢"""
    conn = get_connection()
    try:
        sql = "SELECT * FROM places WHERE 1=1"
        params: list = []
        if city:
            sql += " AND city = ?"
            params.append(city)
        if category:
            sql += " AND category = ?"
            params.append(category)
        if keyword:
            sql += " AND name LIKE ?"
            params.append(f"%{keyword}%")
        sql += " LIMIT ?"
        params.append(limit)
        return [_row_to_place(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def load_transport(kind=None):
    """即時大眾運輸與 YouBike 由外部 TDX API 動態取得"""
    return []