import 'dart:convert';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

/// Uses the original key. Old single-day favorites remain intact.
class FavoritesStore {
  static const _key = 'baego_favorite_plans_v1';
  static final ValueNotifier<int> changes = ValueNotifier<int>(0);

  static Future<List<Map<String, dynamic>>> loadPlans() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_key);
    if (raw == null || raw.isEmpty) return [];
    final data = jsonDecode(raw);
    if (data is! List) return [];
    return data.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList();
  }

  static Future<void> savePlan(Map<String, dynamic> plan) async {
    final prefs = await SharedPreferences.getInstance();
    final plans = await loadPlans();
    final copy = Map<String, dynamic>.from(plan);
    copy['favorite_id'] = DateTime.now().microsecondsSinceEpoch.toString();
    copy['saved_at'] = DateTime.now().toIso8601String();
    plans.insert(0, copy);
    if (!await prefs.setString(_key, jsonEncode(plans))) {
      throw Exception('寫入收藏失敗');
    }
    changes.value++;
  }

  static Future<void> removePlan(String id) async {
    final prefs = await SharedPreferences.getInstance();
    final plans = await loadPlans();
    plans.removeWhere((plan) => plan['favorite_id']?.toString() == id);
    if (!await prefs.setString(_key, jsonEncode(plans))) {
      throw Exception('刪除收藏失敗');
    }
    changes.value++;
  }
}

class FavoritesPage extends StatefulWidget {
  const FavoritesPage({super.key});
  @override
  State<FavoritesPage> createState() => _FavoritesPageState();
}

class _FavoritesPageState extends State<FavoritesPage> {
  List<Map<String, dynamic>> _plans = [];
  bool _loading = true;
  int _tab = 0;

  @override
  void initState() {
    super.initState();
    FavoritesStore.changes.addListener(_refresh);
    _refresh();
  }

  @override
  void dispose() {
    FavoritesStore.changes.removeListener(_refresh);
    super.dispose();
  }

  Future<void> _refresh() async {
    try {
      final plans = await FavoritesStore.loadPlans();
      if (mounted) setState(() { _plans = plans; _loading = false; });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('讀取收藏失敗：$e')),
      );
    }
  }

  bool _isMulti(Map<String, dynamic> plan) =>
      plan['type'] == 'multi_day' ||
      plan['trip_type'] == 'multi_day' ||
      plan['multi_day_days'] is List;

  String _text(dynamic value, [String fallback = '']) =>
      value == null ? fallback : value.toString();

  Future<void> _delete(Map<String, dynamic> plan) async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('刪除收藏行程？'),
        content: Text('確定要刪除「${_text(plan['title'], '收藏行程')}」嗎？'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false),
            child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(context, true),
            child: const Text('刪除')),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    try {
      await FavoritesStore.removePlan(_text(plan['favorite_id']));
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('刪除失敗：$e')));
      }
    }
  }

  String _stopsText(Map<String, dynamic> plan) {
    final stops = plan['stops'];
    if (stops is! List) return '';
    return stops.whereType<Map>()
      .map((s) => _text(s['name']))
      .where((s) => s.isNotEmpty)
      .take(5).join(' → ');
  }

  @override
  Widget build(BuildContext context) {
    final single = _plans.where((p) => !_isMulti(p)).toList();
    final multi = _plans.where(_isMulti).toList();
    final shown = _tab == 0 ? single : multi;
    return Column(children: [
      const SizedBox(height: 12),
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: 14),
        child: SegmentedButton<int>(
          segments: [
            ButtonSegment(value: 0, label: Text('單日行程 (${single.length})')),
            ButtonSegment(value: 1, label: Text('多日行程 (${multi.length})')),
          ],
          selected: {_tab},
          onSelectionChanged: (values) => setState(() => _tab = values.first),
        ),
      ),
      const SizedBox(height: 8),
      Expanded(child: _loading
        ? const Center(child: CircularProgressIndicator())
        : RefreshIndicator(
          onRefresh: _refresh,
          child: shown.isEmpty
            ? ListView(children: [
                const SizedBox(height: 95),
                Center(child: Text(_tab == 0
                  ? '目前還沒有收藏單日行程。'
                  : '目前還沒有收藏多日行程。\n請回規劃頁點「收藏整趟多日行程」。',
                  textAlign: TextAlign.center)),
              ])
            : ListView.builder(
              padding: const EdgeInsets.all(14),
              itemCount: shown.length,
              itemBuilder: (context, i) {
                final p = shown[i];
                final isMulti = _isMulti(p);
                final subtitle = isMulti
                  ? '${_text(p['destination'])} · ${_text(p['planned_days'], '0')} / ${_text(p['total_days'], '?')} 天已規劃'
                  : '${_text(p['estimated_cost'], '費用未提供')}\n${_stopsText(p)}';
                return Card(child: ListTile(
                  contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                  leading: Icon(isMulti ? Icons.calendar_month_rounded : Icons.route_rounded),
                  title: Text(_text(p['title'], isMulti ? '多日旅程' : '單日行程'),
                    style: const TextStyle(fontWeight: FontWeight.w700)),
                  subtitle: Text(subtitle, maxLines: 3, overflow: TextOverflow.ellipsis),
                  isThreeLine: !isMulti,
                  onTap: () => Navigator.push(context, MaterialPageRoute<void>(
                    builder: (_) => SavedTripDetailsPage(plan: p))),
                  trailing: IconButton(
                    tooltip: '刪除這份收藏',
                    icon: const Icon(Icons.delete_outline),
                    onPressed: () => _delete(p),
                  ),
                ));
              },
            ),
        ),
      ),
    ]);
  }
}

/// Saved plan viewer does not call /plan or regenerate a saved itinerary.
class SavedTripDetailsPage extends StatelessWidget {
  const SavedTripDetailsPage({super.key, required this.plan});
  final Map<String, dynamic> plan;

  String _str(dynamic value, [String fallback = '']) =>
      value == null ? fallback : value.toString();

  Future<void> _search(String name) async {
    final uri = Uri.https('www.google.com', '/maps/search/',
      {'api': '1', 'query': name});
    await launchUrl(uri, mode: LaunchMode.externalApplication);
  }

  Widget _stopList(dynamic raw) {
    if (raw is! List || raw.isEmpty) {
      return const Padding(padding: EdgeInsets.only(top: 8),
        child: Text('這天沒有儲存景點。'));
    }
    return Column(children: raw.whereType<Map>().map((s) {
      final name = _str(s['name'], '未命名景點');
      final arrival = _str(s['arrival_time']);
      final depart = _str(s['leave_time']);
      return ListTile(
        dense: true,
        leading: const Icon(Icons.place_outlined),
        title: Text(name),
        subtitle: Text([if (arrival.isNotEmpty) '抵達 $arrival',
          if (depart.isNotEmpty) '離開 $depart'].join(' · ')),
        trailing: IconButton(
          tooltip: '查看 Google Maps', icon: const Icon(Icons.map_outlined),
          onPressed: () => _search(name),
        ),
      );
    }).toList());
  }

  @override
  Widget build(BuildContext context) {
    final isMulti = plan['type'] == 'multi_day' ||
      plan['trip_type'] == 'multi_day' || plan['multi_day_days'] is List;
    final days = plan['multi_day_days'];
    return Scaffold(
      appBar: AppBar(title: Text(isMulti ? '已收藏的多日行程' : '已收藏的單日行程')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Text(_str(plan['title'], '收藏行程'),
          style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w700)),
        const SizedBox(height: 10),
        if (isMulti) ...[
          Text('目的地：${_str(plan['destination'])}'),
          Text('已規劃 ${_str(plan['planned_days'], '0')} / ${_str(plan['total_days'], '?')} 天'),
          const SizedBox(height: 12),
          if (days is List)
            for (final d in days.whereType<Map>())
              Card(child: ExpansionTile(
                initiallyExpanded: true,
                title: Text('Day ${_str(d['day'])} · ${_str(d['date'])}'),
                subtitle: Text(d['travel_only'] == true
                  ? '交通／休息日'
                  : '${_str(d['start_time'])}～${_str(d['end_time'])}'),
                children: [
                  if (_str(d['message']).isNotEmpty)
                    Padding(padding: const EdgeInsets.all(12),
                      child: Text(_str(d['message']))),
                  _stopList(d['plan_data'] is Map
                    ? (d['plan_data'] as Map)['stops'] : null),
                ],
              )),
        ] else ...[
          Text(_str(plan['estimated_cost'], '')), const SizedBox(height: 10),
          _stopList(plan['stops']),
        ],
      ]),
    );
  }
}
