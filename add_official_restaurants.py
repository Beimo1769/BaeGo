"""Import official Tourism Administration restaurant records into the existing baego.db.
Run in BaeGo backend root alongside Restaurant-json.zip. Safe, idempotent, backups are user's responsibility.
Source: Taiwan Tourism Administration Open Data RestaurantList.json snapshot 2026-12-02.
Does not guarantee a venue is currently open; check official venue hours before traveling.
"""
from collections import Counter
from pathlib import Path
import json
import sqlite3
import zipfile

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'baego.db'
DATA = next((ROOT / name for name in ('Restaurant-json.zip', 'Restaurant-json(1).zip') if (ROOT / name).exists()), None)
if not DB.exists():
    raise SystemExit('找不到 baego.db；請把腳本放在目前後端專案根目錄。')
if DATA is None:
    raise SystemExit('找不到 Restaurant-json.zip；請放在後端專案根目錄與本腳本同一層。')

# Official RestaurantList mixes takeout, gift shops and restaurants.
# Only include probable dining/food stops; filter out clearly non-food listings.
FOOD_TERMS = ('餐', '食堂', '小吃', '麵', '飯', '鍋', '料理', '便當', '餃', '麵線', '火鍋',
              '早午餐', '牛排', '燒肉', '烤肉', '鱔魚', '海鮮', '早餐', '粥', '排骨',
              '雞肉', '鴨肉', '魚湯', '肉圓', '臭豆腐', '滷肉', '蚵仔', '碗粿', '肉粽',
              '豆花', '冰店', '咖啡', '咖啡館', '茶館', '披薩', 'pizza', '壽司', '拉麵',
              '牛肉', '豬腳', '串燒', '炸雞', '義大利麵', '鍋燒', '漢堡')
CAFE_TERMS = ('咖啡', '珈琲', 'cafe', 'café')
NO_FOOD_TERMS = ('遊客中心', '管理處', '風景區', '公園', '資訊站', '博物館', '紀念館')

with zipfile.ZipFile(DATA) as z:
    rows = json.loads(z.read('RestaurantList.json'))['Restaurants']

conn = sqlite3.connect(DB)
existing_names = {(str(city).replace('台', '臺'), str(name).strip())
                  for city,name in conn.execute('select city,name from places')}
counts = Counter()
try:
    with conn:
        for row in rows:
            name = str(row.get('RestaurantName') or '').strip()
            low = name.lower()
            if not name or not any(token.lower() in low for token in FOOD_TERMS):
                continue
            if any(token in name for token in NO_FOOD_TERMS):
                continue
            address = row.get('PostalAddress') or {}
            city = str(address.get('City') or '').replace('台', '臺').strip()
            district = str(address.get('Town') or '').strip()
            street = str(address.get('StreetAddress') or '').strip()
            try:
                lat = float(row['PositionLat']); lon = float(row['PositionLon'])
            except (TypeError, ValueError, KeyError):
                continue
            if not (21.8 < lat < 26.5 and 118 < lon < 122.3 and city):
                continue
            key = (city, name)
            if key in existing_names:
                continue
            official_id = str(row.get('RestaurantID') or '')
            if not official_id:
                continue
            category = 'cafe' if any(token in low for token in CAFE_TERMS) else 'restaurant'
            desc = str(row.get('Description') or '')
            site = str(row.get('WebsiteURL') or '')
            service_info = str(row.get('ServiceTimeInfo') or '')
            images = row.get('Images') or []
            img = images[0].get('URL', '') if images and isinstance(images[0],dict) else ''
            rid = 'official_food:' + official_id
            cur = conn.execute('''INSERT OR IGNORE INTO places
                (id,name,category,city,district,address,lat,lon,indoor,
                 price_per_person,price_is_estimate,source_type,is_curated,description,
                 website_url,image_url,service_time_info)
                 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                 (rid,name,category,city,district,(city+district+street),lat,lon,1,
                  300,1,'gov_restaurant',1,desc,site,img,service_info))
            if cur.rowcount:
                existing_names.add(key)
                counts[city] += 1
finally:
    conn.close()
print('已匯入官方餐飲資料：', sum(counts.values()), '筆；既有資料未覆蓋。')
for city,count in counts.most_common():
    print(' ',city, count)
print('資料為官方公開清單，非即時營業或可訂位保證；餐飲消費價格為粗估。')
