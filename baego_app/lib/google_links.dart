import 'package:url_launcher/url_launcher.dart';

class BaeGoLinks {
  static Future<void> searchPlace(String placeName) async {
    final uri = Uri.https('www.google.com', '/search', {'q': '$placeName 台灣'});
    if (!await launchUrl(uri, mode: LaunchMode.externalApplication)) {
      throw Exception('Google 搜尋連結開啟失敗');
    }
  }
}
