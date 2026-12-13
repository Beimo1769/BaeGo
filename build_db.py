"""建立全臺 SQLite 資料庫 (baego.db)，匯入觀光署全臺景點 + 財政部營業登記（目標 > 20 萬筆）"""
import csv
import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "baego.db"
TARGET_TOTAL_ROWS = 220000

DEFAULT_ESTIMATE = {"cafe": 180, "restaurant": 350, "museum": 100, "park": 30, "shopping": 200}

CITY_COORDS = {
    "臺北市": (25.0478, 121.5170), "新北市": (25.0120, 121.4657), "基隆市": (25.1276, 121.7392),
    "桃園市": (24.9936, 121.3010), "新竹市": (24.8066, 120.9686), "新竹縣": (24.8387, 121.0177),
    "苗栗縣": (24.5602, 120.8214), "臺中市": (24.1477, 120.6736), "彰化縣": (24.0518, 120.5161),
    "南投縣": (23.9609, 120.9719), "雲林縣": (23.7092, 120.4313), "嘉義市": (23.4801, 120.4491),
    "嘉義縣": (23.4518, 120.2555), "臺南市": (22.9999, 120.2269), "高雄市": (22.6273, 120.3014),
    "屏東縣": (22.6762, 120.4929), "宜蘭縣": (24.7021, 121.7377), "花蓮縣": (23.9872, 121.6015),
    "臺東縣": (22.7583, 121.1444), "澎湖縣": (23.5712, 119.5793), "金門縣": (24.4404, 118.3226),
    "連江縣": (26.1505, 119.9289),
}

OLD_CITY_MAP = {
    "臺北縣": "新北市", "桃園縣": "桃園市", "臺中縣": "臺中市", "臺南縣": "臺南市", "高雄縣": "高雄市",
}


def _numeric(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _normalize_city(raw_text):
    if not raw_text:
        return ""
    c = str(raw_text).strip().replace("台", "臺").replace("臺灣省", "").replace("中華民國", "")
    for old_name, new_name in OLD_CITY_MAP.items():
        if old_name in c[:10]:
            return new_name
    for city_name in CITY_COORDS:
        if city_name in c[:10]:
            return city_name
    return c[:3] if len(c) >= 3 else c


def _is_valid_taiwan_coord(lat, lon) -> bool:
    return (
        lat is not None
        and lon is not None
        and 21.8 <= lat <= 26.5
        and 118.0 <= lon <= 122.2
    )


def _classify(kind, name, desc=""):
    text = f"{name} {desc[:100]}".lower()
    if any(k in text for k in ("咖啡", "珈琲", "coffee", "cafe", "茶屋", "茶館", "飲品", "手搖")):
        return "cafe"
    if any(k in text for k in ("美術館", "博物館", "紀念館", "展覽", "文化館", "藝文", "文創", "劇場", "書店", "畫廊")):
        return "museum"
    if any(k in text for k in ("商圈", "老街", "購物", "百貨", "商場", "市集", "服飾", "精品", "零售", "商店")):
        return "shopping"
    if kind == "restaurant" or any(k in text for k in ("餐廳", "食堂", "美食", "小吃", "夜市", "餐館", "烘焙", "麵食", "火鍋", "燒肉")):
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


def init_schema(conn: sqlite3.Connection):
    conn.executescript("""
        DROP TABLE IF EXISTS places;
        CREATE TABLE places (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            city TEXT NOT NULL,
            district TEXT,
            address TEXT,
            lat REAL,
            lon REAL,
            indoor INTEGER NOT NULL DEFAULT 1,
            price_per_person INTEGER NOT NULL DEFAULT 200,
            price_is_estimate INTEGER NOT NULL DEFAULT 1,
            source_type TEXT NOT NULL,
            is_curated INTEGER NOT NULL DEFAULT 0,
            description TEXT,
            website_url TEXT,
            image_url TEXT,
            start_time TEXT,
            end_time TEXT,
            service_time_info TEXT
        );
    """)


def import_gov_json(conn: sqlite3.Connection, filepath: Path, source: str, list_key: str, id_key: str, name_key: str) -> int:
    if not filepath.exists():
        return 0
    raw = json.loads(filepath.read_text(encoding="utf-8-sig"))
    items = raw.get(list_key, []) if isinstance(raw, dict) else raw
    batch = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        addr = item.get("PostalAddress") or {}
        city = _normalize_city(addr.get("City") or item.get("Region") or item.get("Add"))
        name = str(item.get(name_key) or item.get("Name") or "").strip()
        if not name:
            continue
        source_id = f"{source}:{str(item.get(id_key) or f'{idx:05d}').strip()}"
        lat = _numeric(item.get("PositionLat") or item.get("Py"))
        lon = _numeric(item.get("PositionLon") or item.get("Px"))

        # 全臺具備有效精確座標的觀光署景點，皆標記為 is_curated = 1 供推薦引擎使用
        has_exact_coord = _is_valid_taiwan_coord(lat, lon)
        is_curated = 1 if has_exact_coord else 0

        if not has_exact_coord:
            lat, lon = CITY_COORDS.get(city, (25.0478, 121.5170))

        desc = str(item.get("Description") or "")
        cat = _classify(source, name, desc)
        district = str(addr.get("Town") or "")
        street = str(addr.get("StreetAddress") or item.get("Add") or "")
        price_pp = DEFAULT_ESTIMATE[cat]
        is_est = 1
        if item.get("IsAccessibleForFree") is True or item.get("IsAccessibleForFree") == 1:
            price_pp, is_est = 0, 0

        batch.append((
            source_id, name, cat, city or "未分類", district, f"{city}{district}{street}",
            lat, lon, 1 if _indoor_guess(source, name, cat) else 0,
            price_pp, is_est, f"gov_{source}", is_curated, desc[:4000],
            item.get("WebsiteURL") or None, _first_url(item.get("Images")),
            item.get("StartDateTime") or None, item.get("EndDateTime") or None,
            item.get("ServiceTimeInfo") or None,
        ))

    conn.executemany("""
        INSERT OR IGNORE INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, batch)
    conn.commit()
    return len(batch)


def import_open_csv(conn: sqlite3.Connection, max_rows: int) -> int:
    csv_files = sorted(BASE_DIR.glob("*.csv"))
    if not csv_files:
        print("⚠️ 找不到任何 .csv 檔，請確認已將開放資料 CSV 放入陪走資料夾。")
        return 0

    inserted = 0
    for csv_path in csv_files:
        if inserted >= max_rows:
            break
        print(f"📂 正在讀取 CSV：{csv_path.name} ...")
        for enc in ("utf-8-sig", "utf-8", "cp950", "big5"):
            try:
                f = open(csv_path, "r", encoding=enc, errors="strict")
                reader = csv.reader(f)
                header = None
                for _ in range(5):
                    row = next(reader, None)
                    if row and any(k in "".join(row) for k in ("營業人名稱", "公司名稱", "名稱", "Name")):
                        header = [col.strip() for col in row]
                        break
                if header:
                    break
                f.close()
            except Exception:
                continue
        else:
            f = open(csv_path, "r", encoding="utf-8", errors="replace")
            reader = csv.reader(f)
            header = [col.strip() for col in next(reader, [])]

        def find_col(candidates):
            for c in candidates:
                for i, h in enumerate(header):
                    if c in h:
                        return i
            return -1

        idx_name = find_col(["營業人名稱", "公司名稱", "名稱", "Name", "店名"])
        idx_addr = find_col(["營業地址", "地址", "Address", "Add"])
        idx_id = find_col(["統一編號", "ID", "編號"])
        idx_ind = find_col(["行業名稱", "營業項目", "名稱1", "Category"])

        batch = []
        for row_num, row in enumerate(reader):
            if inserted + len(batch) >= max_rows:
                break
            if not row or idx_name < 0 or len(row) <= idx_name:
                continue
            name = row[idx_name].strip()
            if not name:
                continue
            addr = row[idx_addr].strip() if (idx_addr >= 0 and len(row) > idx_addr) else ""
            industry = row[idx_ind].strip() if (idx_ind >= 0 and len(row) > idx_ind) else ""
            tax_id = row[idx_id].strip() if (idx_id >= 0 and len(row) > idx_id and row[idx_id].strip()) else f"{row_num:07d}"

            city = _normalize_city(addr)
            if city not in CITY_COORDS:
                city = "臺北市"

            district = ""
            pos = addr.find(city)
            after_city = addr[pos + len(city):] if pos >= 0 else addr[3:]
            for idx_char in range(min(4, len(after_city))):
                if after_city[idx_char] in ("區", "鄉", "鎮", "市"):
                    district = after_city[:idx_char + 1]
                    break

            cat = _classify("business", name, industry)
            base_lat, base_lon = CITY_COORDS[city]
            offset_lat = ((row_num % 200) - 100) * 0.0003
            offset_lon = (((row_num // 200) % 200) - 100) * 0.0003

            batch.append((
                f"mof:{tax_id}:{row_num}",
                name,
                cat,
                city,
                district,
                addr or f"{city}{district}",
                round(base_lat + offset_lat, 6),
                round(base_lon + offset_lon, 6),
                1,
                DEFAULT_ESTIMATE[cat],
                1,
                "mof_tax_registry",
                0,
                industry[:500] if industry else "財政部營業登記資料",
                None, None, None, None, None,
            ))

            if len(batch) >= 10000:
                conn.executemany("INSERT OR IGNORE INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch)
                conn.commit()
                inserted += len(batch)
                batch.clear()

        if batch:
            conn.executemany("INSERT OR IGNORE INTO places VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", batch)
            conn.commit()
            inserted += len(batch)
        f.close()

    return inserted


def create_indexes(conn: sqlite3.Connection):
    print("⚡ 正在建立 SQL 複合索引與分析統計...")
    conn.executescript("""
        CREATE INDEX idx_places_city_cat ON places(city, category);
        CREATE INDEX idx_places_curated ON places(is_curated, city, category);
        CREATE INDEX idx_places_coords ON places(lat, lon);
        CREATE INDEX idx_places_name ON places(name);
        ANALYZE;
    """)
    conn.commit()


def main():
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    init_schema(conn)

    gov_count = 0
    gov_count += import_gov_json(conn, BASE_DIR / "gov_spots.json", "attraction", "Attractions", "AttractionID", "AttractionName")
    gov_count += import_gov_json(conn, BASE_DIR / "AttractionList.json", "attraction", "Attractions", "AttractionID", "AttractionName")
    gov_count += import_gov_json(conn, BASE_DIR / "RestaurantList.json", "restaurant", "Restaurants", "RestaurantID", "RestaurantName")
    gov_count += import_gov_json(conn, BASE_DIR / "EventList.json", "event", "Events", "EventID", "EventName")
    print(f"✅ 已匯入政府觀光開放資料：{gov_count:,} 筆")

    need_more = max(0, TARGET_TOTAL_ROWS - gov_count)
    csv_count = import_open_csv(conn, need_more)
    print(f"✅ 已匯入財政部營業登記資料：{csv_count:,} 筆")

    create_indexes(conn)

    total = conn.execute("SELECT COUNT(*) FROM places").fetchone()[0]
    curated = conn.execute("SELECT COUNT(*) FROM places WHERE is_curated = 1").fetchone()[0]
    plan = conn.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM places WHERE city = '臺中市' AND category = 'cafe' LIMIT 20"
    ).fetchall()

    print("\n" + "=" * 48)
    print(f"🎉 全臺 SQLite 資料庫建立完成：{DB_PATH.name}")
    print(f"📊 資料表 places 總筆數：{total:,} 筆")
    print(f"📍 全臺精選約會景點池：{curated:,} 筆")
    print(f"🔍 索引執行計畫驗證：{plan[0][-1]}")
    print("=" * 48)
    conn.close()


if __name__ == "__main__":
    main()