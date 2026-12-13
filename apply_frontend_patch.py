"""Patch the user's EXISTING Flutter file; never replace its other custom pages.
Run at project root: python apply_frontend_patch.py
Creates a timestamped backup of baego_app/lib/main.dart before editing.
"""
from pathlib import Path
from datetime import datetime
import sys
root = Path(__file__).resolve().parent
path = root / "baego_app" / "lib" / "main.dart"
if not path.is_file():
    sys.exit("找不到 baego_app/lib/main.dart，請把此程式放在有 main.py 的專案根目錄。")
s = path.read_text(encoding="utf-8")
original = s
method = "  Future<void> _openDestinationDirections(List<dynamic> stops) async {\n    final legRaw = widget.planData['destination_leg'];\n    if (legRaw is! Map) return;\n    final start = stops.isNotEmpty\n        ? _asLocation(stops.last)\n        : _asLocation(widget.planData['start']);\n    final end = _asLocation(widget.planData['destination']);\n    if (start == null || end == null) return;\n    final leg = Map<String, dynamic>.from(legRaw);\n    final mode = (leg['leg_transport_mode'] ?? widget.origin.transport).toString();\n    if (mode == '大眾運輸') {\n      Navigator.of(context).push(MaterialPageRoute<void>(\n        builder: (_) => TransportPage(\n          originName: start['name'] as String,\n          originLat: start['lat'] as double,\n          originLon: start['lon'] as double,\n          destinationName: end['name'] as String,\n          destinationLat: end['lat'] as double,\n          destinationLon: end['lon'] as double,\n          departureTime: DateTime.tryParse((leg['departure_time'] ?? '').toString())\n              ?? widget.origin.departureDateTime,\n        ),\n      ));\n      return;\n    }\n    final params = <String, String>{\n      'api': '1',\n      'origin': '${start['lat']},${start['lon']}',\n      'destination': '${end['lat']},${end['lon']}',\n      if (mode == '步行') 'travelmode': 'walking',\n      if (mode == '開車') 'travelmode': 'driving',\n    };\n    final opened = await launchUrl(\n      Uri.https('www.google.com', '/maps/dir/', params),\n      mode: LaunchMode.externalApplication,\n    );\n    if (!opened && mounted) {\n      ScaffoldMessenger.of(context).showSnackBar(\n        const SnackBar(content: Text('無法開啟目的地導航')),\n      );\n    }\n  }\n\n"
card = "                  // Show the actual final destination, which is not included in stops.\n                  if (widget.planData['destination_leg'] is Map) ...[\n                    Card(\n                      color: const Color(0xFFEFF7F2),\n                      child: Padding(\n                        padding: const EdgeInsets.all(14),\n                        child: Column(\n                          crossAxisAlignment: CrossAxisAlignment.start,\n                          children: [\n                            const Row(children: [\n                              Icon(Icons.flag_rounded, color: Color(0xFF3E8663)),\n                              SizedBox(width: 8),\n                              Text('指定目的地', style: TextStyle(fontWeight: FontWeight.bold)),\n                            ]),\n                            const SizedBox(height: 8),\n                            Text((widget.planData['destination']?['name'] ?? '目的地').toString(),\n                              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),\n                            const SizedBox(height: 5),\n                            Text('預估 ${_clockText(widget.planData['estimated_destination_arrival_time'])} 抵達'\n                              '・${widget.planData['destination_leg']['leg_transport_mode'] ?? '交通'}'\n                              '約 ${widget.planData['destination_leg']['travel_minutes'] ?? '--'} 分',\n                              style: const TextStyle(fontSize: 12)),\n                            if (widget.planData['destination_stay_minutes'] is num &&\n                                (widget.planData['destination_stay_minutes'] as num) > 0)\n                              Text('預留探索 ${widget.planData['destination_stay_minutes']} 分鐘'\n                                '，預估 ${_clockText(widget.planData['estimated_finish_time'])} 結束',\n                                style: const TextStyle(fontSize: 12)),\n                            if (widget.planData['destination_arrival_is_estimate'] == true)\n                              const Text('交通時間為估算，請出發前確認路線與班次',\n                                style: TextStyle(fontSize: 11, color: Color(0xFF966B36))),\n                            Align(\n                              alignment: Alignment.centerLeft,\n                              child: TextButton.icon(\n                                onPressed: () => _openDestinationDirections(stops),\n                                icon: const Icon(Icons.directions_rounded),\n                                label: const Text('最後一站 → 目的地：查看交通指引'),\n                              ),\n                            ),\n                          ],\n                        ),\n                      ),\n                    ),\n                    const SizedBox(height: 12),\n                  ],\n\n"
if "Future<void> _openDestinationDirections(" not in s:
    anchor = "  IconData _getCategoryIcon(String category) {"
    if anchor not in s: sys.exit("版型不同，未找到 _getCategoryIcon；為避免覆蓋組員的改動，停止更新。")
    s = s.replace(anchor, method + anchor, 1)
if "// Show the actual final destination, which is not included in stops." not in s:
    anchor = "                  const SizedBox(height: 6),\n\n                  // 3.5 預算明細"
    if anchor not in s: sys.exit("版型不同，未找到預算明細位置；為避免覆蓋組員的改動，停止更新。")
    s = s.replace(anchor, card + anchor, 1)
old = "                                        Text(\n                                          _openingLabel(stop['opening_hours_status']),"
new = "                                        if (stop['opening_hours_status'] == 'matches_listed_hours' ||\n                                            stop['opening_hours_status'] == 'outside_hours')\n" + old
if old in s and new not in s:
    s = s.replace(old, new, 1)
if s != original:
    backup = path.with_name("main.dart.bak_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    backup.write_text(original, encoding="utf-8")
    path.write_text(s, encoding="utf-8")
    print("Flutter 已更新；原檔備份：", backup)
else:
    print("Flutter 檔案已包含本次修改，無須重複執行。")
