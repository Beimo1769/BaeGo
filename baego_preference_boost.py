"""BaeGo extra multi-select travel preferences (no external services)."""

# BaeGo's current government dataset has five broad categories.
# Specific intents (desserts, brunch, sunset etc.) use name + description hints.
# Missing evidence is not presented as a match.
COARSE_CATEGORY = {
    '咖啡廳':'cafe', '甜點':'cafe', '美食':'restaurant', '早午餐':'restaurant',
    '室內展覽':'museum', '歷史古蹟':'museum', '逛街購物':'shopping', '拍照景點':'park',
    '戶外散步':'park', '海景':'park', '山景步道':'park', '夕陽夜景':'park',
    '慢遊放鬆':'park', '浪漫約會':'cafe', '新奇體驗':'museum', '親子友善':'museum',
}

# For specialized tastes, match when the place has positive evidence in its name
# or text description (not just an imprecise category).
HINTS = {
    '甜點': ('甜點','蛋糕','甜品','冰淇淋','冰品','冰店','豆花','霜淇淋','糖水',
           '可麗餅','鬆餅','布丁','甜食','第四信用合作社','甜甜圈','gelato','dessert'),
    '早午餐': ('早午餐','brunch','早餐','輕食'),
    '歷史古蹟': ('古蹟','老街','歷史','古堡','古厝','歷史建築','寺廟','文化資產'),
    '拍照景點': ('景觀','地標','彩繪','觀景','花海','攝影','打卡','裝置藝術'),
    '海景': ('海岸','海景','海灘','海濱','沙灘','海邊','港灣','漁港','七星潭','海水浴場'),
    '山景步道': ('步道','登山','山景','森林','林道','山徑','觀景臺','觀景台'),
    '夕陽夜景': ('夕陽','日落','夜景','觀景台','觀景臺','夜間景觀'),
    '慢遊放鬆': ('公園','綠地','花園','森林','溫泉','河濱','草悟道'),
    '浪漫約會': ('花園','夕陽','夜景','摩天輪','景觀','河岸'),
    '新奇體驗': ('體驗','手作','工坊','工作室','導覽','展演','藝術'),
    '親子友善': ('親子','兒童','動物園','科學','體驗','遊樂','教育'),
}


def matching_preferences(place: dict, selected) -> set[str]:
    category = str(place.get('category', ''))
    # Some government descriptions are long and generic: modest relevance.
    name = str(place.get('name') or '').lower()
    desc = str(place.get('description') or '')[:300].lower()
    matched = set()
    for pref in selected:
        coarse = COARSE_CATEGORY.get(pref)
        if coarse is None:
            continue
        if pref in HINTS:
            terms = HINTS[pref]
            # Specialized preference must have specific textual evidence,
            # including if it belongs to a different broad category.
            if any(term.lower() in name or term.lower() in desc for term in terms):
                matched.add(pref)
        elif category == coarse:
            matched.add(pref)
    return matched


def preference_bonus(place: dict, selected, already_chosen) -> float:
    selected = set(selected)
    if not selected:
        return 0.0
    match = matching_preferences(place, selected)
    covered = set().union(*(matching_preferences(p, selected) for p in already_chosen)) if already_chosen else set()
    fresh = match - covered
    # Make exact sub-preferences (dessert etc.) more valuable than generic cafe.
    return min(18.0, 13.0 * len(fresh) + 2.5 * len(match & covered))
