import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

/// 主題內容頁：使用所屬街區的已撰寫介紹，不把主題按鈕再次導向全市列表。
/// 外部連結皆為搜尋結果頁，並非聲稱已查證的店家官方網站。
class BaeGoTopicGuide extends StatelessWidget {
  const BaeGoTopicGuide({super.key, required this.city, required this.area,
    required this.topic, required this.areaDescription,
    required this.onPlanDestination});
  final String city, area, topic, areaDescription;
  final ValueChanged<String> onPlanDestination;

  String get _query => '$city $area $topic';

  Future<void> _open(Uri url, BuildContext context) async {
    try {
      if (!await launchUrl(url, mode: LaunchMode.externalApplication)) {
        throw Exception('無法啟動瀏覽器');
      }
    } catch (_) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('無法開啟外部連結，請檢查網路連線。')),
        );
      }
    }
  }

  String get _experience {
    final t = topic;
    if (t.contains('夜市') || t.contains('美食') || t.contains('小吃') || t.contains('餐飲') || t.contains('咖啡')) {
      return '美食探索提案：先沿街觀察餐飲選擇，再查看最新菜單與營業時間。街區裡的店可能經常更替，推薦先收藏感興趣的店家再規劃路線。';
    }
    if (t.contains('海') || t.contains('山') || t.contains('風景') || t.contains('步道') || t.contains('夕陽')) {
      return '戶外探索提案：白天先確認天候與交通，預留拍照與休息時間。海岸與山區需留意風浪、步道開放資訊及回程交通。';
    }
    if (t.contains('老街') || t.contains('歷史') || t.contains('古蹟') || t.contains('老屋') || t.contains('廟')) {
      return '街區走讀提案：可以先從重要的地標開始，留意建築材料、街道尺度及地方產業的變遷，再探索附近的傳統小店。';
    }
    if (t.contains('藝文') || t.contains('文創') || t.contains('展覽') || t.contains('書店') || t.contains('選物')) {
      return '藝文探索提案：先查詢展期與休館日，再將展覽、獨立書店或設計小店串成悠閒的半日路線。';
    }
    return '散步探索提案：從主題地點開始，安排一至兩個步行範圍內的停留點；建議查看近期地圖、開放時間與旅遊資訊。';
  }

  @override
  Widget build(BuildContext context) {
    const ink = Color(0xFF24304D);
    return Scaffold(
      appBar: AppBar(title: Text('$area｜$topic')),
      body: Center(child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 800),
        child: ListView(padding: const EdgeInsets.all(22), children: [
          Text('探索主題 / $city・$area', style: const TextStyle(color: Color(0xFF7561BF), fontWeight: FontWeight.w700)),
          const SizedBox(height: 10),
          Text(topic, style: const TextStyle(fontSize: 30, color: ink, fontWeight: FontWeight.w800)),
          const SizedBox(height: 12),
          Text('從「$topic」認識$area', style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: ink)),
          const SizedBox(height: 8),
          Text(areaDescription, style: const TextStyle(fontSize: 15, height: 1.8, color: ink)),
          const SizedBox(height: 13),
          Text(_experience, style: const TextStyle(height: 1.7, color: ink)),
          const SizedBox(height: 19),
          Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(
            crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Text('推薦的探索方式', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800)),
              const SizedBox(height: 10),
              Text('1. 在地圖查看「$_query」的實際位置與鄰近街區。'),
              const SizedBox(height: 7),
              const Text('2. 使用旅遊資訊搜尋了解環境、歷史、店家與近期遊記。'),
              const SizedBox(height: 7),
              const Text('3. 把喜歡的地方加入想去清單，最後回到規劃頁排路線。'),
            ],
          ))),
          const SizedBox(height: 16),
          const Text('探索連結', style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: ink)),
          const SizedBox(height: 7),
          const Text('連結開啟的是與此主題相關的搜尋或地圖，不是所有城市共用的景點列表。', style: TextStyle(color: Colors.black54)),
          const SizedBox(height: 12),
          Card(child: Column(children: [
            ListTile(
              leading: const Icon(Icons.map_outlined), title: const Text('Google Maps｜查看位置與附近地點'),
              subtitle: Text(_query), trailing: const Icon(Icons.open_in_new, size: 18),
              onTap: () => _open(Uri.https('www.google.com', '/maps/search/', {'api': '1', 'query': _query}), context),
            ),
            const Divider(height: 1),
            ListTile(
              leading: const Icon(Icons.travel_explore), title: const Text('搜尋相關遊記與景點介紹'),
              subtitle: Text('$_query 旅遊 介紹'), trailing: const Icon(Icons.open_in_new, size: 18),
              onTap: () => _open(Uri.https('www.google.com', '/search', {'q': '$_query 旅遊 介紹'}), context),
            ),
            const Divider(height: 1),
            ListTile(
              leading: const Icon(Icons.account_balance_outlined), title: const Text('尋找官方／政府旅遊資訊'),
              subtitle: Text('$_query 觀光局'), trailing: const Icon(Icons.open_in_new, size: 18),
              onTap: () => _open(Uri.https('www.google.com', '/search', {'q': '$_query site:gov.tw 旅遊'}), context),
            ),
          ])),
          const SizedBox(height: 18),
          FilledButton.icon(
            onPressed: () => onPlanDestination('$city $area'),
            icon: const Icon(Icons.route_outlined),
            label: Text('把$area加入旅程規劃'),
          ),
          const SizedBox(height: 10),
          const Text('景點資訊與營業狀態可能變動，請以店家或場域最新公告為準。', style: TextStyle(color: Colors.black54, fontSize: 12)),
        ])),
      ),
    );
  }
}
