import 'dart:convert';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

class FavoritesStore {
  static const _key = 'baego_favorite_plans_v1';

  static Future<List<Map<String, dynamic>>> loadPlans() async {
    final prefs = await SharedPreferences.getInstance();
    final encoded = prefs.getString(_key);
    if (encoded == null) return [];
    final decoded = jsonDecode(encoded);
    if (decoded is! List) return [];
    return decoded.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList();
  }

  static Future<void> savePlan(Map<String, dynamic> plan) async {
    final prefs = await SharedPreferences.getInstance();
    final plans = await loadPlans();
    final data = Map<String, dynamic>.from(plan);
    data['favorite_id'] = DateTime.now().microsecondsSinceEpoch.toString();
    data['saved_at'] = DateTime.now().toIso8601String();
    plans.insert(0, data);
    final saved = await prefs.setString(_key, jsonEncode(plans));
    if (!saved) throw Exception('無法寫入收藏');
  }

  static Future<void> removePlan(String id) async {
    final prefs = await SharedPreferences.getInstance();
    final plans = await loadPlans();
    plans.removeWhere((element) => element['favorite_id']?.toString() == id);
    if (!await prefs.setString(_key, jsonEncode(plans))) {
      throw Exception('無法刪除收藏');
    }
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

  @override
  void initState() { super.initState(); _refresh(); }

  Future<void> _refresh() async {
    try {
      final plans = await FavoritesStore.loadPlans();
      if (mounted) setState(() { _plans = plans; _loading = false; });
    } catch (e) {
      if (!mounted) return;
      setState(() => _loading = false);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('讀取收藏失敗：$e')));
    }
  }

  Future<void> _remove(String id) async {
    try {
      await FavoritesStore.removePlan(id);
      await _refresh();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('刪除失敗：$e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('我的收藏')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _plans.isEmpty
              ? const Center(child: Text('還沒有收藏行程，先去產生一組吧！'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: _plans.length,
                  itemBuilder: (context, index) {
                    final plan = _plans[index];
                    final rawStops = plan['stops'];
                    final names = rawStops is List
                        ? rawStops.whereType<Map>().map((s) => (s['name'] ?? '').toString()).join(' → ')
                        : '';
                    return Card(
                      child: ListTile(
                        title: Text((plan['title'] ?? '約會行程').toString()),
                        subtitle: Text('${plan['estimated_cost'] ?? '未提供花費'}\n$names'),
                        isThreeLine: true,
                        trailing: IconButton(
                          icon: const Icon(Icons.delete_outline),
                          tooltip: '刪除收藏',
                          onPressed: () => _remove((plan['favorite_id'] ?? '').toString()),
                        ),
                      ),
                    );
                  },
                ),
    );
  }
}
