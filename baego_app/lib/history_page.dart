import 'dart:convert';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

typedef JsonMap = Map<String, dynamic>;
typedef JsonList = List<JsonMap>;

class HistoryStore {
  static const _key = 'baego_browsing_history_v1';
  static const int _maxRecords = 30;

  static Future<JsonList> loadRecords() async {
    final prefs = await SharedPreferences.getInstance();
    final encoded = prefs.getString(_key);
    if (encoded == null) return [];
    final decoded = jsonDecode(encoded);
    if (decoded is! List) return [];
    return decoded
        .whereType()
        .map((e) => JsonMap.from(e))
        .toList();
  }

  static Future<void> addRecord({
    required JsonMap planData,
    required JsonMap condition,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    final records = await loadRecords();
    final JsonMap entry = {
      'history_id': DateTime.now().microsecondsSinceEpoch.toString(),
      'viewed_at': DateTime.now().toIso8601String(),
      'plan_data': planData,
      'condition': condition,
    };
    records.insert(0, entry);
    if (records.length > _maxRecords) {
      records.removeRange(_maxRecords, records.length);
    }
    await prefs.setString(_key, jsonEncode(records));
  }

  static Future<void> removeRecord(String historyId) async {
    final prefs = await SharedPreferences.getInstance();
    final records = await loadRecords();
    records.removeWhere((e) => e['history_id']?.toString() == historyId);
    await prefs.setString(_key, jsonEncode(records));
  }

  static Future<void> clearAll() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_key);
  }
}

class HistoryPage extends StatefulWidget {
  final void Function(JsonMap record) onOpenRecord;

  const HistoryPage({super.key, required this.onOpenRecord});

  @override
  State<HistoryPage> createState() => _HistoryPageState();
}

class _HistoryPageState extends State<HistoryPage> {
  static const Color navyColor = Color(0xFF232C4B);
  static const Color pinkColor = Color(0xFFE67E96);

  JsonList _records = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  Future<void> _refresh() async {
    try {
      final records = await HistoryStore.loadRecords();
      if (mounted) {
        setState(() {
          _records = records;
          _loading = false;
        });
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('讀取瀏覽紀錄失敗：$e')),
      );
    }
  }

  Future<void> _remove(String id) async {
    await HistoryStore.removeRecord(id);
    await _refresh();
  }

  Future<void> _confirmClearAll() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('清空瀏覽紀錄'),
        content: const Text('確定要刪除所有瀏覽過的行程紀錄嗎？'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('取消'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('清空', style: TextStyle(color: Colors.red)),
          ),
        ],
      ),
    );
    if (ok == true) {
      await HistoryStore.clearAll();
      await _refresh();
    }
  }

  String _formatViewedAt(dynamic raw) {
    final dt = DateTime.tryParse(raw?.toString() ?? '');
    if (dt == null) return '';
    String two(int n) => n.toString().padLeft(2, '0');
    return '${dt.month}/${dt.day} ${two(dt.hour)}:${two(dt.minute)}';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('瀏覽紀錄'),
        actions: [
          if (_records.isNotEmpty)
            TextButton(
              onPressed: _confirmClearAll,
              child: const Text('清空', style: TextStyle(color: Colors.white70)),
            ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _records.isEmpty
          ? Center(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 32),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(
                Icons.history_rounded,
                size: 56,
                color: pinkColor.withValues(alpha: 0.6),
              ),
              const SizedBox(height: 12),
              const Text(
                '目前還沒有瀏覽紀錄',
                style: TextStyle(
                  fontSize: 17,
                  fontWeight: FontWeight.bold,
                  color: navyColor,
                ),
              ),
              const SizedBox(height: 6),
              Text(
                '每次規劃完成的約會行程都會自動記錄在這裡，方便隨時回顧。',
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 13,
                  color: Colors.grey.shade600,
                ),
              ),
            ],
          ),
        ),
      )
          : ListView.builder(
        padding: const EdgeInsets.all(16),
        itemCount: _records.length,
        itemBuilder: (context, index) {
          final record = _records[index];
          final JsonMap plan = record['plan_data'] is Map
              ? JsonMap.from(record['plan_data'] as Map)
              : {};
          final JsonMap cond = record['condition'] is Map
              ? JsonMap.from(record['condition'] as Map)
              : {};

          final title = (plan['title'] ?? '約會行程').toString();
          final cost = (plan['estimated_cost'] ?? '').toString();
          final startLoc = (cond['start_location'] ?? '').toString();
          final destLoc = (cond['destination'] ?? '').toString();
          final viewedText = _formatViewedAt(record['viewed_at']);
          final rawStops = plan['stops'];
          final stopNames = rawStops is List
              ? rawStops
              .whereType()
              .map((s) => (s['name'] ?? '').toString())
              .where((s) => s.isNotEmpty)
              .join(' → ')
              : '';

          return Card(
            margin: const EdgeInsets.only(bottom: 12),
            child: InkWell(
              borderRadius: BorderRadius.circular(18),
              onTap: () => widget.onOpenRecord(record),
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            title,
                            style: const TextStyle(
                              fontSize: 16,
                              fontWeight: FontWeight.bold,
                              color: navyColor,
                            ),
                          ),
                        ),
                        IconButton(
                          icon: Icon(
                            Icons.delete_outline,
                            color: Colors.grey.shade500,
                          ),
                          tooltip: '刪除紀錄',
                          onPressed: () => _remove(
                            (record['history_id'] ?? '').toString(),
                          ),
                        ),
                      ],
                    ),
                    Text(
                      '$viewedText ・ $startLoc → $destLoc',
                      style: TextStyle(
                        fontSize: 12,
                        color: Colors.grey.shade600,
                      ),
                    ),
                    if (cost.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      Text(
                        cost,
                        style: const TextStyle(
                          fontSize: 12.5,
                          color: pinkColor,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                    if (stopNames.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      Text(
                        stopNames,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: 12.5,
                          color: Colors.grey.shade800,
                          height: 1.4,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}