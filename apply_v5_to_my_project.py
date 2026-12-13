"""BaeGo safe v5 installer: run from backend root next to main.py.
Refuses unknown main.py versions instead of overwriting work.
"""
from pathlib import Path
from datetime import datetime
import hashlib
import py_compile
import shutil
import sys

ROOT = Path.cwd()
BUNDLE = Path(__file__).resolve().parent
EXPECTED_MAIN_SHA256 = 'c7e7ae8b1cda7c05e86d4a3ef65b40cfc84b8c02c4b1b2d692bc9ed2dbc4dad6'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    current = ROOT / 'main.py'
    expected = BUNDLE / 'main.py'
    utility = BUNDLE / 'baego_features_v5.py'
    if not all(p.is_file() for p in (current, expected, utility)):
        print('安全停止：請在包含 main.py 的後端根目錄執行，並保留更新包的檔案結構。')
        return 1
    if sha(current) != EXPECTED_MAIN_SHA256:
        print('安全停止：你的 main.py 與這次上傳的 main(2).py 內容不同。未修改任何檔案。')
        print('請上傳目前最新的 main.py，以免覆蓋你或組員的新修改。')
        return 2
    for name in ('recommendation_policy.py', 'route_optimizer.py'):
        if not (ROOT / name).is_file():
            print('安全停止：缺少 ' + name)
            return 3
    for source in (expected, utility):
        py_compile.compile(str(source), doraise=True)
    backup_dir = ROOT / ('baego_v5_backup_' + datetime.now().strftime('%Y%m%d_%H%M%S'))
    backup_dir.mkdir()
    shutil.copy2(current, backup_dir / 'main.py')
    old_helper = ROOT / 'baego_features_v5.py'
    if old_helper.exists():
        shutil.copy2(old_helper, backup_dir / 'baego_features_v5.py')
    shutil.copy2(expected, current)
    shutil.copy2(utility, old_helper)
    print('已更新 main.py 和 baego_features_v5.py')
    print('原檔備份：' + str(backup_dir))
    print('接著：python -m py_compile main.py baego_features_v5.py')
    return 0

if __name__ == '__main__':
    sys.exit(main())
