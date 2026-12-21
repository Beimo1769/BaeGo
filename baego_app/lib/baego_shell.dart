import 'baego_discovery_home.dart';
import 'baego_preference_picker.dart';
import 'baego_wishlist.dart';
import 'baego_multi_day_page.dart';
import 'package:material_ui/material_ui.dart';
import 'package:geolocator/geolocator.dart';
import 'favorites_page.dart';
import 'main.dart' show PlanningPage;

const _ink = Color(0xFF24304D);
const _purple = Color(0xFF7867C7);
const _pale = Color(0xFFF4F2FA);
const String kApiBase = 'https://baego-6767.onrender.com';




String resolveImageUrl(String rawUrl) {
  final trimmed = rawUrl.trim();
  if (trimmed.startsWith('https://') || trimmed.startsWith('http://')) {
    return '$kApiBase/image-proxy?url=${Uri.encodeComponent(trimmed)}';
  }
  return trimmed;
}



class BaeGoShell extends StatefulWidget {
  const BaeGoShell({super.key});
  @override
  State<BaeGoShell> createState() => _BaeGoShellState();
}

class _BaeGoShellState extends State<BaeGoShell> {
  int _tab = 0;
  @override
  void initState() { super.initState(); BaeGoWishList.instance.load(); }
  String? _suggestedDestination;
  void _planAt(String place) => setState(() {
    _suggestedDestination = place;
    _tab = 1;
  });

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFFAF9FD),
      body: SafeArea(
        child: IndexedStack(index: _tab, children: [
          BaeGoDiscoveryHome(
            onStartPlanning: () => _planAt(''),
            onPlanDestination: _planAt,
          ),
          _SmartPlannerPage(key: ValueKey(_suggestedDestination ?? ''), initialDestination: _suggestedDestination),
          const _SavedHub(),
        ]),
      ),
      bottomNavigationBar: NavigationBar(
        backgroundColor: Colors.white,
        height: 72,
        indicatorColor: const Color(0xFFEAE5FA),
        selectedIndex: _tab,
        onDestinationSelected: (index) => setState(() => _tab = index),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.home_outlined), selectedIcon: Icon(Icons.home_rounded), label: '首頁'),
          NavigationDestination(icon: Icon(Icons.route_outlined), selectedIcon: Icon(Icons.route_rounded), label: '規劃'),
          NavigationDestination(icon: Icon(Icons.favorite_border_rounded), selectedIcon: Icon(Icons.favorite_rounded), label: '收藏'),
        ],
      ),
    );
  }
}

class _SmartPlannerPage extends StatefulWidget {
  const _SmartPlannerPage({super.key, this.initialDestination});
  final String? initialDestination;
  @override
  State<_SmartPlannerPage> createState() => _SmartPlannerPageState();
}

class _SmartPlannerPageState extends State<_SmartPlannerPage> {
  final _start = TextEditingController(text: '台中車站');
  late final _destination = TextEditingController(text: widget.initialDestination ?? '');
  final _budget = TextEditingController(text: '2000');
  String _transport = '大眾運輸';
  String _destinationMode = 'area';
  final Set<String> _prefs = {'咖啡廳', '室內展覽', '美食', '戶外散步'};
  final Set<String> _selectedWishIds = {};
  String _wishMode = 'prefer';
  bool _rainy = true;
  bool _startInDestination = false;
  bool _multiDay = false;
  bool _locating = false;
  double? _latitude;
  double? _longitude;
  DateTime _depart = DateTime.now().add(const Duration(minutes: 15));
  DateTime _end = DateTime.now().add(const Duration(hours: 6, minutes: 15));

  @override
  void dispose() {
    _start.dispose();
    _destination.dispose();
    _budget.dispose();
    super.dispose();
  }

  void _message(String value) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(value)));
  }

  Future<void> _useMyLocation() async {
    if (_locating) return;
    setState(() => _locating = true);
    try {
      if (!await Geolocator.isLocationServiceEnabled()) {
        _message('定位服務尚未開啟，請到裝置設定開啟，或手動輸入出發地');
        return;
      }
      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }
      if (permission == LocationPermission.denied || permission == LocationPermission.deniedForever) {
        _message('目前沒有定位權限，你仍然可以手動輸入出發地');
        return;
      }
      final position = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 15),
        ),
      );
      if (!mounted) return;
      setState(() {
        _latitude = position.latitude;
        _longitude = position.longitude;
        _start.text = '目前位置 (${position.latitude.toStringAsFixed(4)}, ${position.longitude.toStringAsFixed(4)})';
      });
      _message('已取得目前位置，規劃時會使用實際經緯度');
    } catch (_) {
      _message('無法取得目前位置，請檢查系統定位權限或改為手動輸入');
    } finally {
      if (mounted) setState(() => _locating = false);
    }
  }

  String _when(DateTime d) => '${d.month}/${d.day} ${d.hour.toString().padLeft(2, '0')}:${d.minute.toString().padLeft(2, '0')}';

  Future<void> _pickTime({required bool start}) async {
    final now = DateTime.now();
    final current = start ? _depart : _end;
    final day = await showDatePicker(context: context, initialDate: current.isBefore(now) ? now : current,
      firstDate: DateTime(now.year, now.month, now.day), lastDate: now.add(const Duration(days: 90)));
    if (day == null || !mounted) return;
    final tm = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(current),
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(alwaysUse24HourFormat: true),
        child: child!,
      ),
    );
    if (tm == null || !mounted) return;
    final next = DateTime(day.year, day.month, day.day, tm.hour, tm.minute);
    if (start) {
      if (next.isBefore(DateTime.now())) { _message('出發時間不能早於現在'); return; }
      final diff = _end.difference(_depart);
      setState(() { _depart = next; _end = next.add(diff); });
    } else {
      final diff = next.difference(_depart).inMinutes;
      if (diff < 60 || diff > 7 * 24 * 60) { _message('旅行時間需介於 1 小時至 7 天'); return; }
      setState(() => _end = next);
    }
  }

  Widget _card({required Widget child, Color color = Colors.white}) => Container(
    width: double.infinity, padding: const EdgeInsets.all(18),
    decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(23), border: Border.all(color: const Color(0xFFEBEAF3))),
    child: child,
  );

  String _localStart(String destination) {
    const stations = {
      '台北': '台北車站', '臺北': '台北車站', '新北': '板橋車站',
      '台中': '台中車站', '臺中': '台中車站',
      '台南': '台南車站', '臺南': '台南車站',
      '高雄': '高雄車站', '花蓮': '花蓮車站',
      '宜蘭': '宜蘭車站', '桃園': '桃園車站',
      '新竹': '新竹車站', '彰化': '彰化車站',
      '嘉義': '嘉義車站', '屏東': '屏東車站',
      '台東': '台東車站', '臺東': '台東車站',
    };
    for (final entry in stations.entries) {
      if (destination.contains(entry.key)) return entry.value;
    }
    return destination;
  }

  void _submit() {
    if (_startInDestination && _destination.text.trim().isEmpty) {
      _message('請先輸入要探索的城市或目的地');
      return;
    }
    if (!_startInDestination && _start.text.trim().isEmpty) { _message('請輸入出發地，或使用目前位置'); return; }
    final minutes = _end.difference(_depart).inMinutes;
    if (minutes < 60 || minutes > 7 * 24 * 60) {
      _message('旅行時間需介於 1 小時至 7 天'); return;
    }
    if (_multiDay) {
      if (_depart.isBefore(DateTime.now())) { _message('出發時間已經過去，請重新選擇'); return; }
      final firstDay = DateTime(_depart.year, _depart.month, _depart.day);
      final lastDay = DateTime(_end.year, _end.month, _end.day);
      final days = lastDay.difference(firstDay).inDays + 1;
      if (days < 2 || days > 7) {
        _message('多日模式需跨 2～7 個日曆日'); return;
      }
      if (_destination.text.trim().isEmpty) { _message('多日規劃請先指定目的地城市'); return; }
      Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => BaeGoMultiDayPage(
        startLocation: _start.text.trim(),
        startLat: _latitude, startLon: _longitude,
        destination: _destination.text.trim(), transport: _transport,
        budget: int.tryParse(_budget.text.replaceAll(RegExp(r'[^0-9]'), '')) ?? 2000,
        preferences: _prefs.toList(), rainyIndoorPriority: _rainy,
        preferredPlaceIds: _selectedWishIds.toList(), preferenceMode: _wishMode,
        startAtDestination: _startInDestination,
        departureDateTime: _depart, endDateTime: _end,
      )));
      return;
    }
    if (minutes > 720) { _message('單日模式最多 12 小時，請切換多日旅遊'); return; }
    if (_depart.year != _end.year || _depart.month != _end.month || _depart.day != _end.day) {
      _message('跨日期請選擇「多日旅遊」模式'); return;
    }
    if (_depart.isBefore(DateTime.now())) { _message('出發時間已經過去，請重新選擇'); return; }
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => PlanningPage(
      startLocation: _startInDestination
          ? _localStart(_destination.text.trim()) : _start.text.trim(),
      startLat: _startInDestination ? null : _latitude,
      startLon: _startInDestination ? null : _longitude,
      destination: _destination.text.trim().isEmpty ? '幫我探索' : _destination.text.trim(),
      destinationMode: _destinationMode,
      transport: _transport,
      budget: 'NT\$ ${_budget.text.trim().isEmpty ? '2000' : _budget.text.trim()}',
      duration: '${_end.difference(_depart).inHours} 小時',
      preferences: _prefs.toList(), rainyIndoorPriority: _rainy,
      preferredPlaceIds: _selectedWishIds.toList(),
      preferenceMode: _wishMode,
      startAtDestination: _startInDestination,
      departureDateTime: _depart, endDateTime: _end,
    )));
  }

  @override
  Widget build(BuildContext context) {
    return ListView(padding: const EdgeInsets.fromLTRB(18, 24, 18, 28), children: [
      Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
        const Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('BAEGO / SMART ROUTE', style: TextStyle(fontSize: 11, letterSpacing: 1.6, color: _purple, fontWeight: FontWeight.w700)),
          SizedBox(height: 4), Text('下一站，去哪裡？', style: TextStyle(fontSize: 26, color: _ink, fontWeight: FontWeight.w800)),
        ]),
        const CircleAvatar(backgroundColor: Color(0xFFEAE5FA), child: Icon(Icons.auto_awesome_rounded, color: _purple)),
      ]),
      const SizedBox(height: 20),
      _card(color: _ink, child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          const Icon(Icons.my_location_rounded, color: Color(0xFFB9D7FD)), const SizedBox(width: 10),
          const Expanded(child: Text('從這裡出發', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w700))),
          TextButton.icon(onPressed: _locating ? null : _useMyLocation,
            icon: _locating ? const SizedBox(width: 13, height: 13, child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.gps_fixed, size: 16),
            label: const Text('目前位置'), style: TextButton.styleFrom(foregroundColor: const Color(0xFFB9D7FD))),
        ]),
        TextField(
          controller: _start, style: const TextStyle(color: Colors.white),
          onChanged: (_) { _latitude = null; _longitude = null; },
          decoration: const InputDecoration(hintText: '輸入車站、地標或地址', hintStyle: TextStyle(color: Color(0xFFAAB3CF)),
            enabledBorder: UnderlineInputBorder(borderSide: BorderSide(color: Color(0xFF677395))),
            focusedBorder: UnderlineInputBorder(borderSide: BorderSide(color: Color(0xFFC4B5FD)))),
        ),
        const SizedBox(height: 20),
        const Row(children: [Icon(Icons.flag_rounded, color: Color(0xFFF3B8D3)), SizedBox(width: 10),
          Text('想去的地方', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w700))]),
        TextField(controller: _destination, style: const TextStyle(color: Colors.white),
          decoration: const InputDecoration(hintText: '不指定也可以，讓 BaeGo 幫你探索', hintStyle: TextStyle(color: Color(0xFFAAB3CF)),
            enabledBorder: UnderlineInputBorder(borderSide: BorderSide(color: Color(0xFF677395))),
            focusedBorder: UnderlineInputBorder(borderSide: BorderSide(color: Color(0xFFC4B5FD)))),
        ),
        const SizedBox(height: 12),
        Wrap(spacing: 8, children: [
          ChoiceChip(label: const Text('在目的地附近玩'), selected: _destinationMode == 'area',
            onSelected: (_) => setState(() => _destinationMode = 'area')),
          ChoiceChip(label: const Text('最後抵達目的地'), selected: _destinationMode == 'endpoint',
            onSelected: (_) => setState(() => _destinationMode = 'endpoint')),
        ]),
      ])),
      const SizedBox(height: 12),
      SwitchListTile.adaptive(
        contentPadding: const EdgeInsets.symmetric(horizontal: 4),
        title: const Text('從目的地當地開始玩', style: TextStyle(color: _ink, fontWeight: FontWeight.w700)),
        subtitle: Text(_startInDestination
          ? '將從 ${_localStart(_destination.text.trim().isEmpty ? '目的地' : _destination.text.trim())} 開始安排，不計入跨縣市車程。'
          : '從你填寫的出發地開始；若開啟則改從目的地當地出發。'),
        value: _startInDestination,
        onChanged: (value) {
          if (value && _destination.text.trim().isEmpty) {
            _message('先輸入目的地城市，例如台中'); return;
          }
          setState(() => _startInDestination = value);
        },
      ),
      const SizedBox(height: 22),
      const Text('這趟旅程想怎麼走？', style: TextStyle(color: _ink, fontSize: 17, fontWeight: FontWeight.w800)),
      const SizedBox(height: 10),
      Wrap(spacing: 9, runSpacing: 6, children: [
        for (final item in <(String, IconData)>[
          ('大眾運輸', Icons.train_rounded), ('步行', Icons.directions_walk_rounded),
          ('開車', Icons.directions_car_rounded), ('機車', Icons.two_wheeler_rounded)])
          ChoiceChip(label: Row(mainAxisSize: MainAxisSize.min, children: [Icon(item.$2, size: 17), const SizedBox(width: 6), Text(item.$1)]),
            selected: _transport == item.$1, selectedColor: const Color(0xFFEAE5FA),
            onSelected: (_) => setState(() => _transport = item.$1)),
      ]),
      const SizedBox(height: 20),
      _card(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('時間與預算（24 小時制）', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700, color: _ink)),
        const SizedBox(height: 12),
        const Text('旅行模式', style: TextStyle(fontWeight: FontWeight.w700)),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(
              child: ChoiceChip(
                label: const Center(
                  child: Text('????', maxLines: 1, softWrap: false, overflow: TextOverflow.ellipsis),
                ),
                selected: !_multiDay,
                onSelected: (_) => setState(() => _multiDay = false),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: ChoiceChip(
                label: const Center(
                  child: Text('????', maxLines: 1, softWrap: false, overflow: TextOverflow.ellipsis),
                ),
                selected: _multiDay,
                onSelected: (_) => setState(() => _multiDay = true),
              ),
            ),
          ],
        )=> setState(() => _multiDay = value.first),
        ),
        const SizedBox(height: 6),
        Text(_multiDay
            ? '此處設定整趟出發與回家時間；進入下一頁後，可分別設定每天的景點遊玩時段。'
            : '單日只安排同一天 1～12 小時，跨天請切換多日旅遊。',
          style: const TextStyle(color: Color(0xFF777B8B), fontSize: 12)),
        const SizedBox(height: 12),
        Row(children: [
          Expanded(child: OutlinedButton.icon(onPressed: () => _pickTime(start: true), icon: const Icon(Icons.schedule_rounded), label: Text('出發 ${_when(_depart)}'))),
        ]),
        Row(children: [
          Expanded(child: OutlinedButton.icon(onPressed: () => _pickTime(start: false), icon: const Icon(Icons.event_available_rounded), label: Text('結束 ${_when(_end)}'))),
        ]),
        const SizedBox(height: 8),
        TextField(controller: _budget, keyboardType: TextInputType.number,
          decoration: InputDecoration(prefixIcon: const Icon(Icons.account_balance_wallet_outlined), labelText: '雙人預算 NT\$',
            filled: true, fillColor: _pale, border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: BorderSide.none))),
      ])),
      const SizedBox(height: 22),
      BaeGoWishPicker(
        selected: _selectedWishIds,
        preferenceMode: _wishMode,
        onModeChanged: (m) => setState(() => _wishMode = m),
        onChanged: (v) => setState(() { _selectedWishIds..clear()..addAll(v); }),
      ),
      const SizedBox(height: 20),
      BaeGoPreferencePicker(
        selected: _prefs,
        onChanged: (value) => setState(() {
          _prefs..clear()..addAll(value);
        }),
      ),
      const SizedBox(height: 12),
      SwitchListTile.adaptive(
        contentPadding: EdgeInsets.zero,
        title: const Text('雨天優先室內'),
        subtitle: const Text('讓規劃行程時優先考慮室內地點'),
        value: _rainy,
        onChanged: (value) => setState(() => _rainy = value),
      ),
      const SizedBox(height: 24),
      SizedBox(height: 56, child: FilledButton.icon(onPressed: _submit,
        icon: const Icon(Icons.auto_awesome_rounded), label: const Text('開始規劃旅程', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
        style: FilledButton.styleFrom(backgroundColor: _purple, shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(17))))),
      const SizedBox(height: 18),
    ]);
  }
}


class _SavedHub extends StatefulWidget {
  const _SavedHub();
  @override
  State<_SavedHub> createState() => _SavedHubState();
}

class _SavedHubState extends State<_SavedHub> {
  int tab = 0;
  @override
  Widget build(BuildContext context) => Column(children: [
    const SizedBox(height: 14),
    SegmentedButton<int>(segments: const [
      ButtonSegment(value: 0, label: Text('想去清單')),
      ButtonSegment(value: 1, label: Text('已收藏行程')),
    ], selected: {tab}, onSelectionChanged: (v) => setState(() => tab = v.first)),
    Expanded(child: IndexedStack(index: tab, children: const [
      BaeGoWishListPage(), FavoritesPage(),
    ])),
  ]);
}
