import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

const String kTransportApiBase = 'https://baego-6767.onrender.com';

typedef JsonMap = Map<String, dynamic>;
typedef JsonList = List<JsonMap>;

/// BaeGo transit alternatives, backed by actual TDX MaaS responses.
/// No made-up boarding stops or walking durations are displayed.
class TransportPage extends StatefulWidget {

  const TransportPage({
    super.key,
    required this.originName,
    required this.originLat,
    required this.originLon,
    required this.destinationName,
    required this.destinationLat,
    required this.destinationLon,
    this.departureTime,
  });

  final String originName;
  final double originLat;
  final double originLon;
  final String destinationName;
  final double destinationLat;
  final double destinationLon;
  final DateTime? departureTime;

  @override
  State<TransportPage> createState() => _TransportPageState();
}

class _TransportPageState extends State<TransportPage> {
  static const _navy = Color(0xFF232C4B);
  static const _pink = Color(0xFFE67E96);

  String _mode = 'all';
  String? _lastQueriedMode;
  int _selected = 0;
  int _requestId = 0;
  bool _loading = false;
  bool _cached = false;
  String? _error;
  JsonList _routes = [];
  JsonList _bikeOrigin = [];
  JsonList _bikeDestination = [];
  String? _bikeNotice;

  static const _modes = <String, String>{
    'all': '全部公共運輸',
    'bus_mrt': '公車＋捷運',
    'mrt': '捷運／輕軌',
    'bus': '公車',
    'rail': '臺鐵＋捷運',
    'ferry': '渡輪',
    'bike': 'YouBike',
  };

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _requestId++;
    super.dispose();
  }

 


  Future<void> _openGoogleMaps() async {
    // Google Maps website does the actual routing, not BaeGo.
    final uri = Uri.https('www.google.com', '/maps/dir/', {
      'api': '1',
      'origin': '${widget.originLat},${widget.originLon}',
      'destination': '${widget.destinationLat},${widget.destinationLon}',
      'travelmode': _mode == 'bike' ? 'bicycling' : 'transit',
    });
    try {
      final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!ok) throw Exception('無法開啟 Google Maps');
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('開啟 Google Maps 失敗：$e')),
      );
    }
  }

  // TDX 要求台灣時間 yyyy-mm-ddTHH:mm:ss，不含 Z/offset。
  String _tdxTaipeiTime(DateTime value) {
    final local = value.isUtc
        ? value.add(const Duration(hours: 8))
        : value;
    String pad(int n) => n.toString().padLeft(2, '0');
    return '${local.year}-${pad(local.month)}-${pad(local.day)}T'
        '${pad(local.hour)}:${pad(local.minute)}:${pad(local.second)}';
  }

  Future<void> _load() async {
    if (_loading) return;
    final modeToQuery = _mode;
    final request = ++_requestId;
    setState(() {
      _loading = true;
      _error = null;
      _routes = [];
      _bikeOrigin = [];
      _bikeDestination = [];
      _bikeNotice = null;
      _selected = 0;
    });
    try {
      if (modeToQuery == 'bike') {
        Future<JsonMap> getBike(double lat, double lon) async {
          final uri = Uri.parse('$kTransportApiBase/transport/youbike-nearby').replace(
            queryParameters: {
              'lat': '$lat',
              'lon': '$lon',
              'radius_km': '1.5',
              'limit': '5',
            },
          );
          final res = await http.get(uri).timeout(const Duration(seconds: 25));
          final parsed = jsonDecode(utf8.decode(res.bodyBytes));
          if (res.statusCode != 200 || parsed is! Map) {
            throw Exception('YouBike 站點查詢失敗（HTTP ${res.statusCode}）');
          }
          return JsonMap.from(parsed);
        }

        final results = await Future.wait([
          getBike(widget.originLat, widget.originLon),
          getBike(widget.destinationLat, widget.destinationLon),
        ]);
        if (!mounted || request != _requestId) return;
        JsonList stations(JsonMap response) =>
            (response['stations'] as List? ?? [])
                .whereType<Map>()
                .map((x) => JsonMap.from(x))
                .toList();
        setState(() {
          _bikeOrigin = stations(results[0]);
          _bikeDestination = stations(results[1]);
          _bikeNotice =
          '附近站點距離為直線距離，不是實際騎乘距離。'
              '可借車與可還空位僅代表查詢當下，不保證未來日期仍有車。';
          _lastQueriedMode = modeToQuery;
        });
        return;
      }
      final uri = Uri.parse('$kTransportApiBase/transport/routes').replace(
        queryParameters: {
          'origin_lat': '${widget.originLat}',
          'origin_lon': '${widget.originLon}',
          'destination_lat': '${widget.destinationLat}',
          'destination_lon': '${widget.destinationLon}',
          'mode': modeToQuery,
          'top': '5',
          'gc': '0.5',
          if (widget.departureTime != null)
            'depart': _tdxTaipeiTime(widget.departureTime!),
        },
      );
      final response = await http.get(uri).timeout(const Duration(seconds: 55));
      final body = utf8.decode(response.bodyBytes);
      dynamic decoded;
      try {
        decoded = jsonDecode(body);
      } catch (_) {
        throw Exception('後端回傳非 JSON 資料（HTTP ${response.statusCode}）');
      }
      if (response.statusCode != 200) {
        final detail = decoded is Map ? decoded['detail'] : null;
        final message = detail == null ? 'HTTP ${response.statusCode}' : '$detail';
        throw Exception(message);
      }
      if (decoded is! Map) {
    throw Exception('交通 API 回傳格式不正確');
  }
  final rawRoutes = decoded['routes'] is List
      ? decoded['routes'] as List
      : (decoded['data'] is Map && (decoded['data'] as Map)['routes'] is List
          ? (decoded['data'] as Map)['routes'] as List
          : const []);
  final routes = rawRoutes
      .whereType<Map>()
      .map((e) => JsonMap.from(e))
      .toList();
      if (!mounted || request != _requestId) return;
      setState(() {
        _routes = routes;
        _cached = decoded['cached'] == true;
        _lastQueriedMode = modeToQuery;
      });
    } catch (e) {
      if (!mounted || request != _requestId) return;
      setState(() {
        _lastQueriedMode = modeToQuery;
        _error = e.toString().replaceFirst(RegExp(r'^Exception:\s*'), '');
      });
    } finally {
      if (mounted && request == _requestId) {
        setState(() => _loading = false);
      }
    }
  }

  String _minutes(dynamic seconds) {
    if (seconds is! num) return '時間未提供';
    return '約 ${(seconds / 60).ceil()} 分鐘';
  }

  String _clock(dynamic raw) {
    if (raw == null) return '--:--';
    final parsed = DateTime.tryParse(raw.toString());
    if (parsed == null) return raw.toString();
    final local = parsed.toLocal();
    return '${local.hour.toString().padLeft(2, '0')}:${local.minute.toString().padLeft(2, '0')}';
  }

  dynamic _field(Map value, List<String> keys) {
    for (final name in keys) {
      final found = value[name];
      if (found != null && found.toString().trim().isNotEmpty) return found;
    }
    return null;
  }

  String? _readable(dynamic value) {
    if (value == null) return null;
    if (value is String) return value.trim().isEmpty ? null : value.trim();
    if (value is num || value is bool) return value.toString();
    if (value is Map) {
      final nested = _field(value, [
        'Zh_tw', 'ZhTw', 'zh_tw', 'zh-TW', 'name', 'Name',
        'value', 'Value', 'text', 'Text',
      ]);
      if (nested != null && nested != value) return _readable(nested);
    }
    return null;
  }

  /// Supports list sections and indexed/map-of-sections without converting
  /// unrelated metadata to imaginary "交通階段" entries.
  JsonList _sections(dynamic value) {
    if (value is List) {
      return value.whereType<Map>().map((v) => JsonMap.from(v)).toList();
    }
    if (value is Map) {
      for (final key in ['sections', 'Sections', 'steps', 'Steps', 'legs', 'Legs', 'segments', 'Segments']) {
        if (value[key] != null) {
          final nested = _sections(value[key]);
          if (nested.isNotEmpty) return nested;
        }
      }
      // Some services return sections keyed by indexes, e.g. "0", "1".
      if (value.isNotEmpty && value.keys.every((key) => int.tryParse('$key') != null)) {
        final keys = value.keys.toList()..sort((a, b) => int.parse('$a').compareTo(int.parse('$b')));
        return [for (final key in keys) if (value[key] is Map) JsonMap.from(value[key] as Map)];
      }
      // A single section object may be used instead of a list.
      if (_field(value, [
        'type', 'travelSummary', 'transport', 'departure', 'arrival',
        'name', 'title', 'description', 'route_name', 'routeName',
        'RouteName', 'departure_stop', 'DepartureStop',
        'travel_time', 'TravelTime', 'mode', 'Mode',
      ]) != null) {
        return [JsonMap.from(value)];
      }
    }
    return [];
  }

  // TDX MaaS 的 sections 實際結構：
  // type, travelSummary, departure.place, arrival.place, transport, actions。
  // 依照實際回應解析，不再假設 route_name 等欄位在 section 最外層。
  JsonMap _map(dynamic value) =>
      value is Map ? JsonMap.from(value) : {};

  String? _placeName(dynamic endpoint) {
    final node = _map(endpoint);
    return _readable(_map(node['place'])['name']);
  }

  String _duration(dynamic seconds) {
    if (seconds is! num) return '時間未提供';
    final minute = (seconds / 60).ceil();
    return '$minute 分鐘';
  }

  String _distance(dynamic meters) {
    if (meters is! num) return '距離未提供';
    if (meters >= 1000) return '${(meters / 1000).toStringAsFixed(1)} 公里';
    return '${meters.round()} 公尺';
  }

  bool _isWaitOrTransfer(JsonMap section) {
    final transport = _map(section['transport']);
    final mode = (transport['mode'] ?? section['type'] ?? '').toString().toLowerCase();
    if (mode == 'wait' || mode == 'transfer') return true;
    final pedestrian = mode == 'pedestrian' || mode == 'walk' || mode == 'walking';
    if (pedestrian) return false;

    final routeName = _readable(transport['shortName']) ??
        _readable(transport['name']) ??
        _readable(transport['longName']);
    final from = _placeName(section['departure']);
    final to = _placeName(section['arrival']);
    // 沒有路線名稱且起訖站完全相同，代表在同一個站牌候車或站內轉乘
    return routeName == null && from != null && from == to;
  }

  bool _isZeroSection(JsonMap section) {
    final summary = _map(section['travelSummary']);
    final dur = summary['duration'];
    final len = summary['length'];
    final from = _placeName(section['departure']);
    final to = _placeName(section['arrival']);
    final isZeroTime = dur is num && dur <= 0;
    final isZeroDist = len is num && len <= 0;
    // 同地點且時間為 0 或距離為 0，直接隱藏
    if (from != null && from == to && (isZeroTime || isZeroDist)) {
      return true;
    }
    return isZeroTime && isZeroDist;
  }

  String _sectionTitle(JsonMap section) {
    if (_isWaitOrTransfer(section)) {
      return '候車／轉乘';
    }
    final transport = _map(section['transport']);
    final mode = (transport['mode'] ?? section['type'] ?? '').toString().toLowerCase();
    if (mode == 'pedestrian' || mode == 'walk' || mode == 'walking') {
      return '步行';
    }
    final routeName = _readable(transport['shortName']) ??
        _readable(transport['name']) ?? _readable(transport['longName']);
    String vehicle;
    if (mode.contains('bus')) {
      vehicle = '公車';
    } else if (mode.contains('mrt') || mode.contains('metro') || mode.contains('subway')) {
      vehicle = '捷運';
    } else if (mode.contains('rail') || mode.contains('train')) {
      vehicle = '列車';
    } else if (mode.contains('ferry') || mode.contains('boat')) {
      vehicle = '渡輪';
    } else if (mode.contains('light')) {
      vehicle = '輕軌';
    } else {
      vehicle = '大眾運輸';
    }
    return routeName == null ? '搭乘$vehicle' : '搭乘$vehicle｜$routeName';
  }

  String _sectionSubtitle(JsonMap section, int index, int count) {
    final summary = _map(section['travelSummary']);
    final transport = _map(section['transport']);
    final departure = _map(section['departure']);
    final arrival = _map(section['arrival']);
    final mode = (transport['mode'] ?? section['type'] ?? '').toString().toLowerCase();
    final pedestrian = mode == 'pedestrian' || mode == 'walk' || mode == 'walking';
    final from = _placeName(departure) ?? (index == 0 ? widget.originName : '未提供站名');
    final to = _placeName(arrival) ?? (index == count - 1 ? widget.destinationName : '未提供站名');

    final lines = <String>[
      from == to ? '地點：$from' : '$from → $to',
      '${_clock(departure['time'])} → ${_clock(arrival['time'])}',
    ];
    if (summary['duration'] is num) {
      lines.add('${_isWaitOrTransfer(section) ? '預估等待' : '所需時間'}：${_duration(summary['duration'])}');
    }
    if (pedestrian) {
      if (summary['length'] is num) {
        lines.add('步行距離：${_distance(summary['length'])}');
      }
    } else if (!_isWaitOrTransfer(section)) {
      final headsign = _readable(transport['headsign']);
      if (headsign != null) lines.add('往 $headsign 方向');
      final fare = transport['fare'];
      if (fare is num) lines.add('此段票價：NT\$${fare.toString()}');
      final intermediate = transport['intermediateStops'];
      if (intermediate is List && intermediate.isNotEmpty) {
        final names = intermediate
            .map((item) => _placeName(_map(item)['departure']))
            .whereType<Map>()
            .toList();
        if (names.isNotEmpty) {
          lines.add('途經：${names.join('、')}');
        }
      }
    }
    return lines.join('\n');
  }

  /// Color a known Taipei Metro line only; keep other railway services neutral.
  Color? _metroLineColor(JsonMap section) {
    final t = _map(section['transport']);
    final name = [t['name'], t['shortName'], t['longName']]
        .where((x) => x != null).join(' ');
    final mode = (t['mode'] ?? '').toString().toLowerCase();
    final likelyMetro = mode.contains('metro') || mode.contains('mrt') ||
        mode.contains('subway') || mode.contains('rapid') ||
        name.contains('線') && (name.contains('捷運') ||
            name.contains('文湖') || name.contains('板南') ||
            name.contains('淡水信義') || name.contains('中和新蘆') ||
            name.contains('松山新店') || name.contains('環狀'));
    if (!likelyMetro) return null;
    final explicit = (t['route_color'] ?? t['routeColor'] ?? '').toString();
    final hex = explicit.startsWith('#') ? explicit.substring(1) : explicit;
    if (RegExp(r'^[0-9a-fA-F]{6}$').hasMatch(hex)) {
      return Color(int.parse('FF$hex', radix: 16));
    }
    if (name.contains('文湖') || RegExp(r'\bBR\d*\b').hasMatch(name)) {
      return const Color(0xFF9E652E);
    }
    if (name.contains('淡水信義')) return const Color(0xFFCB2C30);
    if (name.contains('松山新店')) return const Color(0xFF007749);
    if (name.contains('中和新蘆')) return const Color(0xFFFFA300);
    if (name.contains('板南')) return const Color(0xFF005EB8);
    if (name.contains('環狀')) return const Color(0xFFFEDB00);
    return null;
  }

  String? _metroCode(JsonMap section) {
    final t = _map(section['transport']);
    final name = [t['name'], t['shortName'], t['longName']].join(' ');
    if (name.contains('文湖')) return 'BR';
    if (name.contains('淡水信義')) return 'R';
    if (name.contains('松山新店')) return 'G';
    if (name.contains('中和新蘆')) return 'O';
    if (name.contains('板南')) return 'BL';
    if (name.contains('環狀')) return 'Y';
    return null;
  }

  Widget _bikeStationGroup(
      String title,
      JsonList stations, {
        required bool forRent,
      }) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: const TextStyle(fontWeight: FontWeight.bold)),
            if (stations.isEmpty)
              const Padding(
                padding: EdgeInsets.only(top: 10),
                child: Text('1.5 公里內沒有可顯示的 YouBike 站點'),
              ),
            ...stations.map((st) {
              final live = st['is_live'] == true;
              final count = st[forRent ? 'bikes_available' : 'docks_available'];
              final availability = live && count is num
                  ? (forRent ? '目前可借 $count 輛' : '目前可還 $count 格')
                  : '沒有即時車位資料';
              final d = st['distance_km_straight'];
              final distance = d is num ? '${(d * 1000).round()} 公尺（直線）' : '';
              return ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.pedal_bike),
                title: Text((st['name'] ?? 'YouBike 站點').toString()),
                subtitle: Text('$distance · $availability'),
              );
            }),
          ],
        ),
      ),
    );
  }

  IconData _sectionIcon(JsonMap section) {
    if (_isWaitOrTransfer(section)) return Icons.schedule_rounded;
    final mode = (_map(section['transport'])['mode'] ?? section['type'] ?? '')
        .toString().toLowerCase();
    if (mode == 'pedestrian' || mode == 'walk' || mode == 'walking') {
      return Icons.directions_walk;
    }
    if (mode.contains('bus')) return Icons.directions_bus;
    if (mode.contains('mrt') || mode.contains('metro') || mode.contains('rail') || mode.contains('train')) {
      return Icons.train;
    }
    if (mode.contains('ferry') || mode.contains('boat')) return Icons.directions_boat;
    return Icons.directions_transit;
  }

  @override
  Widget build(BuildContext context) {
    final pendingMode = _lastQueriedMode != _mode;
    final selectedRoute = _routes.isNotEmpty && !pendingMode && !_loading
        ? _routes[_selected.clamp(0, _routes.length - 1)]
        : null;
    return Scaffold(
      appBar: AppBar(title: const Text('交通路線與轉乘指引')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            color: const Color(0xFFFFF2F4),
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('出發：${widget.originName}'),
                  const SizedBox(height: 8),
                  Text('抵達：${widget.destinationName}'),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          const Text('選擇交通方式', style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: _modes.entries.map((entry) {
              return ChoiceChip(
                label: Text(entry.value),
                selected: _mode == entry.key,
                selectedColor: const Color(0xFFFFDDE4),
                onSelected: _loading ? null : (_) {
                  if (_mode == entry.key) return;
                  // Selecting only updates UI. Deliberate button press queries TDX.
                  setState(() {
                    _mode = entry.key;
                    _routes = [];
                    _error = null;
                    _selected = 0;
                  });
                },
              );
            }).toList(),
          ),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: _loading ? null : _load,
            icon: const Icon(Icons.search),
            label: Text(_loading ? '正在查詢交通方案…' : pendingMode ? '查詢所選交通方式' : '重新查詢'),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: _openGoogleMaps,
            icon: const Icon(Icons.open_in_new),
            label: Text(_mode == 'bike'
                ? '在 Google Maps 查看自行車路線（若支援）'
                : '在 Google Maps 查看大眾運輸路線'),
          ),
          const SizedBox(height: 10),
          if (_loading) const Center(child: CircularProgressIndicator()),
          if (_error != null) ...[
            Text(_mode == 'bike' ? 'YouBike 查詢未完成：$_error' : 'TDX 查詢未完成：$_error', style: const TextStyle(color: Colors.red)),
            const SizedBox(height: 6),
            const Text('可以使用上方 Google Maps 備援，不會影響原本推薦行程。'),
          ],
          if (!_loading && _error == null && pendingMode)
            const Text('已切換交通方式。按「查詢所選交通方式」才會向 TDX 發出請求。'),
          if (!_loading && _error == null && !pendingMode && _mode != 'bike' && _routes.isEmpty)
            const Padding(
              padding: EdgeInsets.all(12),
              child: Text('目前沒有取得符合條件的公共運輸路線。可以切換模式或使用 Google Maps。'),
            ),
          if (!_loading && _error == null && !pendingMode && _mode == 'bike') ...[
            const Text('附近 YouBike 租還站',
                style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            _bikeStationGroup('出發地附近：找可借車站', _bikeOrigin, forRent: true),
            _bikeStationGroup('目的地附近：找可還車站', _bikeDestination, forRent: false),
            if (_bikeNotice != null)
              Text(_bikeNotice!, style: const TextStyle(color: Colors.grey)),
            const SizedBox(height: 8),
            const Text('此功能提供附近站點資訊，尚未計算自行車道路路線與騎乘時間。'),
          ],
          if (selectedRoute != null) ...[
            if (_cached)
              const Padding(
                padding: EdgeInsets.only(bottom: 8),
                child: Text('已使用近期查詢快取', style: TextStyle(color: _navy)),
              ),
            const Text('可選擇的路線', style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            ...List.generate(_routes.length, (index) {
              final route = _routes[index];
              final selected = index == _selected;
              return Card(
                child: ListTile(
                  selected: selected,
                  leading: Icon(
                    selected ? Icons.radio_button_checked : Icons.radio_button_unchecked,
                    color: selected ? _pink : _navy,
                  ),
                  title: Text('方案 ${index + 1}｜${_minutes(route['travel_time'])}'),
                  subtitle: Text(
                    '${_clock(route['start_time'])} → ${_clock(route['end_time'])}'
                        ' · 轉乘 ${route['transfers'] ?? '未提供'} 次',
                  ),
                  onTap: () => setState(() => _selected = index),
                ),
              );
            }),
            const SizedBox(height: 14),
            Text('方案 ${_selected + 1}｜交通指引',
                style: const TextStyle(fontSize: 17, fontWeight: FontWeight.bold)),
            const SizedBox(height: 8),
            Builder(builder: (context) {
              final sections = _sections(selectedRoute['sections'])
                  .where((s) => !_isZeroSection(s))
                  .toList();
              if (sections.isEmpty) {
                return const Card(
                  child: Padding(
                    padding: EdgeInsets.all(16),
                    child: Text('TDX 已提供此方案的摘要，但分段資料格式尚未能辨識。'
                        '請以 Google Maps 查看實際上下車站。'),
                  ),
                );
              }
              final entries = <Widget>[];
              for (var i = 0; i < sections.length; i++) {
                final section = sections[i];
                entries.add(Card(
                  child: ListTile(
                    contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                    leading: CircleAvatar(
                      backgroundColor: _metroLineColor(section) ?? const Color(0xFFFFE3EB),
                      child: _metroCode(section) == null
                          ? Icon(_sectionIcon(section), size: 20, color: _navy)
                          : Text(_metroCode(section)!,
                          style: TextStyle(
                              color: (_metroCode(section) == 'O' ||
                                  _metroCode(section) == 'Y')
                                  ? Colors.black : Colors.white,
                              fontWeight: FontWeight.bold, fontSize: 12)),
                    ),
                    title: Text(_sectionTitle(section)),
                    subtitle: Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Text(_sectionSubtitle(section, i, sections.length)),
                    ),
                  ),
                ));
              }
              return Column(children: entries);
            }),
            const SizedBox(height: 8),
            const Text('資料來源：交通部運輸資料流通服務平臺（TDX）',
                style: TextStyle(fontSize: 12, color: Colors.grey)),
          ],
        ],
      ),
    );
  }
}