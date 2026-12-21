import 'package:flutter/material.dart';

import 'cloud.dart' show Json;

const _pine = Color(0xff00694e);
const _mint = Color(0xffd9f6e8);
const _ink = Color(0xff17392e);
const _muted = Color(0xff4d6b60);
const _due = Color(0xffb3261e);

/// The day an event closes, or null.
DateTime? deadlineOf(Json e) => _day(e['end']);

/// The day winners are announced, or null. Older records only have `result`.
DateTime? announcementOf(Json e) {
  final a = e['announcement'];
  return _day(a is String && a.isNotEmpty ? a : e['result']);
}

DateTime? _day(Object? value) {
  if (value is! String || value.length < 10) return null;
  final d = DateTime.tryParse(value.substring(0, 10));
  return d == null ? null : DateTime(d.year, d.month, d.day);
}

/// Deadlines and announcements per day, like the web calendar.
class EventCalendar extends StatefulWidget {
  final List<Json> events;
  final void Function(Json event) onOpen;
  final DateTime? today;
  const EventCalendar({
    super.key,
    required this.events,
    required this.onOpen,
    this.today,
  });

  @override
  State<EventCalendar> createState() => _EventCalendarState();
}

class _EventCalendarState extends State<EventCalendar> {
  late DateTime today, month, selected;
  String kind = '전체';

  @override
  void initState() {
    super.initState();
    final now = widget.today ?? DateTime.now();
    today = DateTime(now.year, now.month, now.day);
    month = DateTime(today.year, today.month);
    selected = today;
  }

  Map<DateTime, (List<Json>, List<Json>)> byDay() {
    final days = <DateTime, (List<Json>, List<Json>)>{};
    for (final e in widget.events) {
      final end = deadlineOf(e), out = announcementOf(e);
      if (end != null) days.putIfAbsent(end, () => ([], [])).$1.add(e);
      if (out != null) days.putIfAbsent(out, () => ([], [])).$2.add(e);
    }
    return days;
  }

  void move(int months) => setState(() {
    month = DateTime(month.year, month.month + months);
  });

  @override
  Widget build(BuildContext context) {
    final days = byDay();
    final first = DateTime(month.year, month.month);
    final count = DateUtils.getDaysInMonth(month.year, month.month);
    final lead = first.weekday % 7; // Sunday first.
    final cells = ((lead + count + 6) ~/ 7) * 7;
    final (ends, outs) = days[selected] ?? (const <Json>[], const <Json>[]);
    final list = [
      if (kind != '발표일') for (final e in ends) (e, '마감'),
      if (kind != '마감일') for (final e in outs) (e, '발표'),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Card(
          color: Colors.white,
          elevation: 0,
          margin: const EdgeInsets.only(bottom: 16),
          child: Padding(
            padding: const EdgeInsets.fromLTRB(8, 8, 8, 12),
            child: Column(
              children: [
                Row(
                  children: [
                    IconButton(
                      tooltip: '이전 달',
                      onPressed: () => move(-1),
                      icon: const Icon(Icons.chevron_left),
                    ),
                    Text(
                      '${month.year}년 ${month.month}월',
                      style: const TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.bold,
                        color: _ink,
                      ),
                    ),
                    IconButton(
                      tooltip: '다음 달',
                      onPressed: () => move(1),
                      icon: const Icon(Icons.chevron_right),
                    ),
                    const Spacer(),
                    OutlinedButton(
                      onPressed: () => setState(() {
                        month = DateTime(today.year, today.month);
                        selected = today;
                      }),
                      child: const Text('오늘'),
                    ),
                  ],
                ),
                const SizedBox(height: 4),
                Row(
                  children: [
                    for (final (i, w) in '일월화수목금토'.split('').indexed)
                      Expanded(
                        child: Center(
                          child: Text(
                            w,
                            style: TextStyle(
                              fontSize: 12,
                              color: i == 0 ? _due : _muted,
                            ),
                          ),
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 6),
                for (var row = 0; row < cells ~/ 7; row++)
                  Row(
                    children: [
                      for (var col = 0; col < 7; col++)
                        Expanded(
                          child: cell(row * 7 + col - lead + 1, count, days),
                        ),
                    ],
                  ),
              ],
            ),
          ),
        ),
        Row(
          crossAxisAlignment: CrossAxisAlignment.baseline,
          textBaseline: TextBaseline.alphabetic,
          children: [
            Text(
              '${selected.month}.${selected.day} 일정',
              style: const TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.bold,
                color: _ink,
              ),
            ),
            const SizedBox(width: 6),
            Text(
              '${ends.length + outs.length}',
              style: const TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.bold,
                color: _pine,
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 6,
          children: [
            for (final k in ['전체', '마감일', '발표일'])
              ChoiceChip(
                label: Text(k),
                selected: kind == k,
                showCheckmark: false,
                selectedColor: _mint,
                onSelected: (_) => setState(() => kind = k),
              ),
          ],
        ),
        const SizedBox(height: 8),
        if (list.isEmpty)
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 24),
            child: Text(
              '이 날짜에는 일정이 없어요.',
              textAlign: TextAlign.center,
              style: TextStyle(color: _muted),
            ),
          ),
        for (final (e, label) in list)
          Card(
            color: Colors.white,
            elevation: 0,
            margin: const EdgeInsets.only(bottom: 8),
            child: ListTile(
              onTap: () => widget.onOpen(e),
              leading: Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                decoration: BoxDecoration(
                  color: label == '마감'
                      ? const Color(0xfffde8e6)
                      : _mint,
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  label,
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.bold,
                    color: label == '마감' ? _due : _pine,
                  ),
                ),
              ),
              title: Text(
                (e['title'] ?? '').toString(),
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontWeight: FontWeight.bold, color: _ink),
              ),
              subtitle: Text(
                [e['host'], _state[e['state']]]
                    .whereType<String>()
                    .where((s) => s.isNotEmpty)
                    .join(' · '),
              ),
              trailing: const Icon(Icons.chevron_right, color: _pine),
            ),
          ),
      ],
    );
  }

  Widget cell(int day, int count, Map<DateTime, (List<Json>, List<Json>)> days) {
    if (day < 1 || day > count) return const SizedBox(height: 62);
    final date = DateTime(month.year, month.month, day);
    final (ends, outs) = days[date] ?? (const <Json>[], const <Json>[]);
    final isSelected = date == selected, isToday = date == today;
    return Padding(
      padding: const EdgeInsets.all(2),
      child: Material(
        color: isSelected ? _mint : Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(10),
          side: BorderSide(
            color: isToday ? _pine : const Color(0xffe3ebe7),
            width: isToday ? 1.5 : 1,
          ),
        ),
        child: InkWell(
          borderRadius: BorderRadius.circular(10),
          onTap: () => setState(() => selected = date),
          child: SizedBox(
            height: 58,
            child: Semantics(
              label: '$day일 마감 ${ends.length}건 발표 ${outs.length}건',
              selected: isSelected,
              child: ExcludeSemantics(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.start,
                  children: [
                    const SizedBox(height: 4),
                    Text(
                      '$day',
                      style: TextStyle(
                        fontSize: 13,
                        fontWeight: isToday ? FontWeight.bold : FontWeight.w500,
                        color: date.weekday == DateTime.sunday ? _due : _ink,
                      ),
                    ),
                    if (ends.isNotEmpty) tag('마감 ${ends.length}', _due),
                    if (outs.isNotEmpty) tag('발표 ${outs.length}', _pine),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget tag(String text, Color color) => FittedBox(
    fit: BoxFit.scaleDown,
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 2),
      child: Text(
        text,
        style: TextStyle(fontSize: 10, color: color, fontWeight: FontWeight.w600),
      ),
    ),
  );
}

const _state = {'open': '미응모', 'entered': '응모 완료', 'won': '당첨', 'lost': '미당첨'};
