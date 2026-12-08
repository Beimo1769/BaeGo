import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

const Color _navy = Color(0xFF232C4B);
const Color _pink = Color(0xFFE67E96);
const Color _pageBg = Color(0xFFFAF9FB);
const Color _border = Color(0xFFEAE7EE);

// ==========================================
// 資料定義
// ==========================================

/// 活動類型。key 必須與後端 FastAPI 的 category 一致。
class ActivityType {
  final String key;
  final String label; // 設定頁顯示
  final String shortLabel; // 互動示意用
  final IconData icon;

  const ActivityType(this.key, this.label, this.shortLabel, this.icon);
}

const List<ActivityType> kActivityTypes = [
  ActivityType('cafe', '咖啡廳', '咖啡廳', Icons.local_cafe_outlined),
  ActivityType('museum', '展覽／博物館', '展覽', Icons.museum_outlined),
  ActivityType('restaurant', '美食／餐廳', '晚餐', Icons.restaurant_outlined),
  ActivityType('park', '公園／戶外散步', '公園散步', Icons.park_outlined),
  ActivityType('shopping', '逛街購物', '逛街', Icons.shopping_bag_outlined),
];

/// AI 推薦模式。key 必須與後端 AI_MODES 一致。
class AiModeOption {
  final String key;
  final String title;
  final String description;
  final IconData icon;

  const AiModeOption(this.key, this.title, this.description, this.icon);
}

const List<AiModeOption> kAiModes = [
  AiModeOption(
    'date_flow',
    '約會節奏',
    '咖啡廳 → 展覽 → 晚餐，依約會的自然節奏安排，兼顧花費與路線',
    Icons.favorite_border_rounded,
  ),
  AiModeOption(
    'balanced',
    '平衡推薦',
    '不限順序，花費與路線順暢程度各取平衡',
    Icons.tune_rounded,
  ),
  AiModeOption(
    'budget',
    '省錢優先',
    '盡量挑低花費或免費的地點，在預算內越省越好',
    Icons.savings_outlined,
  ),
  AiModeOption(
    'route',
    '順路優先',
    '地點集中、少繞路，交通時間盡量短',
    Icons.alt_route_rounded,
  ),
  AiModeOption(
    'variety',
    '多元體驗',
    '每一站的類型都盡量不同，每次都有新鮮感',
    Icons.auto_awesome_outlined,
  ),
];

// ==========================================
// 設定的儲存與傳給 FastAPI
// ==========================================
class RecommendationSettings {
  static const String _modeKey = 'settings_ai_mode';
  static const String _excludedKey = 'settings_excluded_categories';
  static const String defaultMode = 'date_flow';

  /// 至少要保留幾種活動類型，否則排不出多元的行程。
  static const int minAllowedTypes = 2;

  final String aiMode;
  final Set<String> excludedCategories;

  const RecommendationSettings({
    this.aiMode = defaultMode,
    this.excludedCategories = const <String>{},
  });

  static Future<RecommendationSettings> load() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final mode = prefs.getString(_modeKey);
      final saved = prefs.getStringList(_excludedKey) ?? const <String>[];
      final validKeys = kActivityTypes.map((t) => t.key).toSet();
      return RecommendationSettings(
        aiMode: kAiModes.any((m) => m.key == mode) ? mode! : defaultMode,
        excludedCategories: saved.where(validKeys.contains).toSet(),
      );
    } catch (_) {
      return const RecommendationSettings();
    }
  }

  Future<void> save() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_modeKey, aiMode);
    await prefs.setStringList(_excludedKey, excludedCategories.toList()..sort());
  }

  /// 規劃行程（POST /plan）時併入請求內容。
  Map<String, dynamic> toRequestJson() => {
    'ai_mode': aiMode,
    'excluded_categories': excludedCategories.toList()..sort(),
  };
}

// ==========================================
// 設定頁
// ==========================================
class SettingsPage extends StatefulWidget {
  const SettingsPage({super.key});

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  bool _loading = true;
  String _mode = RecommendationSettings.defaultMode;
  Set<String> _excluded = <String>{};

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final s = await RecommendationSettings.load();
    if (!mounted) return;
    setState(() {
      _mode = s.aiMode;
      _excluded = {...s.excludedCategories};
      _loading = false;
    });
  }

  Future<void> _save() async {
    try {
      await RecommendationSettings(
        aiMode: _mode,
        excludedCategories: _excluded,
      ).save();
    } catch (_) {
      _showMessage('設定儲存失敗，請稍後再試');
    }
  }

  void _showMessage(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _selectMode(String key) async {
    if (key == _mode) return;
    setState(() => _mode = key);
    await _save();
  }

  Future<void> _toggleExcluded(String key) async {
    final next = {..._excluded};
    if (next.contains(key)) {
      next.remove(key);
    } else {
      final remaining = kActivityTypes.length - next.length;
      if (remaining <= RecommendationSettings.minAllowedTypes) {
        _showMessage('至少要保留 ${RecommendationSettings.minAllowedTypes} 種活動類型，才能排出多元的行程');
        return;
      }
      next.add(key);
    }
    setState(() => _excluded = next);
    await _save();
  }

  Future<void> _clearExcluded() async {
    setState(() => _excluded = <String>{});
    await _save();
  }

  // 互動示意：依目前的模式與排除設定，預覽行程的大致走向
  List<String> _flowPreview() {
    bool ok(String k) => !_excluded.contains(k);
    const middles = [
      ['museum', '展覽'],
      ['shopping', '逛街'],
      ['park', '公園散步'],
    ];
    final allowedMiddles = [
      for (final m in middles)
        if (ok(m[0])) m[1],
    ];
    final seq = <String>[
      if (ok('cafe')) '咖啡廳',
      if (allowedMiddles.isNotEmpty) allowedMiddles.first,
      if (ok('restaurant')) '晚餐',
    ];
    if (seq.length < 2 && allowedMiddles.length > 1) {
      seq.add(allowedMiddles[1]);
    }
    return seq;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: _pageBg,
      appBar: AppBar(
        title: const Text('設定'),
        backgroundColor: _navy,
        foregroundColor: Colors.white,
        centerTitle: true,
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: _pink))
          : ListView(
        padding: const EdgeInsets.fromLTRB(18, 20, 18, 32),
        children: [
          _sectionTitle('AI 推薦模式', '決定 AI 如何替你取捨與安排行程'),
          for (final mode in kAiModes) _modeCard(mode),
          const SizedBox(height: 4),
          _previewCard(),
          const SizedBox(height: 26),
          _sectionTitle('排除不喜歡的活動', '被排除的類型不會出現在任何推薦行程中'),
          _excludeCard(),
          const SizedBox(height: 20),
          const Center(
            child: Text(
              '設定會在下次規劃行程時，隨請求傳給後端',
              style: TextStyle(color: Colors.black38, fontSize: 12),
            ),
          ),
        ],
      ),
    );
  }

  Widget _sectionTitle(String title, String subtitle) {
    return Padding(
      padding: const EdgeInsets.only(left: 4, bottom: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: const TextStyle(color: _navy, fontSize: 16, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 3),
          Text(subtitle, style: const TextStyle(color: Colors.black54, fontSize: 12)),
        ],
      ),
    );
  }

  Widget _modeCard(AiModeOption mode) {
    final selected = mode.key == _mode;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: () => _selectMode(mode.key),
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: selected ? const Color(0xFFFFF7F9) : Colors.white,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: selected ? _pink : _border, width: selected ? 2 : 1),
          ),
          child: Row(
            children: [
              Container(
                width: 40,
                height: 40,
                decoration: BoxDecoration(
                  color: const Color(0xFFFFF0F3),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Icon(mode.icon, color: _pink, size: 22),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      mode.title,
                      style: const TextStyle(
                        color: _navy,
                        fontSize: 14.5,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 3),
                    Text(
                      mode.description,
                      style: const TextStyle(color: Colors.black54, fontSize: 12, height: 1.35),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Icon(
                selected ? Icons.check_circle_rounded : Icons.radio_button_unchecked_rounded,
                color: selected ? _pink : Colors.black26,
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _previewCard() {
    final mode = kAiModes.firstWhere((m) => m.key == _mode, orElse: () => kAiModes.first);
    final excludedLabels = [
      for (final t in kActivityTypes)
        if (_excluded.contains(t.key)) t.label,
    ];

    final Widget body;
    if (_mode == 'date_flow') {
      final seq = _flowPreview();
      body = Wrap(
        spacing: 6,
        runSpacing: 6,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          for (int i = 0; i < seq.length; i++) ...[
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(color: _pink),
              ),
              child: Text(
                seq[i],
                style: const TextStyle(color: _navy, fontSize: 13, fontWeight: FontWeight.w600),
              ),
            ),
            if (i != seq.length - 1)
              const Icon(Icons.arrow_forward_rounded, size: 16, color: _pink),
          ],
        ],
      );
    } else {
      body = Text(
        mode.description,
        style: const TextStyle(color: _navy, fontSize: 13, height: 1.4),
      );
    }

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          colors: [Color(0xFFFFE1E9), Color(0xFFFFF4EF)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        borderRadius: BorderRadius.circular(18),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.auto_awesome_rounded, size: 16, color: _pink),
              const SizedBox(width: 6),
              Text(
                '互動示意・${mode.title}',
                style: const TextStyle(color: _navy, fontSize: 13, fontWeight: FontWeight.bold),
              ),
            ],
          ),
          const SizedBox(height: 10),
          body,
          if (excludedLabels.isNotEmpty) ...[
            const SizedBox(height: 10),
            Text(
              '已排除：${excludedLabels.join('、')}',
              style: const TextStyle(color: Colors.black54, fontSize: 12),
            ),
          ],
          const SizedBox(height: 8),
          const Text(
            '實際行程仍會依你的預算、時間、目的地與營業狀況調整。',
            style: TextStyle(color: Colors.black45, fontSize: 11),
          ),
        ],
      ),
    );
  }

  Widget _excludeCard() {
    final remaining = kActivityTypes.length - _excluded.length;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: _border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            '點選不想出現的活動類型',
            style: TextStyle(color: _navy, fontSize: 13, fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 4),
          const Text(
            '例如你喜歡咖啡廳，但不喜歡戶外散步，就可以直接排除公園。',
            style: TextStyle(color: Colors.black54, fontSize: 12, height: 1.35),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [for (final t in kActivityTypes) _excludeChip(t)],
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              Expanded(
                child: Text(
                  '目前保留 $remaining 種活動類型',
                  style: const TextStyle(color: Colors.black45, fontSize: 12),
                ),
              ),
              if (_excluded.isNotEmpty)
                GestureDetector(
                  onTap: _clearExcluded,
                  child: const Padding(
                    padding: EdgeInsets.symmetric(horizontal: 4, vertical: 4),
                    child: Text(
                      '全部恢復',
                      style: TextStyle(color: _pink, fontSize: 12, fontWeight: FontWeight.w600),
                    ),
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _excludeChip(ActivityType type) {
    final excluded = _excluded.contains(type.key);
    return GestureDetector(
      onTap: () => _toggleExcluded(type.key),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
        decoration: BoxDecoration(
          color: excluded ? const Color(0xFFF3F1F5) : Colors.white,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(
            color: excluded ? const Color(0xFFE57373) : const Color(0xFFE2DEE5),
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              excluded ? Icons.block_rounded : type.icon,
              size: 17,
              color: excluded ? const Color(0xFFE57373) : _pink,
            ),
            const SizedBox(width: 6),
            Text(
              type.label,
              style: TextStyle(
                fontSize: 13,
                color: excluded ? Colors.black45 : _navy,
                decoration: excluded ? TextDecoration.lineThrough : TextDecoration.none,
                fontWeight: excluded ? FontWeight.normal : FontWeight.w600,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
