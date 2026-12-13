import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:material_ui/material_ui.dart';
import 'main.dart' show kApiBase;
import 'baego_wishlist.dart';
import 'baego_shell.dart' hide kApiBase;


const _navy = Color(0xFF24304D);
const _purple = Color(0xFF7867C7);

class BaeGoCityPlaces extends StatefulWidget {
  const BaeGoCityPlaces({super.key, required this.city, required this.onPlanDestination});
  final String city;
  final ValueChanged<String> onPlanDestination;

  @override
  State<BaeGoCityPlaces> createState() => _BaeGoCityPlacesState();
}

class _BaeGoCityPlacesState extends State<BaeGoCityPlaces> {
  late Future<Map<String, dynamic>> _future;
  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<Map<String, dynamic>> _load() async {
    final uri = Uri.parse('$kApiBase/explore/recommendations').replace(
      queryParameters: {'city': widget.city, 'limit_per_group': '15'},
    );
    final res = await http.get(uri).timeout(const Duration(seconds: 25));
    if (res.statusCode != 200) {
      throw Exception('無法載入推薦景點（HTTP ${res.statusCode}）。請確認後端已更新並重新啟動。');
    }
    return Map<String, dynamic>.from(jsonDecode(utf8.decode(res.bodyBytes)) as Map);
  }

  void _reload() => setState(() => _future = _load());

  Widget _placeCard(Map<String, dynamic> place) {
    final rawImage = (place['image_url'] ?? '').toString();
    final imageOk = rawImage.startsWith('https://') || rawImage.startsWith('http://');
    final name = (place['name'] ?? '').toString();
    final area = (place['district'] ?? '').toString();
    final desc = (place['description'] ?? '').toString().trim();
    return Container(
      width: 240,
      decoration: BoxDecoration(color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: const Color(0xFFE9E8F0))),
      clipBehavior: Clip.antiAlias,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        SizedBox(
  height: 130,
  width: double.infinity,
  child: imageOk
      ? Image.network(
          resolveImageUrl(rawImage),
          fit: BoxFit.cover,
          errorBuilder: (_, __, ___) => const Center(
            child: Icon(Icons.photo_outlined, color: Color(0xFF232C4B)),
          ),
        )
      : const Center(
          child: Icon(Icons.photo_outlined, color: Color(0xFF232C4B)),
        ),
),

        Padding(padding: const EdgeInsets.fromLTRB(12, 12, 12, 10),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(name, maxLines: 2, overflow: TextOverflow.ellipsis,
              style: const TextStyle(color: _navy, fontWeight: FontWeight.w800, fontSize: 15)),
            if (area.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(area, style: const TextStyle(color: Color(0xFF86889A), fontSize: 12)),
            ],
            const SizedBox(height: 6),
            Text(desc.isEmpty ? '地點介紹資料待補充，出發前請確認營業資訊。' : desc,
              maxLines: 3, overflow: TextOverflow.ellipsis,
              style: const TextStyle(color: Color(0xFF626B7B), fontSize: 12, height: 1.4)),
            const SizedBox(height: 8),
            AnimatedBuilder(
              animation: BaeGoWishList.instance,
              builder: (context, _) {
                final id = '${place['id'] ?? ''}';
                final isSaved = BaeGoWishList.instance.has(id);
                return OutlinedButton.icon(
                  onPressed: id.isEmpty ? null : () async {
                    await BaeGoWishList.instance.toggle(BaeGoWishPlace(
                      id: id, name: name,
                      city: '${place['city'] ?? widget.city}',
                      category: '${place['category'] ?? ''}',
                      address: '${place['address'] ?? ''}',
                    ));
                  },
                  icon: Icon(isSaved ? Icons.favorite : Icons.favorite_border, size: 16),
                  label: Text(isSaved ? '已加入想去清單' : '加入想去清單'),
                );
              },
            ),
          ])),
      ]),
    );
  }

  Widget _noImage() => Container(
    color: const Color(0xFFF0EEF6),
    alignment: Alignment.center,
    child: const Column(mainAxisSize: MainAxisSize.min, children: [
      Icon(Icons.landscape_outlined, color: Color(0xFF9B95AD), size: 29),
      SizedBox(height: 6),
      Text('暫無實景照片', style: TextStyle(fontSize: 12, color: Color(0xFF7B7789))),
    ]),
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFFAF9FD),
    appBar: AppBar(title: Text('${widget.city}｜景點與美食')),
    body: FutureBuilder<Map<String, dynamic>>(
      future: _future,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.hasError) {
          return Center(child: Padding(padding: const EdgeInsets.all(24),
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Text('${snapshot.error}', textAlign: TextAlign.center),
              const SizedBox(height: 14),
              FilledButton(onPressed: _reload, child: const Text('重新載入')),
            ])));
        }
        final body = snapshot.data!;
        final groups = Map<String, dynamic>.from(body['groups'] as Map);
        return ListView(padding: const EdgeInsets.fromLTRB(18, 20, 18, 40), children: [
          Text('探索 ${widget.city} 的更多可能',
            style: const TextStyle(color: _navy, fontSize: 24, fontWeight: FontWeight.w800)),
          const SizedBox(height: 8),
          const Text('真實資料庫景點、在地美食與咖啡甜點；左右滑動查看更多。',
            style: TextStyle(color: Color(0xFF747C90))),
          const SizedBox(height: 10),
          Text((body['note'] ?? '').toString(),
            style: const TextStyle(color: Color(0xFF8A8EA0), fontSize: 12)),
          for (final entry in groups.entries) ...[
            const SizedBox(height: 28),
            Text(entry.key, style: const TextStyle(color: _navy, fontSize: 20, fontWeight: FontWeight.w800)),
            const SizedBox(height: 12),
            if ((entry.value as List).isEmpty)
              const Text('目前資料庫尚未收錄這類地點。', style: TextStyle(color: Color(0xFF8A8EA0)))
            else
              SizedBox(height: 336, child: ListView.separated(
                scrollDirection: Axis.horizontal,
                itemCount: (entry.value as List).length,
                separatorBuilder: (_, __) => const SizedBox(width: 12),
                itemBuilder: (context, index) => _placeCard(
                  Map<String, dynamic>.from((entry.value as List)[index] as Map)),
              )),
          ],
        ]);
      },
    ),
  );
}
