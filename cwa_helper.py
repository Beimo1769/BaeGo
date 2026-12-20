from datetime import datetime
import json
import os
import re
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

TAIPEI_TZ = ZoneInfo("Asia/Taipei")

CITY_ALIASES = {
    "台北": "臺北市", "台北市": "臺北市", "臺北": "臺北市",
    "新北": "新北市", "新北市": "新北市",
    "基隆": "基隆市", "基隆市": "基隆市",
    "桃園": "桃園市", "桃園市": "桃園市",
    "新竹市": "新竹市", "新竹": "新竹市", "新竹縣": "新竹縣",
    "苗栗": "苗栗縣", "苗栗縣": "苗栗縣",
    "台中": "臺中市", "台中市": "臺中市", "臺中": "臺中市", "台中車站": "臺中市",
    "彰化": "彰化縣", "彰化縣": "彰化縣",
    "南投": "南投縣", "南投縣": "南投縣",
    "雲林": "雲林縣", "雲林縣": "雲林縣",
    "嘉義市": "嘉義市", "嘉義": "嘉義市", "嘉義縣": "嘉義縣",
    "台南": "臺南市", "台南市": "臺南市", "臺南": "臺南市",
    "高雄": "高雄市", "高雄市": "高雄市",
    "屏東": "屏東縣", "屏東縣": "屏東縣",
    "宜蘭": "宜蘭縣", "宜蘭縣": "宜蘭縣",
    "花蓮": "花蓮縣", "花蓮縣": "花蓮縣",
    "台東": "臺東縣", "台東縣": "臺東縣", "臺東": "臺東縣",
    "澎湖": "澎湖縣", "澎湖縣": "澎湖縣",
    "金門": "金門縣", "金門縣": "金門縣",
    "連江": "連江縣", "馬祖": "連江縣",
}

def _normalize_city(location: str) -> str:
    text = (location or "").strip()
    if text in CITY_ALIASES:
        return CITY_ALIASES[text]
    for key, val in CITY_ALIASES.items():
        if key in text:
            return val
    return text.replace("台", "臺")

def _parse_iso(dt_str: str):
    if not dt_str:
        return None
    try:
        dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.replace(tzinfo=TAIPEI_TZ)
        return dt.astimezone(TAIPEI_TZ)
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

def fetch_cwa_weather(lat: float, lon: float, location: str, date_str: str, hour: int):
    api_key = (os.getenv("CWA_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        target_city = _normalize_city(location)
        params = {"Authorization": api_key, "format": "JSON"}
        if target_city:
            params["LocationName"] = target_city
        qs = urllib.parse.urlencode(params)
        url = f"https://opendata.cwa.gov.tw/api/v1/rest/datastore/F-D0047-089?{qs}"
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
            loc_list = grp.get("Location") or grp.get("location") or []
            for loc in loc_list:
                name = loc.get("LocationName") or loc.get("locationName") or ""
                if not target_city or target_city in name or name in target_city:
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

        elements = matched_loc.get("WeatherElement") or matched_loc.get("weatherElement") or []
        temp = None
        rain_prob = None
        desc = ""

        def pick_entry(times):
            best = None
            best_diff = None
            for item in times or []:
                start = _parse_iso(item.get("StartTime") or item.get("startTime") or item.get("DataTime") or "")
                end = _parse_iso(item.get("EndTime") or item.get("endTime") or "")
                if not start:
                    continue
                if end and start <= target_dt <= end:
                    return item
                diff = abs((start - target_dt).total_seconds())
                if best_diff is None or diff < best_diff:
                    best_diff = diff
                    best = item
            return best

        for el in elements:
            elem_name = el.get("ElementName") or el.get("elementName") or ""
            times = el.get("Time") or el.get("time") or []
            entry = pick_entry(times)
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
            "location": location,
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
    except Exception as exc:
        print(f"[weather] cwa fallback failed: {exc}")
        return None
