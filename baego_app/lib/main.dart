import 'baego_shell.dart';
import 'dart:convert';
import 'package:url_launcher/url_launcher.dart';
import 'package:material_ui/material_ui.dart';
import 'package:http/http.dart' as http;
import 'route_map_page.dart';
import 'transport_page.dart';
import 'favorites_page.dart';
import 'google_links.dart';
import 'history_page.dart';
// Windows / Chrome 連本機；Android 官方模擬器使用 10.0.2.2。
// 實體手機須使用同網路電腦 IP，並設定後端可被區網連線。
const String kApiBase = 'https://baego-6767.onrender.com';



void main() {
  runApp(const BaeGoApp());
}

class _OptionItem {
  final String label;
  final IconData icon;

  const _OptionItem(this.label, this.icon);
}

class BaeGoApp extends StatelessWidget {
  const BaeGoApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'BaeGo 陪走',
      debugShowCheckedModeBanner: false,
      localizationsDelegates: GlobalMaterialLocalizations.delegates,
      supportedLocales: const [
        Locale('zh', 'TW'),
        Locale('en'),
      ],
      theme: ThemeData(
        scaffoldBackgroundColor: const Color(0xFFFAF9FB),
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFFE67E96),
          primary: const Color(0xFF232C4B),
        ),
        useMaterial3: true,
        appBarTheme: const AppBarTheme(
          backgroundColor: Color(0xFF232C4B),
          foregroundColor: Colors.white,
          centerTitle: true,
        ),
        cardTheme: CardThemeData(
          color: Colors.white,
          elevation: 0,
          margin: const EdgeInsets.symmetric(vertical: 4),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(18),
            side: const BorderSide(color: Color(0xFFEAE7EE)),
          ),
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: const Color(0xFFE67E96),
            foregroundColor: Colors.white,
            padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 16),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
          ),
        ),
      ),
      home: const BaeGoShell(),
    );
  }
}

// ==========================================
// 第一頁：條件設定
// ==========================================
class BaeGoHomePage extends StatefulWidget {
  const BaeGoHomePage({super.key});

  @override
  State<BaeGoHomePage> createState() => _BaeGoHomePageState();
}

class _BaeGoHomePageState extends State<BaeGoHomePage> {
  static const Color navyColor = Color(0xFF232C4B);
  static const Color pinkColor = Color(0xFFE67E96);
  static const Color fieldBgColor = Color(0xFFF3F4F6);

  final TextEditingController _startController = TextEditingController(text: '台北車站');
  final TextEditingController _destController = TextEditingController(text: '幫我探索');
  final TextEditingController _budgetController = TextEditingController(text: '2000');

  String _selectedTransport = '開車';
  final Set<String> _selectedPreferences = {'咖啡廳'};
  bool _rainyIndoorPriority = true;
  int _currentNavIndex = 0;
  // 使用者選擇的預計出發時間（本機台灣時區）。
  DateTime _departureDateTime = DateTime.now().add(const Duration(minutes: 10));
  DateTime _endDateTime = DateTime.now().add(const Duration(hours: 6, minutes: 10));

  static String _formatDeparture(DateTime value) {
    String two(int n) => n.toString().padLeft(2, '0');
    return '${value.year}/${two(value.month)}/${two(value.day)} '
        '${two(value.hour)}:${two(value.minute)}';
  }

  Future<void> _pickDepartureDateTime() async {
    final now = DateTime.now();
    final current = _departureDateTime.isBefore(now)
        ? now.add(const Duration(minutes: 10))
        : _departureDateTime;
    final pickedDate = await showDatePicker(
      context: context,
      initialDate: current,
      firstDate: DateTime(now.year, now.month, now.day),
      lastDate: DateTime(now.year, now.month, now.day + 90),
    );
    if (pickedDate == null || !mounted) return;

    final pickedTime = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(current),
    );
    if (pickedTime == null || !mounted) return;

    final selected = DateTime(
      pickedDate.year,
      pickedDate.month,
      pickedDate.day,
      pickedTime.hour,
      pickedTime.minute,
    );
    if (selected.isBefore(DateTime.now())) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('出發日期與時間不能早於現在，請重新選擇')),
      );
      return;
    }
    final oldDuration = _endDateTime.difference(_departureDateTime);
    setState(() {
      _departureDateTime = selected;
      _endDateTime = selected.add(oldDuration);
    });
  }

  Future<void> _pickEndDateTime() async {
    final current = _endDateTime.isAfter(_departureDateTime)
        ? _endDateTime
        : _departureDateTime.add(const Duration(hours: 3));
    final pickedDate = await showDatePicker(
      context: context,
      initialDate: current,
      firstDate: DateTime(_departureDateTime.year, _departureDateTime.month, _departureDateTime.day),
      lastDate: _departureDateTime.add(const Duration(days: 1)),
    );
    if (pickedDate == null || !mounted) return;
    final pickedTime = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(current),
    );
    if (pickedTime == null || !mounted) return;
    final selected = DateTime(pickedDate.year, pickedDate.month, pickedDate.day,
        pickedTime.hour, pickedTime.minute);
    final minutes = selected.difference(_departureDateTime).inMinutes;
    if (minutes < 60 || minutes > 720) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('行程時間須介於 1～12 小時，且結束時間需晚於出發時間')),
      );
      return;
    }
    setState(() => _endDateTime = selected);
  }

  String get _tripDurationText {
    final minutes = _endDateTime.difference(_departureDateTime).inMinutes;
    return '${minutes ~/ 60} 小時${minutes % 60 == 0 ? '' : ' ${minutes % 60} 分鐘'}';
  }

  final _transportOptions = const [
    _OptionItem('開車', Icons.directions_car_rounded),
    _OptionItem('機車', Icons.two_wheeler_rounded),
    _OptionItem('大眾運輸', Icons.directions_bus_rounded),
    _OptionItem('步行', Icons.directions_walk_rounded),
  ];

  final _preferenceOptions = const [
    _OptionItem('咖啡廳', Icons.local_cafe_rounded),
    _OptionItem('室內展覽', Icons.museum_rounded),
    _OptionItem('美食', Icons.restaurant_rounded),
    _OptionItem('戶外散步', Icons.park_rounded),
    _OptionItem('逛街購物', Icons.shopping_bag_rounded),
  ];

  @override
  void dispose() {
    _startController.dispose();
    _destController.dispose();
    _budgetController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Column(
        children: [
          _buildHeader(),
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(20),
                    decoration: BoxDecoration(
                      gradient: const LinearGradient(
                        colors: [Color(0xFFFFE1E9), Color(0xFFFFF4EF)],
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                      ),
                      borderRadius: BorderRadius.circular(22),
                    ),
                    child: const Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(children: [
                          Icon(Icons.favorite_rounded, color: pinkColor, size: 20),
                          SizedBox(width: 8),
                          Text('專屬你的約會提案',
                            style: TextStyle(fontSize: 12, color: navyColor)),
                        ]),
                        SizedBox(height: 10),
                        Text('今天想去哪裡？',
                          style: TextStyle(fontSize: 24, fontWeight: FontWeight.bold,
                            color: navyColor)),
                        SizedBox(height: 6),
                        Text('設定出發與結束時間，讓 BaeGo 安排順路又不趕的行程。',
                          style: TextStyle(fontSize: 13, height: 1.5,
                            color: navyColor)),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),

                  // 出發地
                  _buildSectionLabel(Icons.location_on_rounded, '出發地', pinkColor),
                  const SizedBox(height: 8),
                  _buildTextFieldBox(
                    controller: _startController,
                    prefixIcon: Icons.directions_transit_rounded,
                  ),
                  const SizedBox(height: 14),

                  // 目的地
                  _buildSectionLabel(Icons.flag_rounded, '目的地', pinkColor),
                  const SizedBox(height: 8),
                  _buildTextFieldBox(
                    controller: _destController,
                    prefixIcon: Icons.auto_fix_high_rounded,
                  ),
                  const SizedBox(height: 16),

                  // 交通方式
                  _buildSectionLabel(Icons.directions_car_rounded, '交通方式', pinkColor),
                  const SizedBox(height: 8),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: _transportOptions.map((item) {
                        final bool isSelected = _selectedTransport == item.label;
                        return Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: ChoiceChip(
                            showCheckmark: false,
                            selected: isSelected,
                            selectedColor: navyColor,
                            backgroundColor: fieldBgColor,
                            side: BorderSide.none,
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(20),
                            ),
                            avatar: Icon(
                              item.icon,
                              size: 16,
                              color: isSelected ? Colors.white : navyColor,
                            ),
                            label: Text(
                              item.label,
                              style: TextStyle(
                                fontSize: 13,
                                color: isSelected ? Colors.white : navyColor,
                                fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
                              ),
                            ),
                            onSelected: (_) {
                              setState(() {
                                _selectedTransport = item.label;
                              });
                            },
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                  const SizedBox(height: 16),

                  // 預算（自由輸入）
                  _buildSectionLabel(Icons.payments_outlined, '預算', Colors.grey.shade700),
                  const SizedBox(height: 8),
                  Container(
                    decoration: BoxDecoration(
                      color: fieldBgColor,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: TextField(
                      controller: _budgetController,
                      keyboardType: TextInputType.number,
                      style: const TextStyle(fontSize: 14, color: navyColor),
                      decoration: const InputDecoration(
                        border: InputBorder.none,
                        contentPadding: EdgeInsets.symmetric(vertical: 14, horizontal: 14),
                        prefixText: 'NT\$ ',
                        prefixStyle: TextStyle(
                          fontSize: 14,
                          color: navyColor,
                          fontWeight: FontWeight.bold,
                        ),
                        hintText: '請輸入預算金額',
                      ),
                    ),
                  ),
                  const SizedBox(height: 14),

                  // 起訖時間：取代原先固定 3/6/8/12 小時的選項
                  _buildSectionLabel(Icons.event_rounded, '出發日期與時間', pinkColor),
                  const SizedBox(height: 8),
                  SizedBox(
                    width: double.infinity,
                    child: OutlinedButton.icon(
                      onPressed: _pickDepartureDateTime,
                      icon: const Icon(Icons.calendar_month_rounded, color: navyColor),
                      label: Text(
                        _formatDeparture(_departureDateTime),
                        style: const TextStyle(color: navyColor),
                      ),
                      style: OutlinedButton.styleFrom(
                        alignment: Alignment.centerLeft,
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
                        side: BorderSide(color: Colors.grey.shade300),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 10),
                  _buildSectionLabel(Icons.flag_rounded, '預計結束日期與時間', pinkColor),
                  const SizedBox(height: 8),
                  SizedBox(
                    width: double.infinity,
                    child: OutlinedButton.icon(
                      onPressed: _pickEndDateTime,
                      icon: const Icon(Icons.schedule_rounded, color: navyColor),
                      label: Text(_formatDeparture(_endDateTime),
                          style: const TextStyle(color: navyColor)),
                      style: OutlinedButton.styleFrom(
                        alignment: Alignment.centerLeft,
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
                        side: BorderSide(color: Colors.grey.shade300),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                      ),
                    ),
                  ),
                  const SizedBox(height: 8),
                  Text('行程時間：$_tripDurationText',
                    style: const TextStyle(color: navyColor, fontWeight: FontWeight.w600)),
                  const SizedBox(height: 16),

                  // 活動偏好
                  _buildSectionLabel(Icons.favorite_rounded, '活動偏好', pinkColor),
                  const SizedBox(height: 8),
                  SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: _preferenceOptions.map((item) {
                        final String label = item.label;
                        final bool isSelected = _selectedPreferences.contains(label);
                        return Padding(
                          padding: const EdgeInsets.only(right: 8),
                          child: FilterChip(
                            showCheckmark: false,
                            selected: isSelected,
                            selectedColor: navyColor,
                            backgroundColor: fieldBgColor,
                            side: BorderSide.none,
                            shape: RoundedRectangleBorder(
                              borderRadius: BorderRadius.circular(20),
                            ),
                            avatar: Icon(
                              item.icon,
                              size: 16,
                              color: isSelected ? Colors.white : navyColor,
                            ),
                            label: Text(
                              label,
                              style: TextStyle(
                                fontSize: 13,
                                color: isSelected ? Colors.white : navyColor,
                                fontWeight: isSelected ? FontWeight.bold : FontWeight.normal,
                              ),
                            ),
                            onSelected: (selected) {
                              setState(() {
                                if (selected) {
                                  _selectedPreferences.add(label);
                                } else if (_selectedPreferences.length > 1) {
                                  _selectedPreferences.remove(label);
                                }
                              });
                            },
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                  const SizedBox(height: 14),

                  // 雨天優先安排室內景點開關
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Row(
                        children: [
                          Icon(Icons.umbrella_rounded, size: 20, color: Colors.blueGrey.shade600),
                          const SizedBox(width: 8),
                          const Text(
                            '雨天優先安排室內景點',
                            style: TextStyle(
                              fontSize: 14,
                              color: navyColor,
                              fontWeight: FontWeight.w500,
                            ),
                          ),
                        ],
                      ),
                      Switch(
                        value: _rainyIndoorPriority,
                        activeTrackColor: pinkColor,
                        activeThumbColor: Colors.white,
                        onChanged: (val) {
                          setState(() {
                            _rainyIndoorPriority = val;
                          });
                        },
                      ),
                    ],
                  ),
                  const SizedBox(height: 18),

                  // 開始規劃按鈕
                  SizedBox(
                    width: double.infinity,
                    height: 50,
                    child: ElevatedButton(
                      style: ElevatedButton.styleFrom(
                        backgroundColor: pinkColor,
                        foregroundColor: Colors.white,
                        elevation: 2,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(25),
                        ),
                      ),
                      onPressed: () {
                        if (_departureDateTime.isBefore(DateTime.now())) {
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(content: Text('出發時間已經過去，請重新選擇')),
                          );
                          return;
                        }
                        final durationMins = _endDateTime.difference(_departureDateTime).inMinutes;
                        if (durationMins < 60 || durationMins > 720) {
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(content: Text('請選擇 1～12 小時內的行程起訖時間')),
                          );
                          return;
                        }
                        final rawBudget = _budgetController.text.trim();
                        final formattedBudget =
                            'NT\$ ${rawBudget.isEmpty ? "2000" : rawBudget}';
                        Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (context) => PlanningPage(
                              startLocation: _startController.text,
                              destination: _destController.text,
                              transport: _selectedTransport,
                              budget: formattedBudget,
                              duration: _tripDurationText,
                              endDateTime: _endDateTime,
                              preferences: _selectedPreferences.toList(),
                              rainyIndoorPriority: _rainyIndoorPriority,
                              departureDateTime: _departureDateTime,
                            ),
                          ),
                        );
                      },
                      child: const Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(Icons.auto_awesome, size: 18),
                          SizedBox(width: 8),
                          Text(
                            '開始規劃',
                            style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                          ),
                          SizedBox(width: 6),
                          Icon(Icons.arrow_forward_rounded, size: 18),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
      bottomNavigationBar: BottomNavigationBar(
        currentIndex: _currentNavIndex,
        type: BottomNavigationBarType.fixed,
        backgroundColor: Colors.white,
        selectedItemColor: pinkColor,
        unselectedItemColor: Colors.grey.shade500,
        selectedFontSize: 12,
        unselectedFontSize: 12,
        onTap: (index) {
          if (index == 1) {
            Navigator.of(context).push(
              MaterialPageRoute<void>(builder: (_) => const FavoritesPage()),
            );
          } else if (index == 2) {
            Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => HistoryPage(onOpenRecord: _openHistoryRecord),
              ),
            );
          } else if (index == 3) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(content: Text('設定頁面將於下一階段開放')),
            );
          } else {
            setState(() => _currentNavIndex = index);
          }
        },
        items: const [
          BottomNavigationBarItem(icon: Icon(Icons.home_rounded), label: '首頁'),
          BottomNavigationBarItem(icon: Icon(Icons.bookmark_border_rounded), label: '收藏'),
          BottomNavigationBarItem(icon: Icon(Icons.history_rounded), label: '瀏覽紀錄'),
          BottomNavigationBarItem(icon: Icon(Icons.settings_outlined), label: '設定'),
        ],
      ),
    );
  }
  void _openHistoryRecord(Map<String, dynamic> record) {
    final planData = record['plan_data'] is Map
        ? Map<String, dynamic>.from(record['plan_data'] as Map)
        : <String, dynamic>{};
    final cond = record['condition'] is Map
        ? Map<String, dynamic>.from(record['condition'] as Map)
        : <String, dynamic>{};

    final depart = DateTime.tryParse(cond['departure_time']?.toString() ?? '') ??
        DateTime.now();
    final end = DateTime.tryParse(cond['end_time']?.toString() ?? '') ??
        depart.add(const Duration(hours: 6));
    final prefs = (cond['preferences'] as List?)
        ?.map((e) => e.toString())
        .toList() ??
        ['咖啡廳'];

    final origin = PlanningPage(
      startLocation: (cond['start_location'] ?? '台北車站').toString(),
      startLat: (cond['start_lat'] as num?)?.toDouble(),
      startLon: (cond['start_lon'] as num?)?.toDouble(),
      destination: (cond['destination'] ?? '幫我探索').toString(),
      destinationMode: (cond['destination_mode'] ?? 'auto').toString(),
      startAtDestination: cond['start_at_destination'] == true,
      preferredPlaceIds: (cond['preferred_place_ids'] as List?)?.map((e) => e.toString()).toList() ?? const [],
      preferenceMode: (cond['preference_mode'] ?? 'prefer').toString(),
      transport: (cond['transport'] ?? '開車').toString(),
      budget: (cond['budget'] ?? 'NT\$ 2000').toString(),
      duration: (cond['duration'] ?? '6 小時').toString(),
      preferences: prefs,
      rainyIndoorPriority: cond['rainy_indoor_priority'] != false,
      departureDateTime: depart,
      endDateTime: end,
    );

    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => ResultPage(planData: planData, origin: origin),
      ),
    );
  }
  Widget _buildHeader() {
    return ClipPath(
      clipper: _HeaderWaveClipper(),
      child: Container(
        width: double.infinity,
        color: navyColor,
        padding: const EdgeInsets.fromLTRB(20, 44, 20, 36),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(6),
                  decoration: BoxDecoration(
                    color: pinkColor.withValues(alpha: 0.2),
                    shape: BoxShape.circle,
                  ),
                  child: const Icon(Icons.location_on_rounded, color: pinkColor, size: 28),
                ),
                const SizedBox(width: 12),
                const Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'BaeGo 陪走',
                      style: TextStyle(
                        color: Colors.white,
                        fontSize: 22,
                        fontWeight: FontWeight.bold,
                        letterSpacing: 0.5,
                      ),
                    ),
                    SizedBox(height: 2),
                    Text(
                      'AI 智慧個人化行程規劃',
                      style: TextStyle(
                        color: Colors.white70,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ],
            ),
            IconButton(
              onPressed: () {},
              icon: const Icon(Icons.account_circle_outlined, color: Colors.white, size: 30),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildSectionLabel(IconData icon, String text, Color iconColor) {
    return Row(
      children: [
        Icon(icon, size: 17, color: iconColor),
        const SizedBox(width: 6),
        Text(
          text,
          style: const TextStyle(
            fontSize: 14,
            fontWeight: FontWeight.w600,
            color: navyColor,
          ),
        ),
      ],
    );
  }

  Widget _buildTextFieldBox({
    required TextEditingController controller,
    required IconData prefixIcon,
  }) {
    return Container(
      decoration: BoxDecoration(
        color: fieldBgColor,
        borderRadius: BorderRadius.circular(12),
      ),
      child: TextField(
        controller: controller,
        style: const TextStyle(fontSize: 14, color: navyColor),
        decoration: InputDecoration(
          border: InputBorder.none,
          contentPadding: const EdgeInsets.symmetric(vertical: 14),
          prefixIcon: Icon(prefixIcon, size: 18, color: navyColor),
          suffixIcon: Icon(Icons.chevron_right_rounded, color: Colors.grey.shade500),
        ),
      ),
    );
  }


}

class _HeaderWaveClipper extends CustomClipper<Path> {
  @override
  Path getClip(Size size) {
    final path = Path();
    path.lineTo(0, size.height - 20);
    path.quadraticBezierTo(
      size.width * 0.25,
      size.height,
      size.width * 0.5,
      size.height - 14,
    );
    path.quadraticBezierTo(
      size.width * 0.75,
      size.height - 28,
      size.width,
      size.height - 10,
    );
    path.lineTo(size.width, 0);
    path.close();
    return path;
  }

  @override
  bool shouldReclip(covariant CustomClipper<Path> oldClipper) => false;
}

// ==========================================
// 第二頁：規劃中（抓目的地即時天氣 + 呼叫 POST /plan）
// ==========================================
class PlanningPage extends StatefulWidget {
  final List<String> preferredPlaceIds;
  final String preferenceMode;
  final bool startAtDestination;
  final String startLocation;
  final double? startLat;
  final double? startLon;
  final String destinationMode;
  final String destination;
  final String transport;
  final String budget;
  final String duration;
  final List<String> preferences;
  final bool rainyIndoorPriority;
  final DateTime departureDateTime;
  final DateTime endDateTime;
  // 「換一組」時帶入上一次各站的 id，後端會避開它們
  final List<String> excludeIds;

  const PlanningPage({
    super.key,
    required this.startLocation,
    this.startLat,
    this.startLon,
    this.destinationMode = 'auto',
    required this.destination,
    required this.transport,
    required this.budget,
    required this.duration,
    required this.preferences,
    required this.rainyIndoorPriority,
    required this.departureDateTime,
    required this.endDateTime,
    this.preferredPlaceIds = const [],
    this.preferenceMode = 'prefer',
    this.startAtDestination = false,
    this.excludeIds = const [],
  });

  @override
  State<PlanningPage> createState() => _PlanningPageState();
}

class _PlanningPageState extends State<PlanningPage> {
  static const Color navyColor = Color(0xFF232C4B);
  static const Color pinkColor = Color(0xFFE67E96);

  String _tempText = '--°';
  String _rainText = '--%';
  String _condition = 'unknown';
  bool _weatherDone = false;
  bool _planDone = false;
  String? _errorMsg;

  String get _weatherLocation {
    final dest = widget.destination.trim();
    if (dest.isNotEmpty && !dest.contains('探索')) {
      return dest;
    }
    return widget.startLocation;
  }

  @override
  void initState() {
    super.initState();
    _runPlanningPipeline();
  }

  Future<void> _runPlanningPipeline() async {
    bool isRainy = false;

    // 1. 按照使用者選擇的日期及出發小時查詢天氣預報。
bool weatherAvailable = false;
String weatherFallbackTemp = '尚無預報';
String weatherFallbackRain = '尚無資料';
final selectedDate = widget.departureDateTime;
final dateText = '${selectedDate.year.toString().padLeft(4, '0')}-'
    '${selectedDate.month.toString().padLeft(2, '0')}-'
    '${selectedDate.day.toString().padLeft(2, '0')}';
try {
  final weatherUri = Uri.parse('$kApiBase/weather').replace(queryParameters: {
    'location': _weatherLocation,
    'date': dateText,
    'hour': '${selectedDate.hour}',
  });
  final weatherRes = await http.get(weatherUri).timeout(const Duration(seconds: 15));
  if (weatherRes.statusCode == 200) {
    final wData = jsonDecode(utf8.decode(weatherRes.bodyBytes));
    if (wData is Map) {
      if (wData['available'] == true) {
        weatherAvailable = true;
        isRainy = wData['condition'] == 'rainy' ||
            ((wData['rain_prob'] is num) && (wData['rain_prob'] as num) >= 50);
        final isStale = wData['stale'] == true || wData['cached'] == true;
        final rawRetry = wData['retry_after_sec'];
        final retrySec = rawRetry is num ? rawRetry.toInt() : 0;
        if (mounted) {
          setState(() {
            final tempStr = '${wData['temperature']}°';
            _tempText = isStale ? '$tempStr (快取)' : tempStr;
            _rainText = '${wData['rain_prob']}%';
            _condition = (wData['condition'] ?? 'unknown').toString();
            _weatherDone = true;
          });
        }
        if (isStale && retrySec > 0 && mounted) {
          final mins = (retrySec / 60).ceil();
          ScaffoldMessenger.of(context).hideCurrentSnackBar();
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('天氣使用同日快取，約 $mins 分鐘後恢復即時更新')),
          );
        }
      } else {
        final rawRetry = wData['retry_after_sec'];
        final retrySec = rawRetry is num ? rawRetry.toInt() : 0;
        if (retrySec > 0) {
          final mins = (retrySec / 60).ceil();
          weatherFallbackTemp = mins <= 1 ? '限流中（約 1 分鐘）' : '限流中（約 $mins 分鐘）';
          weatherFallbackRain = '稍後再試';
        } else if (wData['message'] is String && (wData['message'] as String).isNotEmpty) {
          weatherFallbackTemp = '暫無預報';
        }
      }
    }
  } else if (weatherRes.statusCode == 429) {
    weatherFallbackTemp = '限流中（請稍後）';
    weatherFallbackRain = '稍後再試';
  }
} catch (_) {
  // 預報服務無法使用時，仍可繼續規劃，但不冒充當天天氣。
}
if (!weatherAvailable && mounted) {
  setState(() {
    _tempText = weatherFallbackTemp;
    _rainText = weatherFallbackRain;
    _condition = 'unknown';
    _weatherDone = true;
  });
}

    // 2. 呼叫 POST /plan 取得推薦行程
    try {
      final planUri = Uri.parse('$kApiBase/plan');
      final planRes = await http.post(
        planUri,
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({
          'start_location': widget.startLocation,
          'start_lat': widget.startLat,
          'start_lon': widget.startLon,
          'destination_mode': widget.destinationMode,
          'destination': widget.destination,
          'transport': widget.transport,
          'budget': widget.budget,
          'duration': widget.duration,
          'preferences': widget.preferences,
          'start_at_destination': widget.startAtDestination,

          'preferred_place_ids': widget.preferredPlaceIds,
          'preference_mode': widget.preferenceMode,
          'rainy_indoor_priority': widget.rainyIndoorPriority,
          // 舊版 FastAPI 可能忽略此欄位；需同步修改後端才能依時間排程。
          'departure_time': widget.departureDateTime.toIso8601String(),
          'end_time': widget.endDateTime.toIso8601String(),
          'is_rainy': isRainy,
          'weather_available': weatherAvailable,
          'exclude_ids': widget.excludeIds,
        }),
      ).timeout(const Duration(seconds: 60));

      if (planRes.statusCode == 200) {
        final planData = jsonDecode(utf8.decode(planRes.bodyBytes));
        if (planRes.statusCode == 200){
          final planData = jsonDecode(utf8.decode(planRes.bodyBytes));
          if (planData is Map<String, dynamic>){
            try{
              await HistoryStore.addRecord(
                planData: planData,
                  condition:{
                    'start_location': widget.startLocation,
                    'start_lat': widget.startLat,
                    'start_lon': widget.startLon,
                    'destination': widget.destination,
                    'destination_mode': widget.destinationMode,
                    'start_at_destination': widget.startAtDestination,
                    'preferred_place_ids': widget.preferredPlaceIds,
                    'preference_mode': widget.preferenceMode,
                    'transport': widget.transport,
                    'budget': widget.budget,
                    'duration': widget.duration,
                    'preferences': widget.preferences,
                    'rainy_indoor_priority': widget.rainyIndoorPriority,
                    'departure_time': widget.departureDateTime.toIso8601String(),
                    'end_time': widget.endDateTime.toIso8601String(),
                  },
              );
            }catch (_) {
            }
          }
          if (mounted) {
            setState(() => _planDone = true);
          }
        }
        if (mounted) {
          setState(() => _planDone = true);
        }

        await Future.delayed(const Duration(seconds: 1));
        if (!mounted) return;
        Navigator.pushReplacement(
          context,
          MaterialPageRoute(
            builder: (context) => ResultPage(planData: planData, origin: widget),
          ),
        );
      } else {
        if (mounted) {
          setState(() => _errorMsg = '行程規劃失敗（HTTP ${planRes.statusCode}）：${utf8.decode(planRes.bodyBytes)}');
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() => _errorMsg = '無法連線到 FastAPI：$e。請確認後端已啟動');
      }
    }
  }

  IconData _getWeatherIcon() {
    switch (_condition) {
      case 'sunny':
        return Icons.wb_sunny_rounded;
      case 'rainy':
        return Icons.thunderstorm_rounded;
      default:
        return Icons.cloud_rounded;
    }
  }

  Color _getWeatherIconColor() {
    switch (_condition) {
      case 'sunny':
        return Colors.orangeAccent;
      case 'rainy':
        return const Color(0xFF7B9CC6);
      default:
        return Colors.blueGrey;
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFFAF9FB),
      appBar: AppBar(
        backgroundColor: navyColor,
        foregroundColor: Colors.white,
        centerTitle: true,
        title: const Text(
          '規劃中...',
          style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
        ),
      ),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          children: [
            Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
                boxShadow: [
                  BoxShadow(
                    color: Colors.black.withValues(alpha: 0.05),
                    blurRadius: 10,
                    offset: const Offset(0, 4),
                  ),
                ],
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceAround,
                children: [
                  !_weatherDone
                      ? const SizedBox(
                    width: 36,
                    height: 36,
                    child: CircularProgressIndicator(strokeWidth: 3, color: pinkColor),
                  )
                      : Icon(_getWeatherIcon(), size: 48, color: _getWeatherIconColor()),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('$_weatherLocation · ${widget.departureDateTime.month}/${widget.departureDateTime.day} ${widget.departureDateTime.hour.toString().padLeft(2, '0')}:00', style: const TextStyle(color: navyColor, fontSize: 14)),
                      Text(
                        _tempText,
                        style: TextStyle(
                          color: navyColor,
                          fontSize: _tempText == '尚無預報' ? 19 : 32,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ],
                  ),
                  Container(width: 1, height: 40, color: Colors.grey.shade300),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Text('降雨機率', style: TextStyle(color: Colors.grey, fontSize: 13)),
                      Text(
                        _rainText,
                        style: const TextStyle(
                          color: navyColor,
                          fontSize: 22,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
            const SizedBox(height: 24),

            _buildStepItem('取得所選日期的天氣預報', isDone: _weatherDone),
            const SizedBox(height: 12),
            _buildStepItem('分析活動偏好（${widget.preferences.join("、")}）', isDone: _weatherDone),
            const SizedBox(height: 12),
            _buildStepItem('篩選符合預算的順路地點（預算 ${widget.budget}）', isDone: _planDone),
            const SizedBox(height: 12),
            _buildStepItem('計算交通與路線（${widget.transport} / ${widget.duration}）', isDone: _planDone),

            if (_errorMsg != null) ...[
              const SizedBox(height: 20),
              Text(_errorMsg!, style: const TextStyle(color: Colors.redAccent, fontSize: 14)),
            ],

            const Spacer(),

            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(18),
              decoration: BoxDecoration(
                color: pinkColor.withValues(alpha: 0.12),
                borderRadius: BorderRadius.circular(16),
              ),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  const Icon(Icons.smart_toy_rounded, color: navyColor, size: 28),
                  const SizedBox(width: 12),
                  Text(
                    _planDone ? '規劃完成！即將顯示行程...' : '正在為你安排順路行程...',
                    style: const TextStyle(
                      color: navyColor,
                      fontSize: 15,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
          ],
        ),
      ),
    );
  }

  Widget _buildStepItem(String text, {required bool isDone}) {
    return Row(
      children: [
        isDone
            ? const Icon(Icons.check_circle_rounded, color: pinkColor, size: 24)
            : const SizedBox(
          width: 24,
          height: 24,
          child: CircularProgressIndicator(
            strokeWidth: 2.5,
            color: pinkColor,
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Text(
            text,
            style: const TextStyle(fontSize: 15, color: navyColor, fontWeight: FontWeight.w500),
          ),
        ),
      ],
    );
  }
}

// ==========================================
// 第三頁：完整推薦行程
// ==========================================
class ResultPage extends StatefulWidget {
  final Map<String, dynamic> planData;
  // 產生這份行程的規劃條件（用於「換一組」）
  final PlanningPage origin;

  const ResultPage({super.key, required this.planData, required this.origin});

  @override
  State<ResultPage> createState() => _ResultPageState();
}

class _ResultPageState extends State<ResultPage> {
  static const Color navyColor = Color(0xFF232C4B);
  static const Color pinkColor = Color(0xFFE67E96);
  bool _isFavorite = false;
  bool _savingFavorite = false;

  Future<void> _saveFavorite() async {
    if (_savingFavorite || _isFavorite) return;
    setState(() => _savingFavorite = true);
    try {
      await FavoritesStore.savePlan({
        ...widget.planData,
        'requested_departure_time': widget.origin.departureDateTime.toIso8601String(),
        'requested_transport': widget.origin.transport,
      });
      if (!mounted) return;
      setState(() => _isFavorite = true);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('已儲存至我的收藏')),
      );
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('收藏失敗：$e')),
      );
    } finally {
      if (mounted) setState(() => _savingFavorite = false);
    }
  }

  double? _coordinate(dynamic value) {
    if (value is num) return value.toDouble();
    return double.tryParse(value?.toString() ?? '');
  }

  Map<String, dynamic>? _asLocation(dynamic raw) {
    if (raw is! Map) return null;
    final lat = _coordinate(raw['lat'] ?? raw['latitude']);
    final lon = _coordinate(raw['lon'] ?? raw['lng'] ?? raw['longitude']);
    if (lat == null || lon == null) return null;
    if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return null;
    return {'lat': lat, 'lon': lon, 'name': (raw['name'] ?? '出發地').toString()};
  }

  Future<void> _openGoogleSearch(String name) async {
    try {
      await BaeGoLinks.searchPlace(name);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('無法開啟 Google 搜尋：$e')),
      );
    }
  }

  // 開車、機車、步行：不進入公車／捷運篩選頁，直接開啟道路路線。
  // Google Maps 網址提供導航，不會把計算的分鐘數回傳給 BaeGo。
  Future<void> _openRoadDirections(int index, List<dynamic> stops) async {
    if (index < 0 || index >= stops.length) return;
    final end = _asLocation(stops[index]);
    final start = index == 0
        ? _asLocation(widget.planData['start'])
        : _asLocation(stops[index - 1]);
    if (start == null || end == null) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('缺少起訖點座標，無法開啟道路路線')),
      );
      return;
    }

    final selectedTransport = widget.origin.transport;
    // Google Maps URLs 沒有可靠的機車 travelmode；交由地圖自行切換。
    final travelMode = selectedTransport == '開車'
        ? 'driving'
        : selectedTransport == '步行'
            ? 'walking'
            : null;
    final params = <String, String>{
      'api': '1',
      'origin': '${start['lat']},${start['lon']}',
      'destination': '${end['lat']},${end['lon']}',
      if (travelMode != null) 'travelmode': travelMode,
    };
    try {
      final uri = Uri.https('www.google.com', '/maps/dir/', params);
      final opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!opened) throw Exception('無法開啟 Google Maps');
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('無法查看道路路線：$e')),
      );
    }
  }

  void _openTransport(int index, List<dynamic> stops) {
    if (widget.origin.transport != '大眾運輸') {
      _openRoadDirections(index, stops);
      return;
    }
    if (index < 0 || index >= stops.length) return;
    final end = _asLocation(stops[index]);
    final start = index == 0
        ? _asLocation(widget.planData['start'])
        : _asLocation(stops[index - 1]);
    if (start == null || end == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('缺少起點或終點的經緯度，無法查詢交通路線')),
      );
      return;
    }
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => TransportPage(
          originName: start['name'] as String,
          originLat: start['lat'] as double,
          originLon: start['lon'] as double,
          destinationName: end['name'] as String,
          destinationLat: end['lat'] as double,
          destinationLon: end['lon'] as double,
          // 各站離開前一站的時間由後端時間軸提供。
          departureTime: DateTime.tryParse(
            (stops[index]['departure_from_previous'] ?? '').toString(),
          ) ?? widget.origin.departureDateTime,
        ),
      ),
    );
  }

  static String _formatDepartureTime(DateTime value) {
    String two(int n) => n.toString().padLeft(2, '0');
    return '${value.month}/${value.day} '
        '${two(value.hour)}:${two(value.minute)}';
  }

  Future<void> _openDestinationDirections(List<dynamic> stops) async {
    final legRaw = widget.planData['destination_leg'];
    if (legRaw is! Map) return;
    final start = stops.isNotEmpty
        ? _asLocation(stops.last)
        : _asLocation(widget.planData['start']);
    final end = _asLocation(widget.planData['destination']);
    if (start == null || end == null) return;
    final leg = Map<String, dynamic>.from(legRaw);
    final mode = (leg['leg_transport_mode'] ?? widget.origin.transport).toString();
    if (mode == '大眾運輸') {
      Navigator.of(context).push(MaterialPageRoute<void>(
        builder: (_) => TransportPage(
          originName: start['name'] as String,
          originLat: start['lat'] as double,
          originLon: start['lon'] as double,
          destinationName: end['name'] as String,
          destinationLat: end['lat'] as double,
          destinationLon: end['lon'] as double,
          departureTime: DateTime.tryParse((leg['departure_time'] ?? '').toString())
              ?? widget.origin.departureDateTime,
        ),
      ));
      return;
    }
    final params = <String, String>{
      'api': '1',
      'origin': '${start['lat']},${start['lon']}',
      'destination': '${end['lat']},${end['lon']}',
      if (mode == '步行') 'travelmode': 'walking',
      if (mode == '開車') 'travelmode': 'driving',
    };
    final opened = await launchUrl(
      Uri.https('www.google.com', '/maps/dir/', params),
      mode: LaunchMode.externalApplication,
    );
    if (!opened && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('無法開啟目的地導航')),
      );
    }
  }

  IconData _getCategoryIcon(String category) {
    switch (category) {
      case 'cafe':
        return Icons.local_cafe_rounded;
      case 'museum':
        return Icons.museum_rounded;
      case 'shopping':
        return Icons.shopping_bag_rounded;
      case 'restaurant':
        return Icons.restaurant_rounded;
      case 'park':
        return Icons.park_rounded;
      default:
        return Icons.place_rounded;
    }
  }

  @override
  Widget build(BuildContext context) {
    final String title = widget.planData['title'] ?? '你的專屬約會行程';
    final String duration = widget.planData['duration'] ?? '6 小時';
    final String cost = widget.planData['estimated_cost'] ?? '約 NT\$1,800';
    final String transport = widget.planData['transport_summary'] ?? '開車 + 步行';
    final String routeSummary = widget.planData['route_summary'] ?? '共 12.5 公里・約 28 分';
    final String reason = widget.planData['reason'] ?? '路線順暢、符合預算';
    final List<dynamic> stops = widget.planData['stops'] ?? [];
    final String? warning = widget.planData['warning'] as String?;
    final bool isAi = widget.planData['source'] == 'ai';
    final Map<String, dynamic>? costBreakdown = widget.planData['cost_breakdown'] is Map
        ? Map<String, dynamic>.from(widget.planData['cost_breakdown'] as Map)
        : null;

    return Scaffold(
      backgroundColor: const Color(0xFFFAF9FB),
      appBar: AppBar(
        backgroundColor: navyColor,
        foregroundColor: Colors.white,
        centerTitle: true,
        title: Text(
          title,
          style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
        ),
        actions: [
          IconButton(
            onPressed: (_isFavorite || _savingFavorite) ? null : _saveFavorite,
            icon: Icon(
              _isFavorite ? Icons.favorite_rounded : Icons.favorite_border_rounded,
              color: _isFavorite ? pinkColor : Colors.white,
            ),
          ),
        ],
      ),
      body: Column(
        children: [
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Keep notices accessible but avoid covering the entire screen.
                  if (warning != null && warning.isNotEmpty) ...[
                    Card(
                      color: const Color(0xFFFFF7E2),
                      child: ExpansionTile(
                        initiallyExpanded: false,
                        leading: const Icon(Icons.info_outline_rounded, color: Color(0xFFAC741D)),
                        title: const Text('行程提醒與資料來源', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                        subtitle: Text('${warning.split('；').where((v) => v.trim().isNotEmpty).length} 則提醒，點擊查看', style: const TextStyle(fontSize: 11)),
                        children: [Padding(
                          padding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
                          child: _buildWarningBanner(warning),
                        )],
                      ),
                    ),
                    const SizedBox(height: 12),
                  ],

                  // 1. 頂部摘要標籤列
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      _buildSummaryChip(Icons.access_time_rounded, duration),
                      _buildSummaryChip(
                        Icons.schedule_rounded,
                        '${_formatDepartureTime(widget.origin.departureDateTime)} ～ ${_formatDepartureTime(widget.origin.endDateTime)}',
                      ),
                      _buildSummaryChip(Icons.monetization_on_outlined, cost),
                      _buildSummaryChip(Icons.directions_car_rounded, transport),
                    ],
                  ),
                  const SizedBox(height: 16),

                  // 2. 互動式地圖：由 FastAPI /plan 的真實景點座標繪製。
                  // 注意：粉色線條只代表行程站序，尚非實際道路或捷運線。
                  RouteMapPreview(planData: widget.planData),
                  const SizedBox(height: 10),
                  Text(
                    routeSummary,
                    style: const TextStyle(color: navyColor, fontSize: 12),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    '結束預計：${_clockText(widget.planData['estimated_finish_time'])}　｜　'
                    '${widget.planData['travel_times_are_estimates'] == true ? '部分交通時間為估算' : '交通時間依已取得資料'}',
                    style: TextStyle(fontSize: 12, color: Colors.grey.shade700),
                  ),
                  const SizedBox(height: 18),

                  // 3. 時間軸行程列表
                  if (stops.isEmpty)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 24),
                      child: Center(
                        child: Text(
                          '目前找不到合適的行程，請返回調整條件（例如提高預算或換個目的地）。',
                          textAlign: TextAlign.center,
                          style: TextStyle(fontSize: 13, color: Colors.grey.shade600),
                        ),
                      ),
                    ),
                  ...stops.asMap().entries.map((entry) {
                    final int stopIndex = entry.key;
                    final dynamic stop = entry.value;
                    return Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          SizedBox(
                            width: 62,
                            child: Row(
                              children: [
                                Container(
                                  width: 8,
                                  height: 8,
                                  decoration: const BoxDecoration(
                                    color: pinkColor,
                                    shape: BoxShape.circle,
                                  ),
                                ),
                                const SizedBox(width: 6),
                                Text(
                                  stop['time'] ?? '',
                                  style: const TextStyle(
                                    fontSize: 13,
                                    fontWeight: FontWeight.bold,
                                    color: navyColor,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          Expanded(
                            child: Container(
                              padding: const EdgeInsets.all(12),
                              decoration: BoxDecoration(
                                color: Colors.white,
                                borderRadius: BorderRadius.circular(14),
                                boxShadow: [
                                  BoxShadow(
                                    color: Colors.black.withValues(alpha: 0.04),
                                    blurRadius: 8,
                                    offset: const Offset(0, 2),
                                  ),
                                ],
                              ),
                              child: Row(
                                children: [
                                  Container(
                                    width: 54,
                                    height: 54,
                                    decoration: BoxDecoration(
                                      color: pinkColor.withValues(alpha: 0.12),
                                      borderRadius: BorderRadius.circular(10),
                                    ),
                                    child: Icon(
                                      _getCategoryIcon(stop['category'] ?? ''),
                                      color: pinkColor,
                                      size: 28,
                                    ),
                                  ),
                                  const SizedBox(width: 12),
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        InkWell(
                                          onTap: () => _openGoogleSearch(
                                            (stop['name'] ?? '').toString(),
                                          ),
                                          child: Row(
                                            children: [
                                              Expanded(
                                                child: Text(
                                                  (stop['name'] ?? '').toString(),
                                                  style: const TextStyle(
                                                    fontSize: 15,
                                                    fontWeight: FontWeight.bold,
                                                    color: navyColor,
                                                  ),
                                                ),
                                              ),
                                              const Icon(Icons.open_in_new, size: 16, color: pinkColor),
                                            ],
                                          ),
                                        ),
                                        const SizedBox(height: 4),
                                        Text(
                                          '${_clockText(stop['arrival_time'])} 抵達 ～ ${_clockText(stop['leave_time'])} 離開',
                                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: navyColor),
                                        ),
                                        const SizedBox(height: 3),
                                        Text(
                                          stop['stay'] ?? '',
                                          style: TextStyle(fontSize: 12, color: Colors.grey.shade600),
                                        ),
                                        const SizedBox(height: 3),
                                        if (stop['opening_hours_status'] == 'matches_listed_hours' ||
                                            stop['opening_hours_status'] == 'outside_hours')
                                        Text(
                                          _openingLabel(stop['opening_hours_status']),
                                          style: TextStyle(
                                            fontSize: 11,
                                            color: stop['opening_hours_status'] == 'matches_listed_hours'
                                                ? const Color(0xFF527A64) : Colors.orange.shade800,
                                          ),
                                        ),
                                        const SizedBox(height: 2),
                                        Text(
                                          stop['travel'] ?? '',
                                          style: TextStyle(fontSize: 12, color: Colors.grey.shade700),
                                        ),
                                        const SizedBox(height: 5),
                                        Align(
                                          alignment: Alignment.centerLeft,
                                          child: TextButton.icon(
                                            onPressed: () => _openTransport(stopIndex, stops),
                                            icon: Icon(
                                              widget.origin.transport == '大眾運輸'
                                                  ? Icons.directions_transit_rounded
                                                  : Icons.route_rounded,
                                              size: 17,
                                            ),
                                            label: Text(
                                              widget.origin.transport == '大眾運輸'
                                                  ? (stopIndex == 0
                                                      ? '出發地 → 第一站：交通指引'
                                                      : '上一站 → 這一站：交通指引')
                                                  : (stopIndex == 0
                                                      ? '出發地 → 第一站：查看路線圖'
                                                      : '上一站 → 這一站：查看路線圖'),
                                            ),
                                            style: TextButton.styleFrom(
                                              foregroundColor: pinkColor,
                                              padding: EdgeInsets.zero,
                                              visualDensity: VisualDensity.compact,
                                            ),
                                          ),
                                        ),
                                        if ((stop['cost'] ?? '').toString().isNotEmpty) ...[
                                          const SizedBox(height: 4),
                                          Text(
                                            stop['cost'].toString(),
                                            style: const TextStyle(
                                              fontSize: 12,
                                              color: pinkColor,
                                              fontWeight: FontWeight.w600,
                                            ),
                                          ),
                                        ],
                                      ],
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    );
                  }),

                  // Show the actual final destination, which is not included in stops.
                  if (widget.planData['destination_leg'] is Map) ...[
                    Card(
                      color: const Color(0xFFEFF7F2),
                      child: Padding(
                        padding: const EdgeInsets.all(14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Row(children: [
                              Icon(Icons.flag_rounded, color: Color(0xFF3E8663)),
                              SizedBox(width: 8),
                              Text('指定目的地', style: TextStyle(fontWeight: FontWeight.bold)),
                            ]),
                            const SizedBox(height: 8),
                            Text((widget.planData['destination']?['name'] ?? '目的地').toString(),
                              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                            const SizedBox(height: 5),
                            Text('預估 ${_clockText(widget.planData['estimated_destination_arrival_time'])} 抵達'
                              '・${widget.planData['destination_leg']['leg_transport_mode'] ?? '交通'}'
                              '約 ${widget.planData['destination_leg']['travel_minutes'] ?? '--'} 分',
                              style: const TextStyle(fontSize: 12)),
                            if (widget.planData['destination_stay_minutes'] is num &&
                                (widget.planData['destination_stay_minutes'] as num) > 0)
                              Text('預留探索 ${widget.planData['destination_stay_minutes']} 分鐘'
                                '，預估 ${_clockText(widget.planData['estimated_finish_time'])} 結束',
                                style: const TextStyle(fontSize: 12)),
                            if (widget.planData['destination_arrival_is_estimate'] == true)
                              const Text('交通時間為估算，請出發前確認路線與班次',
                                style: TextStyle(fontSize: 11, color: Color(0xFF966B36))),
                            Align(
                              alignment: Alignment.centerLeft,
                              child: TextButton.icon(
                                onPressed: () => _openDestinationDirections(stops),
                                icon: const Icon(Icons.directions_rounded),
                                label: const Text('最後一站 → 目的地：查看交通指引'),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                    const SizedBox(height: 12),
                  ],

                  const SizedBox(height: 6),

                  // 3.5 預算明細
                  if (costBreakdown != null) ...[
                    _buildCostCard(costBreakdown),
                    const SizedBox(height: 12),
                  ],

                  // 4. 推薦原因卡片
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: pinkColor.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.lightbulb_rounded, color: Colors.amber, size: 24),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                isAi ? 'AI 推薦原因：' : '推薦原因：',
                                style: TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.bold,
                                  color: navyColor,
                                ),
                              ),
                              const SizedBox(height: 2),
                              Text(
                                reason,
                                style: const TextStyle(fontSize: 13, color: navyColor),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),

          // 5. 底部雙按鈕
          Container(
            padding: const EdgeInsets.fromLTRB(16, 10, 16, 20),
            color: Colors.white,
            child: Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(
                      foregroundColor: navyColor,
                      side: BorderSide(color: Colors.grey.shade300),
                      padding: const EdgeInsets.symmetric(vertical: 14),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    onPressed: () => Navigator.pop(context),
                    icon: const Icon(Icons.refresh_rounded, size: 18),
                    label: const Text('調整條件', style: TextStyle(fontWeight: FontWeight.bold)),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(
                      foregroundColor: pinkColor,
                      side: const BorderSide(color: pinkColor),
                      padding: const EdgeInsets.symmetric(vertical: 14),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    onPressed: _replan,
                    icon: const Icon(Icons.shuffle_rounded, size: 18),
                    label: const Text('換一組', style: TextStyle(fontWeight: FontWeight.bold)),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: ElevatedButton.icon(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: pinkColor,
                      foregroundColor: Colors.white,
                      padding: const EdgeInsets.symmetric(vertical: 14),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(12),
                      ),
                    ),
                    onPressed: (_isFavorite || _savingFavorite) ? null : _saveFavorite,
                    icon: const Icon(Icons.bookmark_border_rounded, size: 18),
                    label: const Text('收藏行程', style: TextStyle(fontWeight: FontWeight.bold)),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  // 換一組：帶著上一次各站的 id 重新規劃，後端會避開這些地點
  void _replan() {
    final o = widget.origin;
    final List<dynamic> stops = widget.planData['stops'] ?? [];
    final ids = <String>{
      ...o.excludeIds,
      ...stops.map((s) => (s['id'] ?? '').toString()).where((id) => id.isNotEmpty),
    }.toList();
    // 只保留最近 12 個，避免排除太多導致候選不足
    final trimmed = ids.length > 12 ? ids.sublist(ids.length - 12) : ids;

    Navigator.pushReplacement(
      context,
      MaterialPageRoute(
        builder: (context) => PlanningPage(
          startLocation: o.startLocation,
          startLat: o.startLat,
          startLon: o.startLon,
          destination: o.destination,
          destinationMode: o.destinationMode,
          startAtDestination: o.startAtDestination,
          preferredPlaceIds: o.preferredPlaceIds,
          preferenceMode: o.preferenceMode,
          transport: o.transport,
          budget: o.budget,
          duration: o.duration,
          preferences: o.preferences,
          rainyIndoorPriority: o.rainyIndoorPriority,
          departureDateTime: o.departureDateTime,
          endDateTime: o.endDateTime,
          excludeIds: trimmed,
        ),
      ),
    );
  }

  String _clockText(dynamic raw) {
    if (raw == null) return '--:--';
    final value = DateTime.tryParse(raw.toString());
    if (value == null) return '--:--';
    final local = value.isUtc ? value.toLocal() : value;
    return '${local.hour.toString().padLeft(2, '0')}:${local.minute.toString().padLeft(2, '0')}';
  }

  String _openingLabel(dynamic raw) {
    switch (raw) {
      case 'matches_listed_hours':
        return '符合所列每日營業時段（非即時確認）';
      case 'outside_hours':
        return '超出所列營業時間';
      default:
        return '營業時間尚未確認';
    }
  }

  String _fmt(int n) {
    return n.toString().replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (m) => ',');
  }

  Widget _buildWarningBanner(String text) {
    // 後端用「；」分隔多則提示
    final lines = text.split('；').where((l) => l.trim().isNotEmpty).toList();
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.amber.withValues(alpha: 0.15),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: Colors.amber.shade300),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.info_outline_rounded, size: 18, color: Colors.amber.shade800),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: lines
                  .map((l) => Padding(
                padding: const EdgeInsets.only(bottom: 2),
                child: Text(
                  l,
                  style: const TextStyle(fontSize: 12.5, color: navyColor, height: 1.4),
                ),
              ))
                  .toList(),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildCostCard(Map<String, dynamic> cb) {
    final int stopsCost = (cb['stops'] as num?)?.toInt() ?? 0;
    final int transportCost = (cb['transport'] as num?)?.toInt() ?? 0;
    final int total = (cb['total'] as num?)?.toInt() ?? (stopsCost + transportCost);
    final int? budget = (cb['budget'] as num?)?.toInt();
    final bool within = cb['within_budget'] != false;
    final double ratio =
    (budget != null && budget > 0) ? (total / budget).clamp(0.0, 1.0).toDouble() : 0.0;
    final Color barColor = within ? pinkColor : Colors.redAccent;

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.04),
            blurRadius: 8,
            offset: const Offset(0, 2),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              Icon(Icons.receipt_long_rounded, size: 18, color: pinkColor),
              SizedBox(width: 6),
              Text(
                '預算明細（雙人）',
                style: TextStyle(fontSize: 13, fontWeight: FontWeight.bold, color: navyColor),
              ),
            ],
          ),
          const SizedBox(height: 10),
          _costRow('景點花費', 'NT\$ ${_fmt(stopsCost)}'),
          _costRow('交通費（含回程・粗估）', 'NT\$ ${_fmt(transportCost)}'),
          const Divider(height: 16),
          _costRow('預估合計', 'NT\$ ${_fmt(total)}', bold: true),
          if (budget != null && budget > 0) ...[
            const SizedBox(height: 8),
            LinearProgressIndicator(
              value: ratio,
              minHeight: 8,
              color: barColor,
              backgroundColor: Colors.grey.shade200,
              borderRadius: BorderRadius.circular(4),
            ),
            const SizedBox(height: 6),
            Text(
              within
                  ? '預算 NT\$ ${_fmt(budget)}・預估剩餘 NT\$ ${_fmt(budget - total)}'
                  : '預算 NT\$ ${_fmt(budget)}・預估超出 NT\$ ${_fmt(total - budget)}',
              style: TextStyle(
                fontSize: 12,
                color: within ? Colors.grey.shade600 : Colors.redAccent,
              ),
            ),
          ],
          const SizedBox(height: 4),
          Text(
            '花費為估算值，實際票價與餐飲價位請以現場為準',
            style: TextStyle(fontSize: 11, color: Colors.grey.shade500),
          ),
        ],
      ),
    );
  }

  Widget _costRow(String label, String value, {bool bold = false}) {
    final style = TextStyle(
      fontSize: 13,
      color: navyColor,
      fontWeight: bold ? FontWeight.bold : FontWeight.normal,
    );
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [Text(label, style: style), Text(value, style: style)],
      ),
    );
  }

  Widget _buildSummaryChip(IconData icon, String text) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: Colors.grey.shade200),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: pinkColor),
          const SizedBox(width: 4),
          Text(
            text,
            style: const TextStyle(fontSize: 12, color: navyColor, fontWeight: FontWeight.w600),
          ),
        ],
      ),
    );
  }

}