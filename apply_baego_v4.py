"""Install BaeGo UI + request/plan integration, with version checks and backups.
Run from project ROOT (next to main.py, baego.db, baego_app). No .env writes.
"""
from pathlib import Path
from datetime import datetime
import ast, re, shutil, sys

root=Path(__file__).resolve().parent
backend=root/'main.py'
front=root/'baego_app/lib/main.dart'
lib=root/'baego_app/lib'
files=['baego_shell.dart','baego_discovery_home.dart','baego_city_places.dart',
       'baego_preference_picker.dart','baego_wishlist.dart']
package=Path(__file__).parent/'_baego_v4_bundle_files'
# Supports copying files from ZIP beside the patch, or extracting contents with same folder layout.
if not package.is_dir(): package=Path(__file__).parent/'baego_app/lib'

def require(text,anchor,where):
    if anchor not in text: raise RuntimeError(f'{where}: 找不到相容程式位置：{anchor[:75]}')

def update_front(s):
    if '// BAEGO_WISHLIST_PLAN_V4' in s: return s
    require(s,'class PlanningPage extends StatefulWidget', 'main.dart')
    require(s,'final List<String> preferences;', 'main.dart')
    require(s,'this.excludeIds = const [],', 'main.dart')
    require(s,"'preferences': widget.preferences,", 'main.dart')
    s=s.replace('  final List<String> preferences;',
                '  // BAEGO_WISHLIST_PLAN_V4\n  final List<String> preferredPlaceIds;\n  final String preferenceMode;\n  final List<String> preferences;',1)
    s=s.replace('    this.excludeIds = const [],',
                "    this.preferredPlaceIds = const [],\n    this.preferenceMode = 'prefer',\n    this.excludeIds = const [],",1)
    s=s.replace("          'preferences': widget.preferences,",
                "          'preferences': widget.preferences,\n"
                "          'preferred_place_ids': widget.preferredPlaceIds,\n"
                "          'preference_mode': widget.preferenceMode,",1)
    # The user's current PlanningPage already has startLat/startLon; support legacy variants safely.
    if 'final double? startLat;' in s and "'start_lat': widget.startLat," not in s:
        s=s.replace("          'start_location': widget.startLocation,",
                    "          'start_location': widget.startLocation,\n"
                    "          'start_lat': widget.startLat,\n"
                    "          'start_lon': widget.startLon,",1)
    return s

def update_backend(s):
    if '# BAEGO_WISHLIST_PLAN_V4' in s: return s
    anchors=['class PlanRequest(BaseModel):', '    destination_mode: str = "auto"',
             '    start, start_ok = await resolve_location(req.start_location)',
             '    cands, mode = build_candidates(pool, start, dest, has_dest, prof, n)',
             '    if not chosen:\n        warnings.append(',
             '    # 7. 路線排序與時間軸推算',
             '    return {\n        "title": title,']
    for a in anchors: require(s,a,'main.py')
    require(s, '# BAEGO_CITY_ROUTE_V3', 'main.py（需先完成前一版 v3）')
    require(s, '# BAEGO_PREF_V2_START', 'main.py（需先完成前一版偏好 v2）')
    require(s, '    if not start_ok:\n        warnings.append(f"找不到出發地', 'main.py')
    # Explicit fields prevent manual origin coordinates from turning into fallback Taipei.
    s=s.replace('    destination_mode: str = "auto"  # auto / area / endpoint',
       '''    destination_mode: str = "auto"  # auto / area / endpoint
    # BAEGO_WISHLIST_PLAN_V4
    start_lat: Optional[float] = None
    start_lon: Optional[float] = None
    preferred_place_ids: List[str] = Field(default_factory=list)
    preference_mode: str = "prefer"  # prefer / required
''',1)
    s=s.replace('    start, start_ok = await resolve_location(req.start_location)',
       '''    if (req.start_lat is None) != (req.start_lon is None):
        raise HTTPException(status_code=422, detail="目前位置需要同時提供緯度和經度")
    if req.start_lat is not None:
        if not _in_taiwan(req.start_lat, req.start_lon):
            raise HTTPException(status_code=422, detail="目前位置不在支援的臺灣範圍內，請改用手動輸入")
        start, start_ok = (req.start_lat, req.start_lon), True
    else:
        start, start_ok = await resolve_location(req.start_location)
''',1)
    s=s.replace('    if not start_ok:\n        warnings.append(f"找不到出發地「{req.start_location}」，已以台北車站為起點")',
       '''    if not start_ok:
        raise HTTPException(status_code=422, detail=(
            f"無法辨識出發地『{req.start_location}』；請輸入地標、車站或使用目前位置，避免錯誤地從臺北出發"))''',1)
    # IMPORTANT: old stop picker must still respect budget, hours, and existing route optimizer.
    s=s.replace('    cands, mode = build_candidates(pool, start, dest, has_dest, prof, n)',
       '''    cands, mode = build_candidates(pool, start, dest, has_dest, prof, n)
    if req.preference_mode not in ("prefer", "required"):
        raise HTTPException(status_code=422, detail="想去清單模式不支援")
    # Only use actual DB locations inside the candidate region. No cross-county detours.
    requested_ids = list(dict.fromkeys(str(pid) for pid in req.preferred_place_ids))[:30]
    available_ids = {str(p['id']) for p in pool}
    missing_ids = [pid for pid in requested_ids if pid not in available_ids]
    if missing_ids:
        warnings.append(f"想去清單中有 {len(missing_ids)} 個地點已無法使用或遭排除")
    candidate_ids = {str(p['id']) for p in cands}
    outside_ids = [pid for pid in requested_ids if pid in available_ids and pid not in candidate_ids]
    if outside_ids:
        warnings.append(f"想去清單中有 {len(outside_ids)} 個地點不在本次目的地附近或順路範圍")
''',1)
    anchor='    # 7. 路線排序與時間軸推算'
    # App prefers user's selection over AI picks, but existing optimizer may reject infeasible stops.
    insert='''    # Prioritize only eligible saved places; unchanged budget and route constraints still apply.
    preferred_candidates = [p for p in cands if str(p['id']) in requested_ids]
    preferred_candidates.sort(key=lambda p: requested_ids.index(str(p['id'])))
    chosen_ids = {str(p['id']) for p in chosen}
    if preferred_candidates:
        valid_preferred = [p for p in preferred_candidates
                           if stop_budget is None or place_cost_total(p) <= stop_budget]
        combined = valid_preferred + [p for p in chosen if str(p['id']) not in
                                       {str(x['id']) for x in valid_preferred}]
        if len(combined) < n:
            combined += [p for p in cands if str(p['id']) not in
                         {str(x['id']) for x in combined}]
        chosen = combined[:n]
    if req.preference_mode == "required" and len(requested_ids) > n:
        warnings.append(f"你指定了 {len(requested_ids)} 個想去地點，但目前行程預估僅能安排 {n} 站")

'''
    s=s.replace(anchor,insert+anchor,1)
    # Existing source already uses `ordered` after feasibility optimization. Report actually included IDs.
    ret='    return {\n        "title": title,'
    s=s.replace(ret,'''    actual_preferred_ids = [str(p['id']) for p in ordered if str(p['id']) in requested_ids]
    skipped_preferred_ids = [pid for pid in requested_ids if pid not in actual_preferred_ids]
    if skipped_preferred_ids:
        warnings.append(f"已選想去清單中有 {len(skipped_preferred_ids)} 個地點未能排入，可能受到距離、預算、營業時間或行程長度限制")
''' +ret.replace('"title": title,','"title": title,\n        "preferred_place_ids_requested": requested_ids,\n        "preferred_place_ids_planned": actual_preferred_ids,\n        "preferred_place_ids_skipped": skipped_preferred_ids,'),1)
    return s

def main():
    if not backend.is_file() or not front.is_file():
        raise RuntimeError('請把整個更新包解壓縮到內層專案根目錄，與 main.py 同層')
    for file in files:
        if not (package/file).exists(): raise RuntimeError(f'更新包缺少 {file}')
    pubspec=root/'baego_app/pubspec.yaml'
    if not pubspec.exists() or 'shared_preferences:' not in pubspec.read_text(encoding='utf-8'):
        raise RuntimeError('pubspec.yaml 缺少 shared_preferences 套件；請先確認專案依賴。')
    b=backend.read_text(encoding='utf-8-sig')
    f=front.read_text(encoding='utf-8-sig')
    nb=update_backend(b)
    nf=update_front(f)
    ast.parse(nb, filename='main.py')
    # Analyze compatibility BEFORE changing files.
    if 'final double? startLat;' not in nf:
        raise RuntimeError('你的 main.dart 尚未支援 startLat/startLon；為保留定位功能，本更新未修改任何檔案。請提供最新版 main.dart。')
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S')
    backup=root/f'baego_v4_backup_{stamp}'
    backup.mkdir()
    shutil.copy2(backend,backup/'main.py')
    shutil.copy2(front,backup/'main.dart')
    for file in files:
        if (lib/file).exists(): shutil.copy2(lib/file,backup/file)
    try:
        backend.write_text(nb,encoding='utf-8')
        front.write_text(nf,encoding='utf-8')
        for file in files:
            if (package/file).resolve() != (lib/file).resolve():
                shutil.copy2(package/file,lib/file)
    except Exception:
        shutil.copy2(backup/'main.py',backend)
        shutil.copy2(backup/'main.dart',front)
        for file in files:
            if (backup/file).exists(): shutil.copy2(backup/file,lib/file)
        raise
    print('已更新並建立備份：',backup)
    print('下步：python -m py_compile main.py ; cd baego_app ; flutter pub get ; flutter analyze')

if __name__ == '__main__':
    try: main()
    except Exception as exc:
        sys.exit(f'安全停止（未覆蓋不相容檔案）：{exc}')
