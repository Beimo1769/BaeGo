"""Install BaeGo UI without replacing the user's main.dart / database / secrets.
Run from BaeGo project root after copying this script and baego_shell.dart there.
"""
from pathlib import Path
from datetime import datetime
import shutil
import sys

root = Path(__file__).resolve().parent
flutter_root = root / 'baego_app'
main_path = flutter_root / 'lib' / 'main.dart'
pubspec = flutter_root / 'pubspec.yaml'
backend = root / 'main.py'
shell_input = root / 'baego_shell.dart'
shell_target = flutter_root / 'lib' / 'baego_shell.dart'
manifest = flutter_root / 'android' / 'app' / 'src' / 'main' / 'AndroidManifest.xml'

for required in (main_path, pubspec, backend, shell_input):
    if not required.is_file():
        sys.exit(f'找不到 {required}；請先確認已在內層專案根目錄。')

stamp = datetime.now().strftime('%Y%m%d_%H%M%S')

def save(path, content):
    old = path.read_text(encoding='utf-8')
    if old == content:
        print('沒有變更：', path.relative_to(root))
        return
    copy = path.with_name(path.name + '.before_ui_' + stamp)
    shutil.copy2(path, copy)
    path.write_text(content, encoding='utf-8')
    print('已更新：', path.relative_to(root), '；備份：', copy.name)

s = main_path.read_text(encoding='utf-8')
if "import 'baego_shell.dart';" not in s:
    s = "import 'baego_shell.dart';\n" + s
old = 'home: const BaeGoHomePage(),'
if old in s:
    s = s.replace(old, 'home: const BaeGoShell(),', 1)
elif 'home: const BaeGoShell(),' not in s:
    sys.exit('main.dart 入口結構與預期不同；停止安裝以免破壞組員程式。')
if 'final double? startLat;' not in s:
    anchor = '  final String startLocation;'
    if anchor not in s:
        sys.exit('找不到 PlanningPage.startLocation；已停止。')
    s = s.replace(anchor, anchor + '\n  final double? startLat;\n  final double? startLon;\n  final String destinationMode;', 1)
    anchor = '    required this.startLocation,'
    if anchor not in s:
        sys.exit('找不到 PlanningPage 建構子；已停止。')
    s = s.replace(anchor, anchor + "\n    this.startLat,\n    this.startLon,\n    this.destinationMode = 'auto',", 1)
if "'start_lat': widget.startLat" not in s:
    needle = "'start_location': widget.startLocation,"
    if needle not in s:
        sys.exit('找不到 /plan 的 start_location 資料；已停止。')
    # only first occurrence is request body (later history condition may remain unchanged).
    s = s.replace(needle, needle + "\n          'start_lat': widget.startLat,\n          'start_lon': widget.startLon,\n          'destination_mode': widget.destinationMode,", 1)
save(main_path, s)

pub = pubspec.read_text(encoding='utf-8')
if '\n  geolocator:' not in pub:
    anchor = '  shared_preferences:'
    if anchor not in pub: sys.exit('找不到 pubspec.yaml 的 dependencies 插入位置。')
    pub = pub.replace(anchor, '  geolocator: ^13.0.4\n' + anchor, 1)
save(pubspec, pub)

back = backend.read_text(encoding='utf-8')
if '    start_lat: Optional[float]' not in back:
    anchor = '    start_location: str = "台北車站"'
    if anchor not in back: sys.exit('找不到 Python PlanRequest；請確認使用 v4 main.py。')
    back = back.replace(anchor, anchor + '\n    start_lat: Optional[float] = Field(None, ge=21.0, le=27.0)\n    start_lon: Optional[float] = Field(None, ge=117.0, le=123.0)', 1)
if 'if req.start_lat is not None and req.start_lon is not None:' not in back:
    anchor = '    start, start_ok = await resolve_location(req.start_location)\n'
    if anchor not in back: sys.exit('找不到 Python create_plan 出發地解析位置。')
    replacement = (
        '    if (req.start_lat is None) != (req.start_lon is None):\n'
        '        raise HTTPException(422, detail="目前位置需同時提供緯度與經度")\n'
        '    if req.start_lat is not None and req.start_lon is not None:\n'
        '        start, start_ok = (req.start_lat, req.start_lon), True\n'
        '    else:\n'
        '        start, start_ok = await resolve_location(req.start_location)\n'
    )
    back = back.replace(anchor, replacement, 1)
# A neutral fallback title instead of labeling every trip a date.
back = back.replace('f"{anchor_name}雨天約會行程" if indoor_mode else f"{anchor_name}專屬約會行程"',
                    'f"{anchor_name}雨天小旅行" if indoor_mode else f"{anchor_name}小旅行"')
# Keep the user's API and planning logic unchanged otherwise.
save(backend, back)

if manifest.is_file():
    m = manifest.read_text(encoding='utf-8')
    if 'android.permission.ACCESS_FINE_LOCATION' not in m:
        m = m.replace('<manifest xmlns:android="http://schemas.android.com/apk/res/android">',
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '    <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />\n'
            '    <uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />', 1)
        save(manifest, m)
shutil.copy2(shell_input, shell_target)
print('已安裝 baego_app/lib/baego_shell.dart')
print('完成。接著在 baego_app 執行 flutter pub get、flutter analyze，再執行 flutter run -d windows。')
