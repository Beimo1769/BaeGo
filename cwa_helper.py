from datetime import datetime
import json
import os
import re
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

TAIPEI_TZ = ZoneInfo("Asia/Taipei")

# 常見縣市對應的鄉鎮預報資料集（若 CWA 帳號/版本有調整，可在這裡集中改）
TOWNSHIP_DATASETS = {
    "臺北市": "F-D0047-061",
    "新北市": "F-D0047-069",
    "桃園市": "F-D0047-005",
    "臺中市": "F-D0047-073",
    "臺南市": "F-D0047-077",
    "高雄市": "F-D0047-065",
    "基隆市": "F-D0047-049",
    "新竹市": "F-D0047-053",
    "新竹縣": "F-D0047-009",
    "苗栗縣": "F-D0047-013",
    "彰化縣": "F-D0047-017",
    "南投縣": "F-D0047-021",
    "雲林縣": "F-D0047-025",
    "嘉義市": "F-D0047-057",
    "嘉義縣": "F-D0047-029",
    "屏東縣": "F-D0047-033",
    "宜蘭縣": "F-D0047-001",
    "花蓮縣": "F-D0047-041",
    "臺東縣": "F-D0047-037",
    "澎湖縣": "F-D0047-045",
    "金門縣": "F-D0047-081",
    "連江縣": "F-D0047-085",
}

COUNTY_KEYWORDS = [
    ("臺北", "臺北市"), ("台北", "臺北市"),
    ("新北", "新北市"),
    ("基隆", "基隆市"),
    ("桃園", "桃園市"),
    ("新竹市", "新竹市"), ("新竹縣", "新竹縣"), ("新竹", "新竹市"),
    ("苗栗", "苗栗縣"),
    ("臺中", "臺中市"), ("台中", "臺中市"),
    ("彰化", "彰化縣"),
    ("南投", "南投縣"),
    ("雲林", "雲林縣"),
    ("嘉義市", "嘉義市"), ("嘉義縣", "嘉義縣"), ("嘉義", "嘉義市"),
    ("臺南", "臺南市"), ("台南", "臺南市"),
    ("高雄", "高雄市"),
    ("屏東", "屏東縣"),
    ("宜蘭", "宜蘭縣"),
    ("花蓮", "花蓮縣"),
    ("臺東", "臺東縣"), ("台東", "臺東縣"),
    ("澎湖", "澎湖縣"),
    ("金門", "金門縣"),
    ("連江", "連江縣"), ("馬祖", "連江縣"),
]

# 常見景點/商圈 -> (縣市, 鄉鎮) 補充提示（只做加速，非唯一來源）
SPOT_HINTS = {
    "淡水": ("新北市", "淡水區"),
    "漁人碼頭": ("新北市", "淡水區"),
    "九份": ("新北市", "瑞芳區"),
    "十分": ("新北市", "平溪區"),
    "逢甲": ("臺中市", "西屯區"),
    "一中": ("臺中市", "北區"),
    "日月潭": ("南投縣", "魚池鄉"),
    "墾丁": ("屏東縣", "恆春鎮"),
    "安平": ("臺南市", "安平區"),
    "駁二": ("高雄市", "鹽埕區"),
}

SPOT_HINTS = {
    # 新北市
    "新莊": ("新北市", "新莊區"),
    "蘆洲": ("新北市", "蘆洲區"),
    "三重": ("新北市", "三重區"),
    "板橋": ("新北市", "板橋區"),
    "中和": ("新北市", "中和區"),
    "永和": ("新北市", "永和區"),
    "新店": ("新北市", "新店區"),
    "土城": ("新北市", "土城區"),
    "樹林": ("新北市", "樹林區"),
    "汐止": ("新北市", "汐止區"),
    "林口": ("新北市", "林口區"),
    "三峽": ("新北市", "三峽區"),
    "鶯歌": ("新北市", "鶯歌區"),
    "五股": ("新北市", "五股區"),
    "泰山": ("新北市", "泰山區"),
    "淡水": ("新北市", "淡水區"),
    "漁人碼頭": ("新北市", "淡水區"),
    "八里": ("新北市", "八里區"),
    "瑞芳": ("新北市", "瑞芳區"),
    "九份": ("新北市", "瑞芳區"),
    "金瓜石": ("新北市", "瑞芳區"),
    "平溪": ("新北市", "平溪區"),
    "十分": ("新北市", "平溪區"),
    "烏來": ("新北市", "烏來區"),
    "金山": ("新北市", "金山區"),
    "萬里": ("新北市", "萬里區"),
    "野柳": ("新北市", "萬里區"),
    "碧潭": ("新北市", "新店區"),
    "輔大": ("新北市", "新莊區"),
    # 臺北市
    "信義": ("臺北市", "信義區"),
    "101": ("臺北市", "信義區"),
    "西門": ("臺北市", "萬華區"),
    "西門町": ("臺北市", "萬華區"),
    "龍山寺": ("臺北市", "萬華區"),
    "北投": ("臺北市", "北投區"),
    "陽明山": ("臺北市", "北投區"),
    "士林": ("臺北市", "士林區"),
    "故宮": ("臺北市", "士林區"),
    "內湖": ("臺北市", "內湖區"),
    "大安": ("臺北市", "大安區"),
    "東區": ("臺北市", "大安區"),
    "永康街": ("臺北市", "大安區"),
    "萬華": ("臺北市", "萬華區"),
    "中山": ("臺北市", "中山區"),
    "寧夏夜市": ("臺北市", "大同區"),
    "大稻埕": ("臺北市", "大同區"),
    "迪化街": ("臺北市", "大同區"),
    "松山": ("臺北市", "松山區"),
    "饒河夜市": ("臺北市", "松山區"),
    "文山": ("臺北市", "文山區"),
    "貓空": ("臺北市", "文山區"),
    "動物園": ("臺北市", "文山區"),
    "南港": ("臺北市", "南港區"),
    "大同": ("臺北市", "大同區"),
    "中正": ("臺北市", "中正區"),
    "北車": ("臺北市", "中正區"),
    "華山": ("臺北市", "中正區"),
    # 基隆 / 桃園 / 新竹 / 苗栗
    "基隆廟口": ("基隆市", "仁愛區"),
    "和平島": ("基隆市", "中正區"),
    "中壢": ("桃園市", "中壢區"),
    "大溪": ("桃園市", "大溪區"),
    "青埔": ("桃園市", "中壢區"),
    "竹北": ("新竹縣", "竹北市"),
    "內灣": ("新竹縣", "橫山鄉"),
    "城隍廟": ("新竹市", "北區"),
    "南庄": ("苗栗縣", "南庄鄉"),
    "勝興車站": ("苗栗縣", "三義鄉"),
    "大湖": ("苗栗縣", "大湖鄉"),
    # 臺中 / 彰化 / 南投 / 雲林 / 嘉義
    "台中車站": ("臺中市", "中區"),
    "逢甲": ("臺中市", "西屯區"),
    "一中": ("臺中市", "北區"),
    "勤美": ("臺中市", "西區"),
    "高美濕地": ("臺中市", "清水區"),
    "清水": ("臺中市", "清水區"),
    "東海": ("臺中市", "西屯區"),
    "鹿港": ("彰化縣", "鹿港鎮"),
    "八卦山": ("彰化縣", "彰化市"),
    "日月潭": ("南投縣", "魚池鄉"),
    "清境": ("南投縣", "仁愛鄉"),
    "溪頭": ("南投縣", "鹿谷鄉"),
    "埔里": ("南投縣", "埔里鎮"),
    "阿里山": ("嘉義縣", "阿里山鄉"),
    "文化路夜市": ("嘉義市", "東區"),
    # 臺南 / 高雄 / 屏東
    "安平": ("臺南市", "安平區"),
    "赤崁樓": ("臺南市", "中西區"),
    "國華街": ("臺南市", "中西區"),
    "花園夜市": ("臺南市", "北區"),
    "奇美博物館": ("臺南市", "仁德區"),
    "駁二": ("高雄市", "鹽埕區"),
    "旗津": ("高雄市", "旗津區"),
    "西子灣": ("高雄市", "鼓山區"),
    "左營": ("高雄市", "左營區"),
    "蓮池潭": ("高雄市", "左營區"),
    "六合夜市": ("高雄市", "新興區"),
    "瑞豐夜市": ("高雄市", "左營區"),
    "墾丁": ("屏東縣", "恆春鎮"),
    "恆春": ("屏東縣", "恆春鎮"),
    "小琉球": ("屏東縣", "琉球鄉"),
    "東港": ("屏東縣", "東港鎮"),
    # 宜蘭 / 花蓮 / 臺東 / 離島
    "礁溪": ("宜蘭縣", "礁溪鄉"),
    "羅東": ("宜蘭縣", "羅東鎮"),
    "頭城": ("宜蘭縣", "頭城鎮"),
    "烏石港": ("宜蘭縣", "頭城鎮"),
    "蘇澳": ("宜蘭縣", "蘇澳鎮"),
    "太魯閣": ("花蓮縣", "秀林鄉"),
    "七星潭": ("花蓮縣", "新城鄉"),
    "東大門": ("花蓮縣", "花蓮市"),
    "瑞穗": ("花蓮縣", "瑞穗鄉"),
    "池上": ("臺東縣", "池上鄉"),
    "鹿野": ("臺東縣", "鹿野鄉"),
    "知本": ("臺東縣", "卑南鄉"),
}



def _norm_tw(text: str) -> str:
    return (text or "").strip().replace("台", "臺")


def _extract_county(*texts: str) -> str:
    merged = " ".join(_norm_tw(t) for t in texts if t)
    for kw, county in COUNTY_KEYWORDS:
        if kw in merged:
            return county
    for key, (county, _) in SPOT_HINTS.items():
        if key in merged:
            return county
    return ""


def _extract_township(location: str, address_hint: str = "") -> str:
    for src in (location, address_hint):
        s = _norm_tw(src)
        m = re.search(r"([\u4e00-\u9fff]{1,4}(?:區|鄉|鎮|市))", s)
        if m:
            candidate = m.group(1)
            if candidate not in TOWNSHIP_DATASETS:
                return candidate
        for key, (_, town) in SPOT_HINTS.items():
            if key in s:
                return town
    return ""


def _parse_iso(dt_str: str):
    if not dt_str:
        return None
    try:
        dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        return dt.replace(tzinfo=TAIPEI_TZ) if dt.tzinfo is None else dt.astimezone(TAIPEI_TZ)
    except ValueError:
        return None


def _extract_number(val):
    if val is None:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(val))
    if not m:
        return None
    num = float(m.group(0))
    return int(num) if num.is_integer() else num


def _infer_condition(text: str, rain_prob):
    s = text or ""
    if any(k in s for k in ("雷", "陣雨", "雨")):
        return "rain"
    if any(k in s for k in ("陰", "雲")):
        return "cloudy"
    if "晴" in s:
        return "clear"
    if isinstance(rain_prob, (int, float)) and rain_prob >= 50:
        return "rain"
    return "cloudy" if text else "unknown"


def _fetch_dataset(api_key: str, dataset_id: str, target_name: str, date_str: str, hour: int, location_label: str):
    params = {"Authorization": api_key, "format": "JSON"}
    if target_name:
        params["LocationName"] = target_name
    url = f"https://opendata.cwa.gov.tw/api/v1/rest/datastore/{dataset_id}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "BaeGo/3.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status != 200:
            return None
        data = json.loads(resp.read().decode("utf-8"))

    if str(data.get("success", "")).lower() != "true":
        return None

    records = data.get("records") or {}
    groups = records.get("Locations") or records.get("location") or []
    matched_loc = None
    for grp in groups:
        for loc in (grp.get("Location") or grp.get("location") or []):
            name = _norm_tw(loc.get("LocationName") or loc.get("locationName") or "")
            if not target_name or target_name in name or name in target_name:
                matched_loc = loc
                break
        if matched_loc:
            break
    if not matched_loc:
        return None

    target_hour = int(hour)
    try:
        target_dt = datetime.fromisoformat(f"{date_str}T{target_hour:02d}:00:00").replace(tzinfo=TAIPEI_TZ)
    except ValueError:
        target_dt = datetime.now(TAIPEI_TZ).replace(hour=target_hour, minute=0, second=0, microsecond=0)

    temp = None
    rain_prob = None
    desc = ""

    def pick_entry(times):
        best, best_diff = None, None
        for item in times or []:
            start = _parse_iso(item.get("StartTime") or item.get("startTime") or item.get("DataTime") or "")
            end = _parse_iso(item.get("EndTime") or item.get("endTime") or "")
            if not start:
                continue
            if end and start <= target_dt <= end:
                return item
            diff = abs((start - target_dt).total_seconds())
            if best_diff is None or diff < best_diff:
                best_diff, best = diff, item
        return best

    for el in (matched_loc.get("WeatherElement") or matched_loc.get("weatherElement") or []):
        elem_name = el.get("ElementName") or el.get("elementName") or ""
        entry = pick_entry(el.get("Time") or el.get("time") or [])
        if not entry:
            continue
        vals = entry.get("ElementValue") or entry.get("elementValue") or []
        first = vals[0] if isinstance(vals, list) and vals else (vals if isinstance(vals, dict) else {})

        if "溫度" in elem_name and temp is None:
            for k in ("Temperature", "WeatherTemperature", "elementValue"):
                if k in first:
                    temp = _extract_number(first.get(k))
                    break
        elif "降雨機率" in elem_name and rain_prob is None:
            for k in ("ProbabilityOfPrecipitation", "PoP12h", "elementValue"):
                if k in first:
                    rain_prob = _extract_number(first.get(k))
                    break
        elif ("天氣現象" in elem_name or "天氣預報綜合描述" in elem_name) and not desc:
            for k in ("Weather", "WeatherDescription", "elementValue"):
                if k in first and isinstance(first.get(k), str):
                    desc = first.get(k)
                    break

    if temp is None and rain_prob is None:
        return None

    return {
        "location": location_label,
        "date": date_str,
        "hour": target_hour,
        "temperature": temp,
        "rain_prob": rain_prob,
        "condition": _infer_condition(desc, rain_prob),
        "available": True,
        "cached": False,
        "stale": False,
        "retry_after_sec": 0,
        "source": "cwa",
    }


def fetch_cwa_weather(
    lat: float,
    lon: float,
    location: str,
    date_str: str,
    hour: int,
    county_hint: str = "",
    address_hint: str = "",
):
    api_key = (os.getenv("CWA_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        county = _extract_county(county_hint, address_hint, location)
        township = _extract_township(location, address_hint)

        # 1. 優先查鄉鎮預報（如 新北市 -> 淡水區）
        dataset_id = TOWNSHIP_DATASETS.get(county)
        if dataset_id and township:
            town_res = _fetch_dataset(api_key, dataset_id, township, date_str, hour, location)
            if town_res:
                town_res["granularity"] = "township"
                return town_res

        # 2. 退回全臺縣市預報 F-D0047-089
        county_res = _fetch_dataset(api_key, "F-D0047-089", county or _norm_tw(location), date_str, hour, location)
        if county_res:
            county_res["granularity"] = "county"
            return county_res
        return None
    except Exception as exc:
        print(f"[weather] cwa fetch failed: {exc}")
        return None
