import 'dart:convert';
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Local personal wish list. Uses existing shared_preferences dependency.
/// Keep stable database IDs, not only display names.
class BaeGoWishPlace {
  final String id, name, city, category, address;
  const BaeGoWishPlace({required this.id, required this.name,
    required this.city, required this.category, required this.address});

  factory BaeGoWishPlace.fromJson(Map<String, dynamic> json) => BaeGoWishPlace(
    id: '${json['id'] ?? ''}', name: '${json['name'] ?? ''}',
    city: '${json['city'] ?? ''}', category: '${json['category'] ?? ''}',
    address: '${json['address'] ?? ''}');

  Map<String, dynamic> toJson() => {
    'id': id, 'name': name, 'city': city,
    'category': category, 'address': address,
  };
}

class BaeGoWishList extends ChangeNotifier {
  BaeGoWishList._();
  static final BaeGoWishList instance = BaeGoWishList._();
  static const _key = 'baego_wishlist_places_v1';
  final List<BaeGoWishPlace> _items = [];
  bool _loaded = false;
  bool get loaded => _loaded;
  List<BaeGoWishPlace> get items => List.unmodifiable(_items);
  bool has(String id) => _items.any((item) => item.id == id);

  Future<void> load() async {
    if (_loaded) return;
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_key);
    if (raw != null) {
      try {
        final data = jsonDecode(raw) as List<dynamic>;
        _items
          ..clear()
          ..addAll(data.map((e) => BaeGoWishPlace.fromJson(
            Map<String, dynamic>.from(e as Map))).where((e) => e.id.isNotEmpty));
      } catch (_) {
        // Malformed local data is ignored; don't crash the home screen.
      }
    }
    _loaded = true;
    notifyListeners();
  }

  Future<void> removeMany(Iterable<String> ids) async {
    await load();
    final deleting = ids.toSet();
    _items.removeWhere((item) => deleting.contains(item.id));
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_key,
      jsonEncode(_items.map((item) => item.toJson()).toList()));
  }

  Future<void> clearAll() async {
    await load();
    _items.clear();
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_key, '[]');
  }

  Future<void> toggle(BaeGoWishPlace place) async {
    await load();
    final existing = _items.indexWhere((item) => item.id == place.id);
    if (existing >= 0) {
      _items.removeAt(existing);
    } else {
      _items.add(place);
    }
    notifyListeners();
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_key,
      jsonEncode(_items.map((item) => item.toJson()).toList()));
  }
}

/// Used in the planner. User chooses which saved items to prioritize.
class BaeGoWishPicker extends StatefulWidget {
  const BaeGoWishPicker({super.key, required this.selected,
    required this.onChanged, required this.preferenceMode,
    required this.onModeChanged});
  final Set<String> selected;
  final ValueChanged<Set<String>> onChanged;
  final String preferenceMode;
  final ValueChanged<String> onModeChanged;
  @override
  State<BaeGoWishPicker> createState() => _BaeGoWishPickerState();
}

class _BaeGoWishPickerState extends State<BaeGoWishPicker> {
  bool _deleting = false;
  final Set<String> _toDelete = {};

  Future<void> _deleteSelected({required bool all}) async {
    final items = BaeGoWishList.instance.items;
    final ids = all ? items.map((e) => e.id).toSet() : {..._toDelete};
    if (ids.isEmpty) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(all ? '清空想去清單？' : '刪除所選地點？'),
        content: Text('將永久移除 ${ids.length} 個收藏景點，已儲存的行程不會刪除。'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('取消')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('確認刪除')),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    await BaeGoWishList.instance.removeMany(ids);
    if (!mounted) return;
    widget.onChanged(widget.selected.difference(ids));
    setState(() { _toDelete.clear(); _deleting = false; });
  }
  @override
  void initState() {
    super.initState();
    BaeGoWishList.instance.load();
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: BaeGoWishList.instance,
    builder: (context, _) {
      final items = BaeGoWishList.instance.items;
      return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('把想去清單排進旅程', style: TextStyle(
          fontSize: 19, fontWeight: FontWeight.w800, color: Color(0xFF24304D))),
        const SizedBox(height: 6),
        const Text('先收藏景點，再選擇這趟要優先安排的地方。',
          style: TextStyle(color: Color(0xFF777F90), fontSize: 13)),
        if (items.isNotEmpty) ...[
          const SizedBox(height: 8),
          Wrap(spacing: 8, runSpacing: 8, children: [
            OutlinedButton.icon(
              icon: Icon(_deleting ? Icons.close : Icons.delete_outline),
              label: Text(_deleting ? '取消刪除' : '管理／刪除'),
              onPressed: () => setState(() { _deleting = !_deleting; _toDelete.clear(); }),
            ),
            if (_deleting) ...[
              OutlinedButton(
                onPressed: () => setState(() {
                  _toDelete
                    ..clear()
                    ..addAll(items.map((e) => e.id));
                }),
                child: const Text('全選'),
              ),
              OutlinedButton(
                onPressed: () => setState(_toDelete.clear),
                child: const Text('取消全選'),
              ),
              FilledButton.icon(
                onPressed: _toDelete.isEmpty ? null : () => _deleteSelected(all: false),
                icon: const Icon(Icons.delete_outline),
                label: Text('刪除所選 (${_toDelete.length})'),
              ),
              TextButton(onPressed: () => _deleteSelected(all: true),
                child: const Text('一鍵清空')),
            ],
          ]),
          if (_deleting) const Padding(
            padding: EdgeInsets.only(top: 5),
            child: Text('目前為刪除模式：勾選要刪掉的收藏，不會改變優先安排的勾選。',
              style: TextStyle(fontSize: 12)),
          ),
        ],
        const SizedBox(height: 12),
        if (items.isEmpty)
          const Padding(padding: EdgeInsets.symmetric(vertical: 8),
            child: Text('清單還是空的，到首頁城市探索把喜歡的景點加入清單。')),
        for (final item in items)
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            dense: true,
            title: Text(item.name),
            subtitle: Text('${item.city} · ${item.category}'),
            value: _deleting ? _toDelete.contains(item.id) : widget.selected.contains(item.id),
            onChanged: (checked) {
              if (_deleting) {
                setState(() { if (checked == true) { _toDelete.add(item.id); } else { _toDelete.remove(item.id); } });
                return;
              }
              final next = {...widget.selected};
              if (checked == true) { next.add(item.id); } else { next.remove(item.id); }
              widget.onChanged(next);
            },
          ),
        if (items.isNotEmpty && !_deleting) ...[
          const SizedBox(height: 10),
          SegmentedButton<String>(segments: const [
            ButtonSegment(value: 'prefer', label: Text('優先安排')),
            ButtonSegment(value: 'must', label: Text('盡量全部安排')),
          ], selected: {widget.preferenceMode},
            onSelectionChanged: (values) => widget.onModeChanged(values.first)),
          const SizedBox(height: 5),
          Text(widget.preferenceMode == 'must'
            ? '系統會盡量安排已勾選地點；不符合時間與交通限制時會說明原因。'
            : '先考慮已勾選地點，再搭配其他順路景點。',
            style: const TextStyle(fontSize: 12, color: Color(0xFF777F90))),
        ],
      ]);
    },
  );
}

class BaeGoWishListPage extends StatelessWidget {
  const BaeGoWishListPage({super.key});
  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: BaeGoWishList.instance,
    builder: (context, _) => ListView(
      padding: const EdgeInsets.all(20), children: [
        const Text('我的想去清單', style: TextStyle(fontSize: 24,
          fontWeight: FontWeight.w800)),
        const SizedBox(height: 6),
        const Text('在首頁探索景點時加入這裡，規劃頁就能優先安排。'),
        const SizedBox(height: 20),
        if (BaeGoWishList.instance.items.isEmpty)
          const Text('目前還沒有收藏的景點。'),
        for (final item in BaeGoWishList.instance.items)
          Card(child: ListTile(
            title: Text(item.name),
            subtitle: Text('${item.city} · ${item.address}'),
            trailing: IconButton(
              tooltip: '從想去清單移除', icon: const Icon(Icons.favorite),
              onPressed: () => BaeGoWishList.instance.toggle(item)),
          )),
      ]),
  );
}
