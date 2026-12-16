import 'baego_topic_guide.dart';
import 'baego_city_places.dart';
import 'package:material_ui/material_ui.dart';
import 'baego_shell.dart';


// 照片來自 Wikimedia Commons 真實攝影，請見 PHOTO_CREDITS.txt。
// 需要網路連線；無法取得時顯示中性色塊，不以 AI 圖片替代。
const _navy = Color(0xFF25304C);
const _muted = Color(0xFF7C8292);
const _accent = Color(0xFF7561BF);

class BaeGoArea {
  const BaeGoArea(this.name, this.intro, this.detail, this.highlights, this.query);
  final String name, intro, detail, query;
  final List<String> highlights;
}

class BaeGoCity {
  const BaeGoCity(this.name, this.headline, this.overview, this.photoFile,
      this.credit, this.areas);
  final String name, headline, overview, photoFile, credit;
  final List<BaeGoArea> areas;
}

const baegoCities = <BaeGoCity>[
  BaeGoCity('台北', '老街與現代城市的交會',
    '從大稻埕的老屋街廓、中山的選物店與咖啡空間，到信義的展覽與都會風景。可以搭捷運穿梭不同街區，也可以留一個下午慢慢走，觀察台北不同的生活節奏。',
    'Dadaocheng, Taipei - Dadaocheng5109.jpg', 'CC0 / Lumoplank', [
      BaeGoArea('大稻埕', '迪化街、茶行與老屋街廓',
        '適合喜歡懷舊街景的人。白天可以沿著迪化街認識布行、茶行與老宅，順路到大稻埕碼頭感受河岸風景；街區小店與部分展覽空間值得慢慢逛。',
        ['迪化街', '大稻埕碼頭', '老屋咖啡'], '大稻埕'),
      BaeGoArea('中山', '咖啡、書店與設計選物',
        '從捷運中山站周圍的巷弄開始，挑一間喜歡的咖啡館，穿梭書店與小型選物店。適合想逛街卻不想一直待在大型百貨的人。',
        ['赤峰街', '書店與選物', '巷弄散步'], '台北市中山區'),
      BaeGoArea('信義', '展覽、建築與城市夜景',
        '適合把文化展演和都會散步排在一起。白天可以留意展覽資訊，傍晚到信義商圈附近走走，晚上感受熱鬧的城市燈光。',
        ['信義商圈', '松山文創園區', '城市夜景'], '台北市信義區'),
    ]),
  BaeGoCity('台中', '在藝文與綠地之間慢慢走',
    '台中很適合安排半日到一日的街區旅行。草悟道串起綠地與文化空間，審計新村有文創小店和咖啡選擇，逢甲則適合把美食安排在傍晚或晚上。',
    'Calligraphy Greenway Square.jpg', '台中市政府 / Wikimedia Commons', [
      BaeGoArea('草悟道', '綠地、藝文與午後散步',
        '沿著草悟道散步可以串起公園與周邊藝文據點。想把步調放慢，這裡適合安排展覽、簡單用餐和一段不趕路的散步。',
        ['草悟道', '國立臺灣美術館', '勤美周邊'], '台中市草悟道'),
      BaeGoArea('審計新村', '老宿舍裡的創意小店',
        '由舊宿舍空間轉型的聚落，有小型品牌、文創商品與咖啡選項。適合短時間探索，也很容易和草悟道周邊串成半日散策。',
        ['審計新村', '文創選物', '特色咖啡'], '台中市審計新村'),
      BaeGoArea('逢甲', '在地小吃與夜間商圈',
        '適合把晚餐變成一段邊走邊吃的旅行。不同攤商與商店更新速度快，建議事先確認營業時間，並避開人潮最密集的時段。',
        ['逢甲夜市', '街頭美食', '夜間購物'], '台中市逢甲夜市'),
    ]),
  BaeGoCity('台南', '把時間留給街巷與小吃',
    '台南的魅力常藏在步行距離不長的巷弄裡。從老街、廟宇與古蹟出發，穿插一間甜點店或傳統小吃，讓半日行程有歷史故事，也有日常生活的味道。',
    'Shennong Street, Tainan - TainanShennong5495.jpg', 'CC0 / Lumoplank', [
      BaeGoArea('神農街', '老屋立面與巷弄風景',
        '狹窄街道保存了老街的尺度與傳統建築細節。適合慢慢觀察木門窗、店家招牌和小型藝文空間，附近也有在地小吃可串連。',
        ['神農街', '海安路周邊', '老屋小店'], '台南市神農街'),
      BaeGoArea('安平', '古蹟、港灣與老街',
        '想體會台南的歷史可以從安平開始，安排古堡與街區步行，再探索附近小吃。白天比較適合戶外走讀，夏季需留意高溫。',
        ['安平古堡', '安平老街', '港灣散步'], '台南市安平老街'),
      BaeGoArea('中西區', '古蹟之間的在地尋味',
        '中西區聚集不少歷史場域、特色店家與傳統餐飲，很適合用步行搭配短程交通，安排不同口味和文化空間。',
        ['赤崁樓', '國華街周邊', '古蹟與甜點'], '台南市中西區'),
    ]),
  BaeGoCity('高雄', '沿著港灣與海風探索',
    '高雄有開闊的港灣尺度，也有適合步行的老城街區。可以以駁二藝術特區為中心串起鹽埕，再利用渡輪前往旗津，安排不一樣的海港旅行。',
    '202407 Penglai warehouses, Pier-2 Art Center, Kaohsiung.jpg', 'Jonashtand / Wikimedia Commons', [
      BaeGoArea('駁二', '舊倉庫改造的藝文空間',
        '走進港邊的老倉庫群，看展覽、裝置藝術與不同主題活動。沿線有輕軌站，適合搭配鹽埕周邊一起安排。',
        ['駁二藝術特區', '港邊散步', '輕軌'], '高雄市駁二藝術特區'),
      BaeGoArea('旗津', '搭渡輪去看海',
        '以港灣、海岸與小吃為特色。可以搭渡輪前往，安排單車或沿海步行，天氣好時留時間看海與夕陽。',
        ['旗津海岸', '渡輪', '海景小吃'], '高雄市旗津區'),
      BaeGoArea('鹽埕', '舊城商行與咖啡散步',
        '鹽埕保有不少老城風貌，適合從老店、小吃與巷弄出發，串聯駁二，走出兼有歷史與新潮的路線。',
        ['鹽埕老街', '傳統小吃', '特色咖啡'], '高雄市鹽埕區'),
    ]),
  BaeGoCity('花蓮', '把視線交給山海',
    '花蓮適合走訪海岸景觀，也適合在市區找間店坐下。旅行時間不必塞滿景點，留點空白給海風、街景與在地飲食。天候與交通狀況出發前需另外確認。',
    'QIXINGTAN beach taiwan.jpg', 'Mamtapawar512 / CC BY-SA 4.0', [
      BaeGoArea('七星潭', '海風、礫石灘與遠方山景',
        '海岸地形與太平洋景色是主要特色。適合看海、散步與拍照，但海象可能多變，不建議在浪大時靠近海水。',
        ['七星潭', '海岸步道', '山海風景'], '花蓮縣七星潭'),
      BaeGoArea('花蓮市區', '慢逛小店與品嘗在地飲食',
        '不想長途移動時，可以在市區安排咖啡、小吃與文化空間，作為海岸行程的輕鬆起點或終點。',
        ['市區散策', '在地餐飲', '文創空間'], '花蓮市'),
    ]),
  BaeGoCity('宜蘭', '溫泉、田野與海岸日常',
    '宜蘭從礁溪的溫泉街到頭城的海岸風景，各有不同步調。想放鬆可以選擇泡湯與散步，想探索可以前往老街與海岸；雨天也有室內替代行程。',
    '礁溪溫泉公園足湯.jpg', 'Wikimedia Commons / 原作者請見來源頁', [
      BaeGoArea('礁溪', '溫泉小鎮與放鬆慢遊',
        '礁溪以溫泉與散步為特色，適合安排泡湯、咖啡或短時間的街區遊覽。若要泡湯，記得另外確認場館收費與開放資訊。',
        ['礁溪溫泉', '湯圍溝周邊', '慢步調'], '宜蘭縣礁溪鄉'),
      BaeGoArea('頭城', '老街、海景與地方記憶',
        '在頭城可以把老街歷史與海岸景觀排成一天旅行，視天氣選擇戶外散步或室內文化空間。',
        ['頭城老街', '海岸風景', '在地小吃'], '宜蘭縣頭城鎮'),
    ]),
  BaeGoCity('新北', '山城老街與河岸旅行', '從淡水河岸到九份山城，新北的旅行有不同地形與生活景觀。', '2019-09-20 Jiufen Old Street.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('淡水', '河岸風景與老街', '沿淡水老街漫步看河口風景，傍晚可以安排夕陽與在地小吃。', ['淡水老街', '淡水河岸', '漁人碼頭'], '新北淡水'),
      BaeGoArea('九份', '山城階梯與茶館', '從山城老街體會礦業聚落歷史，注意假日人潮與階梯路線。', ['九份老街', '山城茶館', '金瓜石'], '新北九份'),
    ]),
  BaeGoCity('基隆', '港都小吃與海岸', '基隆有廟口小吃、港口城市風景與近郊海岸。', 'Keelung - Keelung4838.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('仁愛區', '廟口與港都日常', '從基隆港周邊出發，探訪廟口美食與市場老店。', ['基隆廟口', '基隆港', '在地小吃'], '基隆仁愛區'),
      BaeGoArea('和平島', '海岸地景與散步', '海岸侵蝕地形值得觀察，需確認園區開放及天氣。', ['和平島地質公園', '海岸散步', '港口風景'], '基隆和平島'),
    ]),
  BaeGoCity('桃園', '埤塘景觀與老街文化', '桃園從大溪老街、客家聚落到埤塘，各區具有不同的旅行特色。', '20260215 Daxi Old Street 01.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('大溪', '木藝與歷史街區', '適合認識老街立面與木器文化，並走訪當地小吃。', ['大溪老街', '木藝', '豆干小吃'], '桃園大溪'),
      BaeGoArea('中壢', '米干與街區小吃', '可以從忠貞市場周邊探索滇緬飲食與地方市場。', ['忠貞市場', '米干', '街區散步'], '桃園中壢'),
    ]),
  BaeGoCity('新竹市', '城隍廟與城市散步', '新竹市適合結合舊城歷史、在地小吃與沿海景觀。', 'View of Hsinchu City East Gate and surroundings.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('舊城區', '古城與廟口飲食', '從城隍廟附近走訪老街，尋找米粉、貢丸與傳統點心。', ['新竹城隍廟', '舊城區', '在地小吃'], '新竹市舊城區'),
      BaeGoArea('香山', '海岸與自然觀察', '香山濕地適合在適當潮汐時看海岸生態。', ['香山濕地', '海岸步道', '夕照'], '新竹市香山'),
    ]),
  BaeGoCity('新竹縣', '客家老街與山林', '新竹縣融合客家飲食、古蹟與山林景致。', '北埔老街與北埔慈天宮.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('北埔', '客家茶香與老街', '走訪北埔老街、傳統建築與擂茶文化。', ['北埔老街', '客家擂茶', '老街建築'], '新竹縣北埔'),
      BaeGoArea('內灣', '鐵道與山城', '內灣老街及鐵道景觀適合安排半日遊。', ['內灣老街', '內灣車站', '山城散步'], '新竹縣內灣'),
    ]),
  BaeGoCity('苗栗', '山線鐵道與客庄', '苗栗有三義木雕、勝興車站和客家聚落風景。', 'Shengxing Station 2010-06-02.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('三義', '木雕與舊山線', '可以安排勝興車站、木雕街區與鐵道文化。', ['勝興車站', '三義木雕', '龍騰斷橋'], '苗栗三義'),
      BaeGoArea('南庄', '山城桂花巷', '走入南庄老街，體驗客庄小吃與山城氣氛。', ['南庄老街', '桂花巷', '客家小吃'], '苗栗南庄'),
    ]),
  BaeGoCity('彰化', '古城、鹿港與傳統味', '從鹿港古街到彰化市古蹟，適合安排歷史與小吃行程。', '鹿港老街.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('鹿港', '老屋巷弄與傳統工藝', '在鹿港老街認識寺廟、老建築與傳統糕點。', ['鹿港老街', '天后宮', '傳統糕點'], '彰化鹿港'),
      BaeGoArea('彰化市', '扇形車庫與古城', '探索鐵道遺產與城區歷史街景。', ['彰化扇形車庫', '八卦山', '老城小吃'], '彰化彰化市'),
    ]),
  BaeGoCity('南投', '日月潭與山城', '南投結合湖泊、茶文化、森林與小鎮街景。', 'Sun Moon Lake, Taiwan.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('魚池', '日月潭湖景', '搭配環湖散步、搭船或單車，依天候安排。', ['日月潭', '向山遊客中心', '湖畔風景'], '南投魚池'),
      BaeGoArea('埔里', '小鎮飲食與文化', '從埔里市區探索地方風味與周邊文化據點。', ['埔里小鎮', '地方小吃', '造紙文化'], '南投埔里'),
    ]),
  BaeGoCity('雲林', '廟宇、老街與田野', '雲林的虎尾與北港兼具製糖歷史、信仰與地方飲食。', 'Chaotian Temple (北港朝天宮), Beigang Township, Yunlin County (Taiwan).jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('虎尾', '糖廠記憶與老街', '在虎尾感受糖業文化與老屋街區。', ['虎尾糖廠', '虎尾老街', '地方小吃'], '雲林虎尾'),
      BaeGoArea('北港', '信仰與傳統糕餅', '走訪朝天宮周邊與傳統街道，認識地方飲食。', ['北港朝天宮', '老街糕餅', '廟埕文化'], '雲林北港'),
    ]),
  BaeGoCity('嘉義市', '木都、火雞肉飯與美術', '嘉義市以檜木建築、城市博物館及在地飲食受到喜愛。', '202607 Hinoki Village 01.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('市中心', '火雞肉飯與舊城', '把在地美食與文化路街區排成步行路線。', ['火雞肉飯', '文化路夜市', '舊城散步'], '嘉義市市中心'),
      BaeGoArea('檜意森活村', '林業城市記憶', '探索木造建築與嘉義林業歷史。', ['檜意森活村', '阿里山森林鐵路', '林業文化'], '嘉義市檜意森活村'),
    ]),
  BaeGoCity('嘉義縣', '阿里山與沿海聚落', '嘉義縣有阿里山森林、梅山山城以及布袋海景。', 'Alishan National Scenic Area, Tourism Administration 1.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('阿里山', '高山森林與鐵道', '安排森林步道、鐵道景觀；出發前確認交通與園區公告。', ['阿里山國家森林遊樂區', '森林鐵路', '高山景色'], '嘉義縣阿里山'),
      BaeGoArea('布袋', '漁港與海風', '探索漁港、海景與地方海鮮文化。', ['布袋漁港', '海景', '在地海味'], '嘉義縣布袋'),
    ]),
  BaeGoCity('屏東', '海岸、老城與南國慢遊', '從恆春半島到東港，屏東適合自然風景和地方飲食旅程。', '2013-03-06 Kenting.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('恆春', '古城與南國街景', '認識恆春城門與街區，安排當地小吃。', ['恆春古城', '老街小吃', '南國風景'], '屏東恆春'),
      BaeGoArea('東港', '漁港與海味', '可以從東港市場與漁港認識地方飲食。', ['東港漁港', '海鮮', '地方市場'], '屏東東港'),
    ]),
  BaeGoCity('台東', '山海慢旅與市區文化', '台東適合從市區散策延伸到海岸與縱谷。', '台東鐵道藝術村.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('台東市', '文化聚落與夜市', '探索鐵花周邊、原創聚落與在地夜市；夜市需確認營業日。', ['鐵花新聚落', '台東觀光夜市', '在地小吃'], '台東台東市'),
      BaeGoArea('成功', '東海岸風景', '沿東海岸欣賞海景與漁港風光，留意移動距離。', ['成功漁港', '東海岸', '海景散步'], '台東成功'),
    ]),
  BaeGoCity('澎湖', '海灣聚落與島嶼風景', '澎湖以玄武岩地形、沙灘和傳統聚落聞名。', 'Penghu Tianhou Temple 澎湖天后宮.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('馬公', '老街與海港日常', '從中央老街認識聚落建築、地方飲食與港灣。', ['中央老街', '天后宮', '港灣散策'], '澎湖馬公'),
      BaeGoArea('湖西', '沙灘與玄武岩', '以自然地景為主，行前確認季風與交通。', ['沙灘', '玄武岩', '海岸風景'], '澎湖湖西'),
    ]),
  BaeGoCity('金門', '閩式聚落與戰地記憶', '金門適合以傳統聚落、戰地史蹟和在地飲食為主題。', 'Juguang Tower 20180727.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('金城', '老街與傳統建築', '走進莒光樓周邊與金城街區，體驗地方小吃。', ['金城老街', '莒光樓', '金門小吃'], '金門金城'),
      BaeGoArea('金湖', '戰地史蹟與湖景', '從景點認識金門戰地歷史和地理環境。', ['太武山', '戰地文化', '湖景'], '金門金湖'),
    ]),
  BaeGoCity('連江', '馬祖石屋與海島文化', '馬祖的閩東石屋、海景與夜間藍眼淚季節值得認識。', 'Qinbi Village 2024-09-11.jpg', 'Wikimedia Commons，請見照片來源及授權檔', [
      BaeGoArea('南竿', '閩東聚落與海景', '探索芹壁以外的南竿聚落，留意島際交通安排。', ['津沙聚落', '馬祖酒廠', '海岸風光'], '連江南竿'),
      BaeGoArea('北竿', '石頭聚落與海岸', '芹壁聚落建築與海岸是北竿代表風貌。', ['芹壁聚落', '海島建築', '海景'], '連江北竿'),
    ]),
];

class BaeGoDiscoveryHome extends StatelessWidget {
  const BaeGoDiscoveryHome({super.key, required this.onStartPlanning, required this.onPlanDestination});
  final VoidCallback onStartPlanning;
  final ValueChanged<String> onPlanDestination;

  static Widget _photoPlaceholder() => const ColoredBox(
    color: Color(0xFFE9E8F3),
    child: Center(child: Icon(Icons.landscape_outlined,
      size: 55, color: Color(0xFF7561BF))),
  );

  static String _assetPathFor(String filename, {String? city}) {
  if (filename == "首頁" || filename == "首頁.jpg") {
    return "assets/images/首頁.jpg";
  }
  final raw = (city != null && city.trim().isNotEmpty)
      ? city.trim()
      : filename.split("/").last.split(".").first.trim();
  final normalized = raw.replaceAll("臺", "台");
  const pngCities = {"台南", "宜蘭", "新北"};
  if (normalized.isEmpty) {
    return "assets/images/首頁.jpg";
  }
  final ext = pngCities.contains(normalized) ? "png" : "jpg";
  return "assets/images/$normalized.$ext";
}

static Widget _gradientFallback({String? city}) => Container(
  decoration: const BoxDecoration(
    gradient: LinearGradient(
      colors: [Color(0xFF232C4B), Color(0xFF4A5C8A)],
      begin: Alignment.topLeft,
      end: Alignment.bottomRight,
    ),
  ),
  alignment: Alignment.center,
  child: Column(
    mainAxisSize: MainAxisSize.min,
    children: [
      const Icon(Icons.landscape_rounded, color: Colors.white70, size: 32),
      if (city != null && city.isNotEmpty) ...[
        const SizedBox(height: 6),
        Text(
          city,
          style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700),
        ),
      ],
    ],
  ),
);

static Widget _loadImage(String url, {String? city, String? filename}) => Image.asset(
  _assetPathFor(filename ?? url, city: city),
  fit: BoxFit.cover,
  errorBuilder: (_, __, ___) => _gradientFallback(city: city),
);

static Widget photo(String filename, {String? city}) {
  return _loadImage(filename, city: city, filename: filename);
}

  @override
  Widget build(BuildContext context) => Container(
    color: const Color(0xFFFAF9FC),
    child: Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 1150),
      child: ListView(padding: const EdgeInsets.fromLTRB(20, 22, 20, 35), children: [
        const Text('BaeGo 陪走', style: TextStyle(fontSize: 28,
            fontWeight: FontWeight.w800, color: _navy)),
        const SizedBox(height: 5),
        const Text('找到喜歡的地方，走進城市的日常。', style: TextStyle(color: _muted)),
        const SizedBox(height: 22),
        ClipRRect(borderRadius: BorderRadius.circular(22), child: SizedBox(height: 280,
          child: Stack(children: [
            Positioned.fill(child: photo('首頁.jpg')),
            Positioned.fill(child: DecoratedBox(decoration: BoxDecoration(gradient:
              LinearGradient(colors: [const Color(0xDD17233B), const Color(0x0017233B)],
                begin: Alignment.centerLeft, end: Alignment.centerRight)))),
            Positioned(left: 24, top: 26, right: 15, bottom: 23,
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                const Text('DISCOVER TAIWAN', style: TextStyle(color: Color(0xFFE2D7FF),
                  letterSpacing: 1.6, fontSize: 11, fontWeight: FontWeight.w700)),
                const SizedBox(height: 12),
                const Text('還沒想好去哪？', style: TextStyle(color: Colors.white,
                  fontSize: 29, fontWeight: FontWeight.w800)),
                const SizedBox(height: 9),
                const Text('從喜歡的城市開始，\n慢慢發現沿途的風景。',
                  style: TextStyle(color: Colors.white, height: 1.5)),
                const Spacer(),
                Align(alignment: Alignment.centerLeft, child: FilledButton.icon(
                  onPressed: onStartPlanning, icon: const Icon(Icons.arrow_forward),
                  label: const Text('開始規劃旅行'),
                  style: FilledButton.styleFrom(backgroundColor: Colors.white,
                    foregroundColor: _navy))),
              ])),
          ]))),
        const SizedBox(height: 28),
        const Text('從哪座城市開始？', style: TextStyle(fontSize: 22,
          fontWeight: FontWeight.w800, color: _navy)),
        const SizedBox(height: 5),
        const Text('點擊城市卡片，深入認識街區與在地提案', style: TextStyle(color: _muted)),
        const SizedBox(height: 16),
        SizedBox(height: 288, child: ListView.separated(
          scrollDirection: Axis.horizontal, itemCount: baegoCities.length,
          separatorBuilder: (_, __) => const SizedBox(width: 14),
          itemBuilder: (context, index) {
            final city = baegoCities[index];
            return SizedBox(width: 240, child: Material(
              color: Colors.white, borderRadius: BorderRadius.circular(18),
              clipBehavior: Clip.antiAlias,
              child: InkWell(onTap: () => Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => BaeGoCityDetail(
                  city: city, onPlanDestination: onPlanDestination))),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  SizedBox(height: 157, width: double.infinity, child: photo(city.photoFile, city: city.name)),
                  Padding(padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(city.name, style: const TextStyle(color: _navy,
                        fontSize: 19, fontWeight: FontWeight.w800)),
                      const SizedBox(height: 4),
                      Text(city.headline, style: const TextStyle(fontSize: 12, color: _navy)),
                      const SizedBox(height: 13),
                      const Row(children: [Text('探索城市', style: TextStyle(
                        color: _accent, fontWeight: FontWeight.w700, fontSize: 12)),
                        SizedBox(width: 4), Icon(Icons.arrow_forward, color: _accent, size: 15)]),
                    ])),
                ])),
            ));
          },
        )),
        const SizedBox(height: 23),
        const Text('讓 BaeGo 幫你安排下一站', style: TextStyle(fontSize: 19,
          fontWeight: FontWeight.w700, color: _navy)),
        const SizedBox(height: 9),
        const Text('想從某個城市出發，或還不確定想去哪裡，都可以在規劃頁設定偏好、交通、時間與預算。',
          style: TextStyle(color: _muted, height: 1.5)),
        const SizedBox(height: 14),
        Align(alignment: Alignment.centerLeft, child: OutlinedButton.icon(
          onPressed: onStartPlanning, icon: const Icon(Icons.route_outlined),
          label: const Text('前往旅行規劃'))),
      ]),
    )));
}

class BaeGoCityDetail extends StatefulWidget {
  const BaeGoCityDetail({super.key, required this.city, required this.onPlanDestination});
  final BaeGoCity city;
  final ValueChanged<String> onPlanDestination;
  @override
  State<BaeGoCityDetail> createState() => _BaeGoCityDetailState();
}

class _BaeGoCityDetailState extends State<BaeGoCityDetail> {
  final PageController _controller = PageController(viewportFraction: .92);
  int _current = 0;

  @override
  void dispose() { _controller.dispose(); super.dispose(); }

  void _choose(String destination) {
    Navigator.of(context).popUntil((route) => route.isFirst);
    widget.onPlanDestination(destination);
  }

  @override
  Widget build(BuildContext context) {
    final city = widget.city;
    return Scaffold(
      backgroundColor: const Color(0xFFFAF9FC),
      appBar: AppBar(title: Text('${city.name}｜城市探索')),
      body: Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 950),
        child: ListView(padding: const EdgeInsets.fromLTRB(18, 16, 18, 35), children: [
          ClipRRect(borderRadius: BorderRadius.circular(20), child: SizedBox(
            height: 235, width: double.infinity, child: BaeGoDiscoveryHome.photo(city.photoFile, city: city.name))),
          const SizedBox(height: 19),
          Text(city.headline, style: const TextStyle(fontWeight: FontWeight.w800,
            color: _navy, fontSize: 26)),
          const SizedBox(height: 11),
          Text(city.overview, style: const TextStyle(color: _navy, height: 1.8, fontSize: 15)),
          const SizedBox(height: 23),
          Text('走進 ${city.name} 的不同街區', style: const TextStyle(fontSize: 20,
            color: _navy, fontWeight: FontWeight.w800)),
          const SizedBox(height: 5),
          const Text('左右滑動選擇街區，點擊卡片可閱讀完整介紹',
            style: TextStyle(color: _muted, fontSize: 12)),
          const SizedBox(height: 14),
          SizedBox(height: 255, child: PageView.builder(
            controller: _controller, itemCount: city.areas.length,
            onPageChanged: (v) => setState(() => _current = v),
            itemBuilder: (context, index) {
              final area = city.areas[index];
              return Padding(padding: const EdgeInsets.only(right: 10), child: Material(
                color: Colors.white, borderRadius: BorderRadius.circular(20),
                child: InkWell(borderRadius: BorderRadius.circular(20), onTap: () =>
                  Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) =>
                    BaeGoAreaDetail(city: city, area: area, onPlanDestination: widget.onPlanDestination))),
                  child: Padding(padding: const EdgeInsets.all(20),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('0${index + 1} / ${city.name}', style: const TextStyle(
                        color: _accent, fontWeight: FontWeight.w700, letterSpacing: 1)),
                      const SizedBox(height: 12),
                      Text(area.name, style: const TextStyle(color: _navy,
                        fontWeight: FontWeight.w800, fontSize: 24)),
                      const SizedBox(height: 11),
                      Text(area.detail, maxLines: 4, overflow: TextOverflow.ellipsis,
                        style: const TextStyle(color: _muted, height: 1.6)),
                      const Spacer(),
                      const Row(children: [Text('閱讀街區介紹', style: TextStyle(
                        fontWeight: FontWeight.w700, color: _accent)),
                        SizedBox(width: 6), Icon(Icons.arrow_forward, size: 16, color: _accent)]),
                    ])),
                ),
              ));
            })),
          const SizedBox(height: 13),
          Center(child: Text('${_current + 1} / ${city.areas.length}  ·  左右滑動',
            style: const TextStyle(color: _muted))),
          const SizedBox(height: 20),
          OutlinedButton.icon(
            onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(
              builder: (_) => BaeGoCityPlaces(city: city.name,
                onPlanDestination: widget.onPlanDestination))),
            icon: const Icon(Icons.explore_outlined),
            label: Text('查看更多${city.name}景點、美食與咖啡甜點'),
          ),
          const SizedBox(height: 12),
          FilledButton.icon(onPressed: () => _choose(city.name),
            icon: const Icon(Icons.route_outlined),
            label: Text('規劃 ${city.name} 旅行')),
          const SizedBox(height: 15),
          Text(city.photoFile.isEmpty
            ? '照片來自 Wikimedia Commons 搜尋結果；請依各圖檔頁面確認作者與授權。'
            : '攝影來源：${city.credit}。詳細授權與原始頁面請見 PHOTO_CREDITS.txt。',
            style: const TextStyle(fontSize: 11, color: _muted)),
        ]))),
    );
  }
}

class BaeGoAreaDetail extends StatelessWidget {
  const BaeGoAreaDetail({super.key, required this.city,
    required this.area, required this.onPlanDestination});
  final BaeGoCity city;
  final BaeGoArea area;
  final ValueChanged<String> onPlanDestination;

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFFAF9FC),
    appBar: AppBar(title: Text('${city.name}・${area.name}')),
    body: Center(child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 760),
      child: ListView(padding: const EdgeInsets.all(22), children: [
        Text(area.name, style: const TextStyle(fontSize: 30, color: _navy,
          fontWeight: FontWeight.w800)),
        const SizedBox(height: 6),
        Text(area.intro, style: const TextStyle(color: _muted)),
        const SizedBox(height: 20),
        ClipRRect(borderRadius: BorderRadius.circular(20), child: SizedBox(height: 215,
          child: BaeGoDiscoveryHome.photo(city.photoFile, city: city.name))),
        const SizedBox(height: 7),
        const Text('城市代表照片（非此街區專屬照片）',
          style: TextStyle(fontSize: 11, color: _muted)),
        const SizedBox(height: 25),
        const Text('為什麼值得來？', style: TextStyle(fontSize: 19,
          color: _navy, fontWeight: FontWeight.w800)),
        const SizedBox(height: 10),
        Text(area.detail, style: const TextStyle(color: _navy, height: 1.85)),
        const SizedBox(height: 25),
        const Text('從這些主題開始探索', style: TextStyle(fontSize: 19,
          color: _navy, fontWeight: FontWeight.w800)),
        const SizedBox(height: 12),
        Wrap(spacing: 9, runSpacing: 9, children: [
          for (final item in area.highlights)
            ActionChip(
              label: Text(item),
              avatar: const Icon(Icons.open_in_new, size: 16),
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(builder: (_) => BaeGoTopicGuide(
                  city: city.name, area: area.name, topic: item,
                  areaDescription: area.detail,
                  onPlanDestination: (place) {
                    Navigator.of(context).popUntil((route) => route.isFirst);
                    onPlanDestination(place);
                  }))),
            ),
        ]),
        const SizedBox(height: 24),
        OutlinedButton.icon(onPressed: () => Navigator.of(context).push(
          MaterialPageRoute<void>(builder: (_) => BaeGoCityPlaces(
            city: city.name, onPlanDestination: onPlanDestination))),
          icon: const Icon(Icons.storefront_outlined),
          label: const Text('查看更多在地景點與美食')),
        const SizedBox(height: 14),
        FilledButton.icon(onPressed: () {
          Navigator.of(context).popUntil((route) => route.isFirst);
          onPlanDestination(area.query);
        }, icon: const Icon(Icons.route_outlined),
          label: Text('以${area.name}為目的地規劃')),
        const SizedBox(height: 12),
        const Text('點開主題可閱讀街區介紹、查看地圖與相關連結；下方「查看更多」才是資料庫景點列表。\n景點營業時間、交通與實際行程以規劃結果及現場資訊為準。',
          style: TextStyle(color: _muted, fontSize: 12)),
      ]))),
  );
}
