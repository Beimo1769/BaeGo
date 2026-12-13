import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';
import 'main.dart' show kApiBase, PlanningPage, ResultPage;
import 'favorites_page.dart' show FavoritesStore;

/// 多日規劃：旅程出發/回家時間與每日「遊玩時間」分開。
/// 每日路線呼叫既有 /plan，並排除先前各天用過的地點 ID。
class BaeGoMultiDayPage extends StatefulWidget {
  const BaeGoMultiDayPage({super.key, required this.startLocation,
    required this.destination, required this.transport, required this.budget,
    required this.preferences, required this.rainyIndoorPriority,
    required this.preferredPlaceIds, required this.preferenceMode,
    required this.startAtDestination, required this.departureDateTime,
    required this.endDateTime, this.startLat, this.startLon});

  final String startLocation, destination, transport, preferenceMode;
  final double? startLat, startLon;
  final int budget;
  final List<String> preferences, preferredPlaceIds;
  final bool rainyIndoorPriority, startAtDestination;
  final DateTime departureDateTime, endDateTime;

  @override
  State<BaeGoMultiDayPage> createState() => _BaeGoMultiDayPageState();
}

class _DayConfig {
  _DayConfig(this.date, this.from, this.to);
  final DateTime date;
  TimeOfDay from, to;
  bool travelOnly = false;
  Map<String, dynamic>? data;
  String? message;
  bool isRunning = false;
}

class _BaeGoMultiDayPageState extends State<BaeGoMultiDayPage> {
  final List<_DayConfig> _days = [];
  bool _busy = false;
  bool _saving = false;
  bool _saved = false;
  bool _wantMeals = true;
  bool _firstDayLocal = false;
  bool _avoidRepeats = true;
  int _currentDay = 0;
  final Set<String> _usedIds = {};

  @override
  void initState() {
    super.initState();
    final first = widget.departureDateTime;
    final last = widget.endDateTime;
    final firstDate = DateTime(first.year, first.month, first.day);
    final lastDate = DateTime(last.year, last.month, last.day);
    final count = lastDate.difference(firstDate).inDays + 1;
    if (count < 2 || count > 7) return;
    for (var i = 0; i < count; i++) {
      final date = firstDate.add(Duration(days: i));
      // 使用者設定的是整趟旅行的出發／回家時刻，不是每天的遊玩時刻。
      final from = i == 0 && first.hour >= 9
          ? TimeOfDay(hour: first.hour, minute: first.minute)
          : const TimeOfDay(hour: 9, minute: 0);
      // 回程時間不是最後一天的遊玩截止時刻；跨縣市需留交通餘裕。
      final to = i == count - 1
          ? (!widget.startAtDestination
              ? const TimeOfDay(hour: 12, minute: 0)
              : (last.hour < 18
                  ? TimeOfDay(hour: last.hour, minute: last.minute)
                  : const TimeOfDay(hour: 18, minute: 0)))
          : const TimeOfDay(hour: 18, minute: 0);
      _days.add(_DayConfig(date, from, to));
    }
  }

  DateTime _at(DateTime day, TimeOfDay time) =>
      DateTime(day.year, day.month, day.day, time.hour, time.minute);
  String _clock(TimeOfDay v) => '${v.hour.toString().padLeft(2, '0')}:${v.minute.toString().padLeft(2, '0')}';
  String _date(DateTime d) => '${d.month}/${d.day}';

  String _localOrigin() {
    final city = widget.destination.replaceAll('臺', '台');
    const stations = <String, String>{
      '台北': '台北車站', '新北': '板橋車站', '基隆': '基隆車站',
      '桃園': '桃園車站', '新竹': '新竹車站', '苗栗': '苗栗車站',
      '台中': '台中車站', '彰化': '彰化車站', '南投': '南投轉運站',
      '雲林': '斗六車站', '嘉義': '嘉義車站', '台南': '台南車站',
      '高雄': '高雄車站', '屏東': '屏東車站', '宜蘭': '宜蘭車站',
      '花蓮': '花蓮車站', '台東': '台東車站',
      '澎湖': '馬公市', '金門': '金城鎮', '連江': '南竿鄉', '馬祖': '南竿鄉',
    };
    for (final entry in stations.entries) {
      if (city.contains(entry.key)) return entry.value;
    }
    return widget.destination;
  }

  Future<void> _chooseTime(int index, {required bool isStart}) async {
    if (_busy) return;
    final day = _days[index];
    final picked = await showTimePicker(
      context: context, initialTime: isStart ? day.from : day.to,
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(alwaysUse24HourFormat: true),
        child: child!,
      ),
    );
    if (picked == null || !mounted) return;
    setState(() {
      if (isStart) { day.from = picked; } else { day.to = picked; }
      day.data = null;
      day.message = null;
      _saved = false;
    });
  }

  String? _validate() {
    if (_days.length < 2 || _days.length > 7) return '請選擇跨 2～7 天的旅行日期。';
    if (widget.departureDateTime.isBefore(DateTime.now())) return '整趟旅程出發時間已過，請重新設定。';
    for (var i = 0; i < _days.length; i++) {
      final d = _days[i];
      if (d.travelOnly) continue;
      final start = _at(d.date, d.from);
      final end = _at(d.date, d.to);
      final minutes = end.difference(start).inMinutes;
      if (minutes < 30) return '第 ${i + 1} 天結束時間必須晚於開始時間，且至少 30 分鐘。';
      if (start.isBefore(widget.departureDateTime)) return '第 ${i + 1} 天遊玩時間早於整趟出發時間。';
      if (end.isAfter(widget.endDateTime)) return '第 ${i + 1} 天遊玩時間晚於整趟回程時間。';
    }
    return null;
  }

  Future<Map<String, dynamic>> _request(_DayConfig day, int dayIndex,
      {required bool meals, required int budgetPerDay}) async {
    final isLocal = widget.startAtDestination || dayIndex > 0 || (dayIndex == 0 && _firstDayLocal);
    final start = _at(day.date, day.from);
    final end = _at(day.date, day.to);
    final leftover = widget.preferredPlaceIds.where((id) => !_usedIds.contains(id)).toList();
    final selectedPrefs = <String>{...widget.preferences, if (meals) '美食'};
    final res = await http.post(Uri.parse('$kApiBase/plan'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({
        'start_location': isLocal ? _localOrigin() : widget.startLocation,
        if (!isLocal && widget.startLat != null) 'start_lat': widget.startLat,
        if (!isLocal && widget.startLon != null) 'start_lon': widget.startLon,
        'destination': widget.destination,
        'destination_mode': 'area',
        'start_at_destination': isLocal,
        'transport': widget.transport,
        'budget': 'NT\$ $budgetPerDay',
        'duration': '${end.difference(start).inMinutes ~/ 60} 小時',
        'preferences': selectedPrefs.toList(),
        'rainy_indoor_priority': widget.rainyIndoorPriority,
        'weather_available': false, 'is_rainy': false,
        'preferred_place_ids': leftover,
        'preference_mode': widget.preferenceMode,
        'exclude_ids': _avoidRepeats ? _usedIds.toList() : <String>[],
        'ai_mode': meals ? 'date_flow' : 'balanced',
        'departure_time': start.toIso8601String(),
        'end_time': end.toIso8601String(),
      }),
    ).timeout(const Duration(seconds: 90));
    final body = jsonDecode(utf8.decode(res.bodyBytes));
    if (res.statusCode != 200 || body is! Map) {
      final detail = body is Map ? (body['detail'] ?? '無法規劃') : body;
      throw Exception('HTTP ${res.statusCode}：$detail');
    }
    return Map<String, dynamic>.from(body);
  }

  List<String> _ids(Map<String, dynamic> data) =>
      ((data['stops'] as List?) ?? []).whereType<Map>()
        .map((e) => (e['id'] ?? '').toString())
        .where((s) => s.isNotEmpty).toList();

  bool _hasFood(Map<String, dynamic> data) =>
      ((data['stops'] as List?) ?? []).whereType<Map>().any((e) =>
        e['category'] == 'restaurant');

  Future<void> _planAll() async {
    final error = _validate();
    if (error != null) {
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error)));
      return;
    }
    setState(() {
      _saved = false;
      _busy = true;
      _currentDay = 0;
      _usedIds.clear();
      for (final day in _days) { day.data = null; day.message = null; }
    });
    final activeDays = _days.where((d) => !d.travelOnly).length;
    final budgetPerDay = activeDays == 0 ? 0 : widget.budget ~/ activeDays;
    for (var index = 0; index < _days.length; index++) {
      if (!mounted) return;
      final day = _days[index];
      setState(() => _currentDay = index + 1);
      if (day.travelOnly) {
        setState(() => day.message = '已設定為交通／休息日；未計算車次、住宿與交通費。');
        continue;
      }
      try {
        var plan = await _request(day, index, meals: _wantMeals, budgetPerDay: budgetPerDay);
        // 優先嘗試正餐類別：若第一次沒有餐廳，再做一次一般平衡推薦。
        if (_wantMeals && !_hasFood(plan)) {
          try {
            final alternative = await _request(day, index, meals: false, budgetPerDay: budgetPerDay);
            if (_hasFood(alternative)) plan = alternative;
          } catch (_) { /* 保留第一份可行路線 */ }
        }
        final ids = _ids(plan);
        if (_avoidRepeats && ids.any(_usedIds.contains)) {
          throw Exception('後端返回了已安排過的景點，已拒絕重複路線。請增加當地景點資料或縮小每日站點數。');
        }
        if (_avoidRepeats && ids.toSet().length != ids.length) {
          throw Exception('同一天出現重複景點，已拒絕這筆路線。');
        }
        _usedIds.addAll(ids);
        if (!mounted) return;
        setState(() {
          day.data = plan;
          if (_wantMeals && !_hasFood(plan)) {
            day.message = '這一天沒有排入可確認的餐廳，請另行安排用餐；不把景點假裝成餐廳。';
          }
        });
      } catch (e) {
        if (!mounted) return;
        var msg = '$e'.replaceFirst('Exception: ', '');
        if (index == 0 && !widget.startAtDestination && !_firstDayLocal && msg.contains('長途交通')) {
          msg = '首日跨縣市交通佔用時間，尚無可行的當日景點路線。可將 Day 1 標成交通日，或確認抵達後的實際遊玩時間。$msg';
        }
        setState(() => day.message = msg);
      }
    }
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _saveTrip() async {
    if (_busy || _saving || _saved) return;
    final plannedDays = _days.where((day) => day.data != null).length;
    // Allow saving the full trip as a draft even before any day succeeds.
    final incompleteDays = _days.where((day) => day.data == null && !day.travelOnly).length;
    if (incompleteDays > 0) {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('收藏未完成的多日行程？'),
          content: Text('有 $incompleteDays 天尚未成功規劃；仍可儲存目前已完成的 $plannedDays 天。未完成的日期會保留備註。'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('取消')),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('仍要收藏')),
          ],
        ),
      );
      if (confirmed != true || !mounted) return;
    }
    setState(() => _saving = true);
    try {
      final daily = <Map<String, dynamic>>[];
      final previewStops = <Map<String, dynamic>>[];
      for (var i = 0; i < _days.length; i++) {
        final day = _days[i];
        daily.add({
          'day': i + 1,
          'date': day.date.toIso8601String().substring(0, 10),
          'start_time': _clock(day.from),
          'end_time': _clock(day.to),
          'travel_only': day.travelOnly,
          'message': day.message,
          'plan_data': day.data,
        });
        if (day.data == null) continue;
        final rawStops = day.data!['stops'];
        if (rawStops is! List) continue;
        for (final item in rawStops) {
          if (item is! Map) continue;
          final stop = Map<String, dynamic>.from(item);
          stop['name'] = 'Day ${i + 1} ${_date(day.date)}｜${(stop['name'] ?? '景點').toString()}';
          previewStops.add(stop);
        }
      }
      await FavoritesStore.savePlan({
        'title': '${widget.destination}｜${_date(widget.departureDateTime)}～${_date(widget.endDateTime)} 多日旅程',
        'type': 'multi_day',
        'trip_type': 'multi_day',
        'destination': widget.destination,
        'departure_time': widget.departureDateTime.toIso8601String(),
        'end_time': widget.endDateTime.toIso8601String(),
        'transport': widget.transport,
        'budget': widget.budget,
        'planned_days': plannedDays,
        'is_draft': plannedDays < _days.where((d) => !d.travelOnly).length,
        'total_days': _days.length,
        'estimated_cost': '預算 NT\$ ${widget.budget}（非實際總花費）',
        'stops': previewStops,
        'multi_day_days': daily,
      });
      if (!mounted) return;
      setState(() => _saved = true);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('已將整趟多日行程加入「收藏」清單。')));
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('收藏失敗：$e')));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  void _openDay(_DayConfig d, int index) {
    if (d.data == null) return;
    final local = widget.startAtDestination || index > 0 || (index == 0 && _firstDayLocal);
    final origin = PlanningPage(
      startLocation: local ? _localOrigin() : widget.startLocation,
      startLat: local ? null : widget.startLat,
      startLon: local ? null : widget.startLon,
      destination: widget.destination, destinationMode: 'area',
      startAtDestination: local, transport: widget.transport,
      budget: 'NT\$ ${widget.budget ~/ _days.where((d) => !d.travelOnly).length}',
      duration: '${_at(d.date, d.to).difference(_at(d.date, d.from)).inHours} 小時',
      preferences: widget.preferences, rainyIndoorPriority: widget.rainyIndoorPriority,
      preferredPlaceIds: widget.preferredPlaceIds, preferenceMode: widget.preferenceMode,
      departureDateTime: _at(d.date, d.from), endDateTime: _at(d.date, d.to),
    );
    Navigator.of(context).push(MaterialPageRoute<void>(
      builder: (_) => ResultPage(planData: d.data!, origin: origin)));
  }

  Future<void> _openNightMarketSearch(DateTime date) async {
    // 夜市營業日不固定，僅提供搜尋入口，不冒充已安排進路線。
    final q = Uri.encodeQueryComponent('${widget.destination} 夜市 營業時間 ${date.month}/${date.day}');
    final url = Uri.parse('https://www.google.com/search?q=$q');
    await launchUrl(url, mode: LaunchMode.externalApplication);
  }

  @override
  Widget build(BuildContext context) {
    final success = _days.where((d) => d.data != null).length;
    return Scaffold(
      appBar: AppBar(
        title: const Text('多日旅程規劃'),
        actions: [
          IconButton(
            tooltip: _saving ? '正在收藏...' : (_saved ? '已收藏整趟旅程' : '收藏整趟多日旅程（可儲存草稿）'),
            onPressed: (_busy || _saving || _saved) ? null : _saveTrip,
            icon: _saving
                ? const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : Icon(_saved ? Icons.bookmark_added_rounded : Icons.bookmark_add_outlined),
          ),
          const SizedBox(width: 8),
        ],
      ),
      body: ListView(padding: const EdgeInsets.all(18), children: [
        Text('${widget.destination}｜${_date(widget.departureDateTime)}～${_date(widget.endDateTime)}',
          style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w800)),
        const SizedBox(height: 8),
        Text('整趟出發 ${_clock(TimeOfDay.fromDateTime(widget.departureDateTime))} ／回程 ${_clock(TimeOfDay.fromDateTime(widget.endDateTime))}。下面的時段是每天「實際遊玩時間」，可以逐日修改。'),
        if (!widget.startAtDestination)
          SwitchListTile.adaptive(
            title: const Text('首日抵達後從當地開始規劃'),
            subtitle: const Text('適合先搭車到目的地再遊玩。請把 Day 1 開始時間設為實際抵達後；長途交通仍不包含在路線和預算內。'),
            value: _firstDayLocal,
            onChanged: _busy ? null : (v) => setState(() => _firstDayLocal = v),
          ),
        SwitchListTile.adaptive(title: const Text('跨天不重複景點'),
          subtitle: const Text('若當地資料不足，顯示無法安排，不偷偷重複舊景點。'),
          value: _avoidRepeats, onChanged: _busy ? null : (v) => setState(() => _avoidRepeats = v)),
        SwitchListTile.adaptive(title: const Text('優先安排餐廳／午餐'),
          subtitle: const Text('嘗試納入可行的美食景點；找不到會明確提醒，不虛構餐廳。'),
          value: _wantMeals, onChanged: _busy ? null : (v) => setState(() => _wantMeals = v)),
        const SizedBox(height: 4),
        for (var i = 0; i < _days.length; i++) ...[
          const SizedBox(height: 12),
          Card(child: Padding(padding: const EdgeInsets.all(14), child: Column(
            crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('Day ${i + 1}｜${_date(_days[i].date)}',
                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 18)),
              SwitchListTile.adaptive(contentPadding: EdgeInsets.zero,
                title: const Text('交通／休息日（不安排景點）'), value: _days[i].travelOnly,
                onChanged: _busy ? null : (v) => setState(() {
                  _days[i].travelOnly = v; _days[i].data = null; _days[i].message = null; _saved = false;
                })),
              if (!_days[i].travelOnly) Wrap(spacing: 8, runSpacing: 8, children: [
                OutlinedButton.icon(onPressed: _busy ? null : () => _chooseTime(i, isStart: true),
                  icon: const Icon(Icons.schedule), label: Text('開始 ${_clock(_days[i].from)}')),
                OutlinedButton.icon(onPressed: _busy ? null : () => _chooseTime(i, isStart: false),
                  icon: const Icon(Icons.event_available), label: Text('結束 ${_clock(_days[i].to)}')),
              ]),
              if (_days[i].message != null) ...[
                const SizedBox(height: 6),
                Text(_days[i].message!, style: TextStyle(color: _days[i].data == null
                    ? const Color(0xFFB13E3E) : const Color(0xFF936119))),
              ],
              if (_days[i].data != null) ...[
                const SizedBox(height: 8),
                Text(((_days[i].data!['stops'] as List?) ?? []).map((s) =>
                  s is Map ? '${s['name'] ?? ''}' : '').where((s) => s.isNotEmpty).join(' → ')),
                const SizedBox(height: 8),
                OutlinedButton.icon(onPressed: () => _openDay(_days[i], i),
                  icon: const Icon(Icons.map_outlined), label: const Text('查看當日路線')),
              ],
              if (_days[i].to.hour >= 19 && !_days[i].travelOnly)
                TextButton.icon(onPressed: () => _openNightMarketSearch(_days[i].date),
                  icon: const Icon(Icons.restaurant_outlined),
                  label: const Text('搜尋當地夜市（僅供參考，未納入路線）')),
            ],
          ))),
        ],
        const SizedBox(height: 15),
        if (_busy) ...[
          const LinearProgressIndicator(),
          Text('規劃第 $_currentDay 天；已完成 $success 天。'),
        ] else ...[
          Text('已產生 $success / ${_days.length} 天景點路線。住宿、交通日與未成功的日期不算完成。'),
          const SizedBox(height: 12),
          FilledButton.icon(onPressed: _planAll,
            icon: const Icon(Icons.route), label: const Text('按照各天設定重新產生行程')),
        ],
      ]),
    );
  }
}
