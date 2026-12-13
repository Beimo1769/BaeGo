
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

class ApiService {
  // Windows 使用 127.0.0.1
  // Android 模擬器使用 10.0.2.2
  static String get baseUrl {
    if (!kIsWeb && defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }

    return 'https://??????.onrender.com';
  }

  // 共用 GET 請求
  static Future<dynamic> _get(
    String path, {
    Map<String, String>? queryParameters,
  }) async {
    final uri = Uri.parse('$baseUrl$path').replace(
      queryParameters: queryParameters,
    );

    final response = await http.get(uri).timeout(
      const Duration(seconds: 20),
    );

    final responseText = utf8.decode(response.bodyBytes);

    if (response.statusCode != 200) {
      throw Exception(
        'API 請求失敗 (${response.statusCode}): $responseText',
      );
    }

    return jsonDecode(responseText);
  }

  // 1. 取得政府公開資料中的景點、餐廳、活動
  static Future<List<dynamic>> getPlaces({
    String? city,
    String? keyword,
    String? category,
    int limit = 100,
  }) async {
    final data = await _get(
      '/places',
      queryParameters: {
        'limit': limit.toString(),
        if (city != null && city.isNotEmpty) 'city': city,
        if (keyword != null && keyword.isNotEmpty) 'keyword': keyword,
        if (category != null && category.isNotEmpty)
          'category': category,
      },
    );

    if (data is List) {
      return data;
    }

    throw Exception('景點資料格式不正確，預期為 List');
  }

  // 2. 取得指定地點的天氣
  static Future<Map<String, dynamic>> getWeather({
    String location = '台北',
  }) async {
    final data = await _get(
      '/weather',
      queryParameters: {
        'location': location,
      },
    );

    if (data is Map<String, dynamic>) {
      return data;
    }

    throw Exception('天氣資料格式不正確');
  }

  // 3. 取得 PostgreSQL 資料統計
  static Future<Map<String, dynamic>> getDataStats() async {
    final data = await _get('/data-stats');

    if (data is Map<String, dynamic>) {
      return data;
    }

    throw Exception('資料庫統計格式不正確');
  }

  // 4. 根據條件產生 BaeGo 約會行程
  static Future<Map<String, dynamic>> createPlan({
    String startLocation = '板橋',
    String destination = '幫我探索',
    String transport = '大眾運輸',
    String budget = 'NT\$ 800',
    String duration = '4 小時',
    List<String> preferences = const [
      '咖啡廳',
      '室內展覽',
    ],
    bool rainyIndoorPriority = true,
    bool isRainy = false,
    List<String> excludeIds = const [],
  }) async {
    final uri = Uri.parse('$baseUrl/plan');

    final requestBody = {
      'start_location': startLocation,
      'destination': destination,
      'transport': transport,
      'budget': budget,
      'duration': duration,
      'preferences': preferences,
      'rainy_indoor_priority': rainyIndoorPriority,
      'is_rainy': isRainy,
      'exclude_ids': excludeIds,
    };

    final response = await http
        .post(
          uri,
          headers: {
            'Content-Type': 'application/json; charset=utf-8',
          },
          body: jsonEncode(requestBody),
        )
        .timeout(
          const Duration(seconds: 60),
        );

    final responseText = utf8.decode(response.bodyBytes);

    if (response.statusCode != 200) {
      throw Exception(
        '行程規劃失敗 (${response.statusCode}): $responseText',
      );
    }

    final data = jsonDecode(responseText);

    if (data is Map<String, dynamic>) {
      return data;
    }

    throw Exception('行程規劃資料格式不正確');
  }
}
