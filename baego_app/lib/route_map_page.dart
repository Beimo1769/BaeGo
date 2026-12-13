
import 'package:material_ui/material_ui.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';

// BaeGo 主題顏色
const Color navyColor = Color(0xFF232C4B);
const Color pinkColor = Color(0xFFE67E96);

// ========================================
// 第一部分：推薦結果頁面的地圖預覽
// ========================================

class RouteMapPreview extends StatelessWidget {
  final Map<String, dynamic> planData;

  const RouteMapPreview({
    super.key,
    required this.planData,
  });

  @override
  Widget build(BuildContext context) {
    final points = readMapPoints(planData);

    if (points.isEmpty) {
      return const MapEmptyWidget();
    }

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Icon(
              Icons.map_rounded,
              color: pinkColor,
              size: 20,
            ),
            const SizedBox(width: 8),
            const Expanded(
              child: Text(
                '行程地圖',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.bold,
                  color: navyColor,
                ),
              ),
            ),
            TextButton.icon(
              onPressed: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (context) => RouteMapPage(
                      planData: planData,
                    ),
                  ),
                );
              },
              icon: const Icon(
                Icons.open_in_full_rounded,
                size: 16,
              ),
              label: const Text('放大查看'),
            ),
          ],
        ),

        const SizedBox(height: 8),

        ClipRRect(
          borderRadius: BorderRadius.circular(16),
          child: SizedBox(
            height: 255,
            child: BaeGoMap(points: points),
          ),
        ),

        const SizedBox(height: 8),

        const Text(
          '粉色線條表示景點順序，並非實際道路或捷運路線。',
          style: TextStyle(
            fontSize: 11,
            color: Color(0xFF667085),
          ),
        ),
      ],
    );
  }
}

// ========================================
// 第二部分：完整地圖頁面
// ========================================

class RouteMapPage extends StatelessWidget {
  final Map<String, dynamic> planData;

  const RouteMapPage({
    super.key,
    required this.planData,
  });

  @override
  Widget build(BuildContext context) {
    final points = readMapPoints(planData);

    return Scaffold(
      appBar: AppBar(
        title: const Text('BaeGo 約會路線圖'),
        backgroundColor: navyColor,
        foregroundColor: Colors.white,
      ),

      body: points.isEmpty
          ? const MapEmptyWidget()
          : Column(
              children: [
                Expanded(
                  child: BaeGoMap(points: points),
                ),

                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(16),
                  color: Colors.white,
                  child: Column(
                    crossAxisAlignment:
                        CrossAxisAlignment.start,
                    children: [
                      const Text(
                        '約會行程站序',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.bold,
                          color: navyColor,
                        ),
                      ),

                      const SizedBox(height: 12),

                      SizedBox(
                        height: 65,
                        child: ListView.separated(
                          scrollDirection: Axis.horizontal,
                          itemCount: points.length,

                          separatorBuilder:
                              (context, index) {
                            return const Icon(
                              Icons.chevron_right_rounded,
                              size: 18,
                            );
                          },

                          itemBuilder: (context, index) {
                            final point = points[index];

                            return SizedBox(
                              width: 120,
                              child: Column(
                                crossAxisAlignment:
                                    CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    point.number == 0
                                        ? '出發地'
                                        : '第 ${point.number} 站',
                                    style: const TextStyle(
                                      fontSize: 12,
                                      color: pinkColor,
                                    ),
                                  ),

                                  Text(
                                    point.name,
                                    maxLines: 2,
                                    overflow:
                                        TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      fontSize: 13,
                                      fontWeight:
                                          FontWeight.w600,
                                    ),
                                  ),
                                ],
                              ),
                            );
                          },
                        ),
                      ),

                      const Text(
                        '目前為站點示意路線，實際交通路徑需串接導航服務。',
                        style: TextStyle(
                          fontSize: 11,
                          color: Color(0xFF667085),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
    );
  }
}

// ========================================
// 第三部分：地點資料結構
// ========================================

class MapPoint {
  final String name;
  final LatLng coordinate;
  final int number;

  const MapPoint({
    required this.name,
    required this.coordinate,
    required this.number,
  });
}

// ========================================
// 第四部分：讀取經緯度
// ========================================

LatLng? readCoordinate(dynamic value) {
  if (value is! Map) {
    return null;
  }

  final rawLat = value['lat'] ?? value['latitude'];
  final rawLon = value['lon'] ?? value['longitude'];

  final double? lat = rawLat is num
      ? rawLat.toDouble()
      : double.tryParse(rawLat?.toString() ?? '');

  final double? lon = rawLon is num
      ? rawLon.toDouble()
      : double.tryParse(rawLon?.toString() ?? '');

  if (lat == null || lon == null) {
    return null;
  }

  if (!lat.isFinite || !lon.isFinite) {
    return null;
  }

  if (lat < -90 || lat > 90) {
    return null;
  }

  if (lon < -180 || lon > 180) {
    return null;
  }

  if (lat == 0 && lon == 0) {
    return null;
  }

  return LatLng(lat, lon);
}

// ========================================
// 第五部分：讀取 FastAPI 推薦行程
// ========================================

List<MapPoint> readMapPoints(
  Map<String, dynamic> planData,
) {
  final points = <MapPoint>[];

  // 讀取出發地
  final start = planData['start'];
  final startPosition = readCoordinate(start);

  if (startPosition != null) {
    final startName = start is Map
        ? (start['name'] ?? '出發地').toString()
        : '出發地';

    points.add(
      MapPoint(
        name: startName,
        coordinate: startPosition,
        number: 0,
      ),
    );
  }

  // 讀取推薦景點
  final stops = planData['stops'];

  if (stops is List) {
    for (int i = 0; i < stops.length; i++) {
      final stop = stops[i];
      final position = readCoordinate(stop);

      if (position == null) {
        continue;
      }

      final name = stop is Map
          ? (stop['name'] ?? '第 ${i + 1} 站').toString()
          : '第 ${i + 1} 站';

      points.add(
        MapPoint(
          name: name,
          coordinate: position,
          number: i + 1,
        ),
      );
    }
  }

  return points;
}

// ========================================
// 第六部分：OpenStreetMap 地圖
// ========================================

class BaeGoMap extends StatelessWidget {
  final List<MapPoint> points;

  const BaeGoMap({
    super.key,
    required this.points,
  });

  @override
  Widget build(BuildContext context) {
    if (points.isEmpty) {
      return const MapEmptyWidget();
    }

    final coordinates = points
        .map((point) => point.coordinate)
        .toList();

    return FlutterMap(
      options: MapOptions(
        initialCenter: coordinates.first,
        initialZoom: 13,

        initialCameraFit: coordinates.length < 2
            ? null
            : CameraFit.bounds(
                bounds: LatLngBounds.fromPoints(
                  coordinates,
                ),
                padding: const EdgeInsets.all(40),
                maxZoom: 15,
              ),
      ),

      children: [
        // OpenStreetMap 地圖底圖
        TileLayer(
          urlTemplate:
              'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
          userAgentPackageName: 'com.example.baego',
        ),

        // 依照行程順序連接地點
        if (coordinates.length >= 2)
          PolylineLayer(
            polylines: [
              Polyline(
                points: coordinates,
                strokeWidth: 4,
                color: pinkColor,
              ),
            ],
          ),

        // 每個地點的標記
        MarkerLayer(
          markers: points.map((point) {
            final isStart = point.number == 0;

            return Marker(
              point: point.coordinate,
              width: 44,
              height: 44,

              child: Tooltip(
                message: point.name,

                child: Container(
                  alignment: Alignment.center,

                  decoration: BoxDecoration(
                    color: isStart
                        ? navyColor
                        : pinkColor,

                    shape: BoxShape.circle,

                    border: Border.all(
                      color: Colors.white,
                      width: 3,
                    ),

                    boxShadow: const [
                      BoxShadow(
                        color: Color(0x33000000),
                        blurRadius: 5,
                      ),
                    ],
                  ),

                  child: isStart
                      ? const Icon(
                          Icons.flag_rounded,
                          size: 20,
                          color: Colors.white,
                        )
                      : Text(
                          '${point.number}',
                          style: const TextStyle(
                            fontWeight: FontWeight.bold,
                            color: Colors.white,
                          ),
                        ),
                ),
              ),
            );
          }).toList(),
        ),

        // 地圖來源標示
        const RichAttributionWidget(
          attributions: [
            TextSourceAttribution(
              'OpenStreetMap contributors',
            ),
          ],
        ),
      ],
    );
  }
}

// ========================================
// 第七部分：沒有座標時顯示的畫面
// ========================================

class MapEmptyWidget extends StatelessWidget {
  const MapEmptyWidget({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(20),
      alignment: Alignment.center,

      decoration: BoxDecoration(
        color: const Color(0xFFF2F3F6),
        borderRadius: BorderRadius.circular(14),
      ),

      child: const Text(
        '這份行程沒有可用的經緯度，暫時無法顯示地圖。',
        textAlign: TextAlign.center,
      ),
    );
  }
}
