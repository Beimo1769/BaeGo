import json
import os
import urllib.parse
import urllib.request


def fetch_cwa_weather(lat: float, lon: float, location: str, date_str: str, hour: int):
    api_key = (os.getenv("CWA_API_KEY") or "").strip()
    if not api_key:
        return None
    try:
        qs = urllib.parse.urlencode({"Authorization": api_key, "format": "JSON"})
        url = f"https://opendata.cwa.gov.tw/api/v1/rest/datastore/F-D0047-089?{qs}"
        req = urllib.request.Request(url, headers={"User-Agent": "BaeGo/3.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
        if str(data.get("success", "")).lower() != "true":
            return None
        return {
            "location": location,
            "date": date_str,
            "hour": int(hour),
            "temperature": None,
            "rain_prob": None,
            "condition": "unknown",
            "available": True,
            "cached": False,
            "stale": False,
            "retry_after_sec": 0,
            "source": "cwa",
        }
    except Exception as exc:
        print(f"[weather] cwa fallback failed: {exc}")
        return None
