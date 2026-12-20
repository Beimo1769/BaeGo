import json
import os
import urllib.parse
import urllib.request
from datetime import datetime


def fetch_openweather(lat: float, lon: float, location: str, date_str: str, hour: int):
    api_key = os.getenv("OPENWEATHER_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        qs = urllib.parse.urlencode({
            "lat": lat,
            "lon": lon,
            "appid": api_key,
            "units": "metric",
            "lang": "zh_tw",
        })
        url = f"https://api.openweathermap.org/data/2.5/forecast?{qs}"
        req = urllib.request.Request(url, headers={"User-Agent": "BaeGo/3.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))

        items = data.get("list") or []
        if not items:
            return None

        target_dt = datetime.strptime(f"{date_str} {int(hour):02d}:00:00", "%Y-%m-%d %H:%M:%S")
        best = min(
            items,
            key=lambda it: abs(
                (datetime.strptime(it["dt_txt"], "%Y-%m-%d %H:%M:%S") - target_dt).total_seconds()
            ),
        )
        main_info = best.get("main") or {}
        w_list = best.get("weather") or [{}]
        w0 = w_list[0] if isinstance(w_list[0], dict) else {}
        wid = int(w0.get("id", 800))
        pop = best.get("pop", 0) or 0
        rain_prob = int(round(float(pop) * 100))

        if 200 <= wid < 600 or rain_prob >= 50:
            condition = "rainy"
        elif 600 <= wid < 700:
            condition = "snowy"
        elif wid == 800:
            condition = "sunny"
        else:
            condition = "cloudy"

        return {
            "location": location,
            "date": date_str,
            "hour": int(hour),
            "temperature": round(float(main_info.get("temp", 0)), 1),
            "rain_prob": rain_prob,
            "condition": condition,
            "description": w0.get("description", ""),
            "available": True,
            "cached": False,
            "stale": False,
            "retry_after_sec": 0,
            "source": "openweather",
        }
    except Exception as exc:
        print(f"[weather] openweather fallback failed: {exc}")
        return None
