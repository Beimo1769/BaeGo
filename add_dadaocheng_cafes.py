"""Add verified Dadaocheng cafes to existing baego.db without deleting any rows.

Source of name/address/coordinates:
- Pallas: https://pallascafe.easy.co/store-locator and
  https://tw.near-place.com/cafe-nearby-huansunjiajiabei-pallas-cafe-no-14hao-lane-14-section-1-dihua-street-datong-district/de
- Fleisch: https://taipei.fun-taiwan.com/fnf-item.aspx?pid=G20140618042631
Opening hours and pricing intentionally unspecified: check official sites before visiting.
"""
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent / 'baego.db'
if not DB.is_file():
    raise SystemExit(f'資料庫不存在：{DB}')

cafes = [
    ('verified_cafe:pallas_dadaocheng', '幻猻家珈琲 Pallas Cafe & Roaster',
     '臺北市大同區迪化街一段14巷14號', 25.0541599, 121.509734,
     '大稻埕老宅咖啡店，以自家烘焙咖啡與甜點聞名。',
     'https://pallascafe.easy.co/store-locator'),
    ('verified_cafe:fleisch_dadaocheng', '福來許珈琲館 Fleisch Café',
     '臺北市大同區迪化街一段76號', 25.055722, 121.509889,
     '迪化街復古風格的咖啡與餐飲空間。',
     'https://www.kkday.com/zh-tw/blog/122544/asia-taiwan-taipei-dadaocheng-cafe'),
]

con = sqlite3.connect(DB)
try:
    con.execute('BEGIN')
    for id_, name, address, lat, lon, desc, web in cafes:
        con.execute('''INSERT OR IGNORE INTO places
            (id, name, category, city, district, address, lat, lon,
             indoor, price_per_person, price_is_estimate, source_type,
             is_curated, description, website_url, image_url)
            VALUES (?, ?, 'cafe', '臺北市', '大同區', ?, ?, ?,
                    1, 200, 1, 'verified_local', 1, ?, ?, NULL)''',
                    (id_, name, address, lat, lon, desc, web))
    con.commit()
    print('咖啡店資料已補充（或原本已存在），未刪除任何商圈／景點。')
    print('請重新啟動 FastAPI，讓探索頁更新。')
finally:
    con.close()
