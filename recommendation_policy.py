"""Recommendation preference policies. No database or secrets required."""
from collections import Counter

CATEGORY_LABELS = {
    "cafe": "咖啡廳", "museum": "展覽／博物館", "restaurant": "美食／餐廳",
    "park": "公園／戶外散步", "shopping": "逛街購物",
}
AI_MODES = {
    "date_flow": "約會節奏", "balanced": "平衡推薦", "budget": "省錢優先",
    "route": "順路優先", "variety": "多元體驗",
}

def allowed_places(places, excluded):
    banned = set(excluded) & CATEGORY_LABELS.keys()
    return [p for p in places if p.get("category") not in banned]

def effective_preferences(preferences, mapping, excluded):
    banned = set(excluded)
    desired = {mapping[p] for p in preferences if p in mapping}
    conflicts = desired & banned
    return desired - banned, conflicts

def sequence_label(places):
    return " → ".join(CATEGORY_LABELS.get(p.get("category"), p.get("category", "其他")) for p in places)

def date_flow_valid(places):
    return (not places or (len(places) >= 2 and places[0]["category"] == "cafe"
            and places[-1]["category"] == "restaurant"))

def mode_selection_error(places, ai_mode, excluded, require_date_flow=False):
    banned = set(excluded)
    if any(p.get("category") in banned for p in places):
        return "包含使用者已排除的活動類型"
    if ai_mode == "date_flow" and require_date_flow and not date_flow_valid(places):
        return "約會節奏必須第一站為咖啡廳、最後一站為餐廳"
    return None

def score_mode_order(places, minutes, cost, mode, desired, unknown, finish):
    cats = [p["category"] for p in places]
    diversity = len(set(cats))
    pref_coverage = len(set(cats) & set(desired))
    if mode == "budget":
        return (cost, minutes, -pref_coverage, -diversity, unknown, finish)
    if mode == "route":
        return (minutes, cost, -pref_coverage, unknown, finish)
    if mode == "variety":
        return (-diversity, -pref_coverage, minutes, cost, unknown, finish)
    if mode == "date_flow":
        return (not date_flow_valid(places), -pref_coverage, unknown, minutes, cost, finish)
    return (-pref_coverage, unknown, minutes, cost, -diversity, finish)
