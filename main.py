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