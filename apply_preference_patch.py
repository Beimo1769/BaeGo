"""Run in project ROOT next to main.py. Keeps timestamped backup; idempotent."""
from pathlib import Path
from datetime import datetime
import sys

root = Path(__file__).resolve().parent
main = root / 'main.py'
if not main.is_file():
    sys.exit('找不到 main.py：請將本檔案與 baego_preference_boost.py 放在後端專案根目錄。')
text = main.read_text(encoding='utf-8-sig')
flag = '# BAEGO_PREF_V2_START'
if flag in text:
    print('此版本已經完成偏好整合，沒有重複修改。')
    sys.exit(0)
anchors = [
    'PREF_TO_CATEGORY = {',
    'desired, conflicts = effective_preferences(req.preferences, PREF_TO_CATEGORY, excluded_categories)',
    'cands = [place for place in cands if might_be_open(place)]',
    's = -0.6 * p["fit"]',
    'source, ai_ok = "algorithm", None',
    '"preference_coverage": sorted({p["category"] for p in ordered} & desired),',
]
missing = [a for a in anchors if a not in text]
if missing:
    sys.exit('main.py 與已知 v4 不同，安全起見未修改。找不到：' + ', '.join(missing))

text = ("from baego_preference_boost import COARSE_CATEGORY, matching_preferences, preference_bonus\n"
        "# BAEGO_PREF_V2_START\n" + text) if not text.startswith('from __future__ import') else text
# Don't disrupt future imports or other main code: insert near PREF_TO_CATEGORY.
if text.startswith('from __future__ import') or text.startswith('from baego_preference_boost'):
    text = text.replace('PREF_TO_CATEGORY = {',
        '# BAEGO_PREF_V2_START\nfrom baego_preference_boost import COARSE_CATEGORY, matching_preferences, preference_bonus\nPREF_TO_CATEGORY = {',1) if not text.startswith('from baego_preference_boost') else text
# Ensure one import definition only, placed near mapping. The inserted first line
# is only necessary if main lacks future imports.
if text.startswith('from baego_preference_boost'):
    text = text.replace('from baego_preference_boost import COARSE_CATEGORY, matching_preferences, preference_bonus\n# BAEGO_PREF_V2_START\n','',1)
    text = text.replace('PREF_TO_CATEGORY = {',
        '# BAEGO_PREF_V2_START\nfrom baego_preference_boost import COARSE_CATEGORY, matching_preferences, preference_bonus\nPREF_TO_CATEGORY = {',1)

# Extend only existing coarse mapping, keep all other constraints unchanged.
text = text.replace('desired, conflicts = effective_preferences(req.preferences, PREF_TO_CATEGORY, excluded_categories)',
    'desired, conflicts = effective_preferences(req.preferences, {**PREF_TO_CATEGORY, **COARSE_CATEGORY}, excluded_categories)',1)
# score specialized matching directly inside pick loop
text = text.replace('s = -0.6 * p["fit"]',
    's = -0.6 * p["fit"]\n        s += preference_bonus(p, _BAEGO_ACTIVE_PREFS, chosen)',1)
# Patch is request-local: avoid mutable global when concurrent requests run!
# Instead pass requested preferences via local selected metadata on each candidate.
text = text.replace('preference_bonus(p, _BAEGO_ACTIVE_PREFS, chosen)',
    'preference_bonus(p, p.get("_baego_requested_prefs", ()), chosen)',1)
text = text.replace('cands = [place for place in cands if might_be_open(place)]',
    'cands = [place for place in cands if might_be_open(place)]\n'
    '    for _candidate in cands:\n'
    '        _candidate["_baego_requested_prefs"] = tuple(req.preferences)',1)
# Algorithm fallback scoring and API response both expose coverage (transparent).
text = text.replace('source, ai_ok = "algorithm", None',
    'source, ai_ok = "algorithm", None\n'
    '    _all_requested = set(req.preferences)',1)
text = text.replace('"preference_coverage": sorted({p["category"] for p in ordered} & desired),',
    '"preference_coverage": sorted({p["category"] for p in ordered} & desired),\n'
    '        "requested_preferences": req.preferences,\n'
    '        "matched_preferences": sorted(set().union(*(matching_preferences(p, _all_requested) for p in ordered)) if ordered else set()),',1)
# Prevent Gemini from selecting only broad categories if special taste requested.
text = text.replace('"6. 盡量符合活動偏好；排除規則優先於首頁偏好。\\n"',
    '"6. 盡量符合活動偏好；甜點、海景等細部偏好須選擇名稱或描述確實符合的地點；排除規則優先。\\n"',1)
# Main.py may have a UTF8 BOM; preserve plain UTF8 output and create backup.
backup = root / f'main.py.before_baego_preferences_{datetime.now():%Y%m%d_%H%M%S}.bak'
backup.write_bytes(main.read_bytes())
main.write_text(text, encoding='utf-8')
print('已更新 main.py，備份：', backup.name)
print('請執行：python -m py_compile main.py baego_preference_boost.py')
