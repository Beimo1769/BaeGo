"""BaeGo v5: preference matching, wish-list priority, and location helpers.
Only existing place data is used; no fabricated businesses or hours.
"""
from __future__ import annotations

from typing import Iterable

# UI display labels and older values intentionally map to the same canonical key.
ALIASES = {
    '咖啡': 'cafe', '咖啡廳': 'cafe', 'cafe': 'cafe',
    '甜點': 'dessert', 'dessert': 'dessert',
    '美食': 'food', '在地美食': 'food', 'restaurant': 'food',
    '早午餐': 'brunch', 'brunch': 'brunch',
    '藝文': 'art', '藝文展覽': 'art', '室內展覽': 'art', 'art': 'art',
    '歷史古蹟': 'history', '歷史街區': 'history', 'history': 'history',
    '逛街': 'shopping', '逛街購物': 'shopping', '購物選物': 'shopping', 'shopping': 'shopping',
    '拍照景點': 'photography', '攝影景點': 'photography', 'photography': 'photography',
    '自然': 'nature', '公園綠地': 'nature', '戶外散步': 'nature', 'nature': 'nature',
    '海景': 'sea', '海岸風景': 'sea', 'sea': 'sea',
    '山景步道': 'hiking', '山林步道': 'hiking', 'hiking': 'hiking',
    '夕陽夜景': 'night_view', 'night_view': 'night_view',
    '慢步調': 'relax', '慢遊放鬆': 'relax', 'relax': 'relax',
    '浪漫約會': 'romantic', 'romantic': 'romantic',
    '探索新鮮事': 'experience', '新奇體驗': 'experience', 'experience': 'experience',
    '親子出遊': 'family', '親子友善': 'family', 'family': 'family',
}

CATEGORY_HINT = {
    'cafe': 'cafe', 'dessert': 'cafe', 'food': 'restaurant', 'brunch': 'restaurant',
    'art': 'museum', 'history': 'museum', 'shopping': 'shopping',
    'photography': 'park', 'nature': 'park', 'sea': 'park', 'hiking': 'park',
    'night_view': 'park', 'relax': 'park', 'romantic': 'park',
    'experience': 'museum', 'family': 'museum',
}

# Strong matching of specialized tastes uses name/description, not category alone.
KEYWORDS = {
    'dessert': ('甜點','蛋糕','冰淇淋','冰品','豆花','布丁','可麗露','鬆餅','烘焙','甜品','仙草','車輪餅'),
    'brunch': ('早午餐','brunch','早餐','輕食'),
    'history': ('古蹟','老街','歷史','文化資產','古厝','老屋','歷史建築','古城'),
    'photography': ('攝影','拍照','觀景','打卡','景觀','彩繪'),
    'sea': ('海岸','海景','海灘','沙灘','漁港','海濱','海灣','海水浴場'),
    'hiking': ('步道','登山','森林','山徑','健行','瀑布'),
    'night_view': ('夜景','夕陽','日落','觀景台','星空'),
    'relax': ('療癒','悠閒','慢活','溫泉','花園'),
    'romantic': ('情人','約會','浪漫','花海'),
    'experience': ('體驗','手作','DIY','工作坊','互動'),
    'family': ('親子','兒童','動物園','遊樂','親子館'),
}

def normalized_preferences(values: Iterable[str]) -> set[str]:
    return {ALIASES[v] for v in values if v in ALIASES}

def matching_preferences(place: dict, preferences: Iterable[str]) -> set[str]:
    wanted = normalized_preferences(preferences)
    category = str(place.get('category') or '')
    text = ' '.join(str(place.get(k) or '') for k in ('name', 'description', 'district')).lower()
    matches = set()
    # Broad interests can match category, specialized interests MUST match content.
    broad_categories = {
        'cafe': 'cafe', 'food': 'restaurant', 'art': 'museum',
        'shopping': 'shopping', 'nature': 'park'
    }
    for interest, cat in broad_categories.items():
        if interest in wanted and category == cat:
            matches.add(interest)
    for interest, words in KEYWORDS.items():
        if interest in wanted and any(word.lower() in text for word in words):
            matches.add(interest)
    return matches

def best_fitting_places(places: list[dict], preferences: list[str], preferred_ids: Iterable[str] = ()) -> list[dict]:
    favorites = set(map(str, preferred_ids))
    return sorted(places, key=lambda p: (
        str(p.get('id')) not in favorites,
        -len(matching_preferences(p, preferences)),
        float(p.get('fit', 999)),
    ))
