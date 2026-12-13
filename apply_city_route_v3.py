from pathlib import Path
from datetime import datetime
import sys

root=Path(__file__).resolve().parent
main=root/'main.py'
if not main.exists():
    sys.exit('找不到 main.py，請把補丁放在與 main.py 相同的專案根目錄')
s=main.read_text(encoding='utf-8-sig')
flag='# BAEGO_CITY_ROUTE_V3'
if flag in s:
    print('main.py 已套用 v3，不需重複執行')
    sys.exit(0)
anchors=[ '    # 3. 候選池 = 全臺政府開放資料', '    cands, mode = build_candidates(pool, start, dest, has_dest, prof, n)', '    if not ordered:\n        warnings.append("目前時間窗與景點營業時間條件下，沒有可確認排入的景點；請延長時間或調整目的地")', '    items, total_km, total_travel, final_time, used_google = await build_timeline(', '        "stops": items,', '@app.get("/data-stats")']
missing=[a for a in anchors if a not in s]
if missing: sys.exit('main.py 不是支援的 v4/v2 版本，沒有修改。缺少：'+repr(missing))

# In area mode, candidates should be near the destination; en-route detours are not the goal.
s=s.replace('    cands, mode = build_candidates(pool, start, dest, has_dest, prof, n)', '''    cands, mode = build_candidates(pool, start, dest, has_dest, prof, n)
    if destination_mode == "area" and has_dest:
        # Near-destination exploration, not arbitrary en-route detours.
        nearby = [p for p in cands if p.get("d_dest", 999) <= prof["near"] * 1.8]
        if len(nearby) >= 2:
            cands = nearby
''',1)

# One-stop should never be marketed as a full multi-stop leisure itinerary.
point='    items, total_km, total_travel, final_time, used_google = await build_timeline('
pos=s.find(point, s.find('    if not ordered:\n        warnings.append("目前時間窗與景點營業時間條件下'))
if pos<0: sys.exit('無法定位時間軸，沒有修改')
s=s[:pos]+'''    if destination_mode == "area" and len(ordered) < 2:
        anchor = req.destination.strip() if has_dest else req.start_location
        travel_km = haversine_km(start[0], start[1], dest[0], dest[1])
        extra = (f"目前出發地到「{anchor}」直線約 {travel_km:.0f} 公里，長途交通可能吃掉遊玩時間。"
                 if has_dest and travel_km > 25 else "目前條件下可行的景點不足。")
        raise HTTPException(status_code=422, detail=(
            f"這趟行程目前只能排出 {len(ordered)} 個停留點，不符合『在目的地附近玩』的多站探索需求。"
            + extra + "建議勾選『從目的地當地開始玩』、延長遊玩時間，或改成較近的出發地。"
        ))
''' +s[pos:]

# Add suggestions in response, clearly distinguished from actual ordered itinerary stops.
s=s.replace('        "stops": items,', '''        "stops": items,
        "additional_places": [
            {"id": p["id"], "name": p["name"], "category": p["category"],
             "city": p.get("city"), "district": p.get("district"),
             "address": p.get("address"), "image_url": p.get("image_url"),
             "description": (p.get("description") or "")[:180]}
            for p in sorted((p for p in cands if p["id"] not in {x["id"] for x in ordered}),
                            key=lambda p: (-len(matching_preferences(p, req.preferences)), p.get("fit", 999)))[:16]
        ],
        "additional_places_note": "以下為備選景點，尚未排進行程，營業時間及交通須另行確認",''',1)

# Dynamic categorized discover API from actual curated database.
endpoint='''# BAEGO_CITY_ROUTE_V3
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
    groups = {"景點與文化": [], "在地美食": [], "咖啡與甜點": []}
    cat_to_group = {"park": "景點與文化", "museum": "景點與文化",
                    "shopping": "景點與文化", "restaurant": "在地美食", "cafe": "咖啡與甜點"}
    valid.sort(key=lambda p: (not bool(p.get("image_url")), not bool(p.get("description")), p.get("name", "")))
    seen = set()
    for p in valid:
        group = cat_to_group.get(p.get("category"))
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

'''
s=s.replace('@app.get("/data-stats")', endpoint+'@app.get("/data-stats")',1)
backup=root / f'main.py.before_city_route_v3_{datetime.now():%Y%m%d_%H%M%S}.bak'
backup.write_bytes(main.read_bytes())
main.write_text(s,encoding='utf-8')
print('已更新 main.py。備份:',backup.name)
print('請執行 python -m py_compile main.py，再啟動 FastAPI')
