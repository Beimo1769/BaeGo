import 'package:material_ui/material_ui.dart';

/// 適用於 BaeGo 規劃頁的無 Emoji、多選旅行偏好元件。
class BaeGoPreferencePicker extends StatefulWidget {
  const BaeGoPreferencePicker({
    super.key,
    required this.selected,
    required this.onChanged,
  });

  final Set<String> selected;
  final ValueChanged<Set<String>> onChanged;

  @override
  State<BaeGoPreferencePicker> createState() => _BaeGoPreferencePickerState();
}

class _BaeGoPreferencePickerState extends State<BaeGoPreferencePicker> {
  bool expanded = false;

  static const groups = <String, Map<String, String>>{
    '吃喝探索': {
      '咖啡廳': '咖啡廳', '甜點': '甜點',
      '美食': '在地美食', '早午餐': '早午餐',
    },
    '文化與城市': {
      '室內展覽': '藝文展覽', '歷史古蹟': '歷史街區',
      '逛街購物': '購物選物', '拍照景點': '攝影景點',
    },
    '自然景色': {
      '戶外散步': '公園綠地', '海景': '海岸風景',
      '山景步道': '山林步道', '夕陽夜景': '夕陽夜景',
    },
    '旅行步調': {
      '慢遊放鬆': '慢步調', '浪漫約會': '浪漫約會',
      '新奇體驗': '新奇體驗', '親子友善': '親子出遊',
    },
  };

  void toggle(String key) {
    final next = Set<String>.from(widget.selected);
    if (!next.add(key)) next.remove(key);
    widget.onChanged(next);
  }

  @override
  Widget build(BuildContext context) {
    final entries = groups.entries.toList();
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const Text('這趟旅行，想要什麼感覺？',
          style: TextStyle(fontWeight: FontWeight.w800, fontSize: 21,
              color: Color(0xFF24304A))),
      const SizedBox(height: 5),
      const Text('從喜歡的體驗開始，可以選擇多個偏好。',
          style: TextStyle(fontSize: 13, color: Color(0xFF7D8495))),
      const SizedBox(height: 20),
      ...entries.take(expanded ? entries.length : 2).map((group) => Padding(
        padding: const EdgeInsets.only(bottom: 20),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(group.key, style: const TextStyle(fontSize: 14,
              fontWeight: FontWeight.w700, color: Color(0xFF24304A))),
          const SizedBox(height: 10),
          Wrap(spacing: 9, runSpacing: 10,
            children: group.value.entries.map((item) {
              final active = widget.selected.contains(item.key);
              return FilterChip(
                label: Text(item.value),
                selected: active,
                onSelected: (_) => toggle(item.key),
                backgroundColor: Colors.white,
                selectedColor: const Color(0xFFEAE5FA),
                checkmarkColor: const Color(0xFF6E56B9),
                labelStyle: TextStyle(
                  color: active ? const Color(0xFF5A429F) : const Color(0xFF47516A),
                  fontWeight: active ? FontWeight.w700 : FontWeight.w500,
                ),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(12),
                  side: BorderSide(color: active
                      ? const Color(0xFF7964C4) : const Color(0xFFE4E1EA)),
                ),
              );
            }).toList(),
          ),
        ]),
      )),
      TextButton.icon(
        onPressed: () => setState(() => expanded = !expanded),
        icon: Icon(expanded ? Icons.keyboard_arrow_up : Icons.keyboard_arrow_down),
        label: Text(expanded ? '收起更多偏好' : '查看更多旅行偏好'),
      ),
      Row(children: [
        Text('已選 ${widget.selected.length} 種偏好',
            style: const TextStyle(color: Color(0xFF7D8495), fontSize: 12)),
        const Spacer(),
        TextButton(onPressed: () => widget.onChanged(<String>{}),
            child: const Text('清除選擇')),
      ]),
    ]);
  }
}
