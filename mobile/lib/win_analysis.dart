import 'dart:math';

import 'package:flutter/foundation.dart' show listEquals;
import 'package:flutter/material.dart';

import 'account_sheet.dart' show bunnyLevel;
import 'cloud.dart' show Json;
import 'design.dart';
import 'insights.dart';
import 'sns.dart';

/// "당첨 분석" tab: the bunny coach on top, then the report (types, pending
/// odds, recent wins), then the charts (trend, SNS, entry grass).

const _gold = Color(0xfffff1cc);
const _goldInk = Color(0xff8a5a00);
const _line = Color(0xffe6eeea);
const _empty = Color(0xffeef3f0);
const noSns = 'SNS 없음';

/// The bunny coach's words for [rows]: the type that wins most, or why it
/// is too early to tell.
String coachSays(List<Json> rows) {
  final s = Summary.of(rows);
  if (s.total == 0) {
    return '이 기간에 기록된 응모가 없어요. 응모하고 결과를 기록하면 제가 살펴볼게요.';
  }
  final wait = s.pending == 0
      ? ''
      : s.atLeastOne == null
      ? ' 결과 대기 ${comma(s.pending)}건은 응모자 수를 입력하면 확률을 계산해 드려요.'
      : ' 결과 대기 ${comma(s.pending)}건 중 1건 이상 당첨될 확률은 ${percent(s.atLeastOne)}예요.';
  if (s.decided == 0) {
    return '아직 발표된 결과가 없어요. 당첨·미당첨을 기록하면 잘 맞는 유형을 찾아 드릴게요.$wait';
  }
  if (s.decided < 5) {
    return '결과가 ${s.decided}건뿐이라 아직 판단하기 일러요. 5건 넘게 쌓이면 잘 맞는 유형을 알려 드릴게요.$wait';
  }
  final best = breakdown(
    rows,
    'method',
  ).where((r) => r.$1 != '기타' && r.$2.decided >= 3 && r.$2.won > 0).firstOrNull;
  if (best != null) {
    final (name, b) = best;
    return '$name 응모의 당첨률이 ${percent(b.rate)}로 가장 높아요 '
        '(${comma(b.decided)}건 중 ${comma(b.won)}건).$wait';
  }
  if (s.won == 0) {
    return '결과 ${comma(s.decided)}건 중 아직 당첨이 없어요. 응모자 수가 적은 이벤트일수록 확률이 높아요.$wait';
  }
  return '당첨률 ${percent(s.rate)}예요. 유형별 결과가 3건 넘게 쌓이면 잘 맞는 유형을 알려 드릴게요.$wait';
}

/// Entries and win rate per SNS, most entries first. An entry tagged with
/// two SNS counts in both; one with none goes under [noSns], last.
List<(String, Summary)> snsBreakdown(List<Json> rows) {
  final groups = <String, List<Json>>{};
  for (final e in rows) {
    final names = eventSns(e);
    for (final name in names.isEmpty ? const {noSns} : names) {
      groups.putIfAbsent(name, () => []).add(e);
    }
  }
  final out = [
    for (final MapEntry(:key, :value) in groups.entries)
      (key, Summary.of(value)),
  ];
  out.sort((a, b) {
    if (a.$1 == noSns) return 1;
    if (b.$1 == noSns) return -1;
    return b.$2.total.compareTo(a.$2.total);
  });
  return out;
}

const _snsColors = {
  '인스타그램': Color(0xffc13584),
  '페이스북': Color(0xff1877f2),
  '유튜브': Color(0xffd92d20),
  '블로그': Color(0xff03a94d),
  '카카오': Color(0xffc99a00),
  '스레드': Color(0xff17392e),
  'X(트위터)': Color(0xff5b6570),
  '틱톡': Color(0xff0e7490),
  otherSns: Color(0xff7c4dbe),
  noSns: Color(0xffb8c9c0),
};

class AnalysisPanel extends StatelessWidget {
  final List<Json> events;
  final String today;
  final int period;
  final ValueChanged<int> onPeriod;
  final Widget Function(List<Json> rows) types;
  const AnalysisPanel({
    super.key,
    required this.events,
    required this.today,
    required this.period,
    required this.onPeriod,
    required this.types,
  });

  @override
  Widget build(BuildContext context) {
    final rows = records(events, today, period);
    final s = Summary.of(rows);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        CoachHero(
          summary: s,
          says: coachSays(rows),
          played: events.where((e) => e['state'] != 'open').length,
          period: period,
        ),
        const SizedBox(height: 12),
        SegmentedButton<int>(
          showSelectedIcon: false,
          style: SegmentedButton.styleFrom(
            backgroundColor: _line,
            selectedBackgroundColor: Colors.white,
            selectedForegroundColor: pine,
            foregroundColor: muted,
            side: BorderSide.none,
            textStyle: Theme.of(
              context,
            ).textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w700),
          ),
          segments: const [
            ButtonSegment(value: 30, label: Text('최근 30일')),
            ButtonSegment(value: 90, label: Text('최근 90일')),
            ButtonSegment(value: 0, label: Text('전체')),
          ],
          selected: {period},
          onSelectionChanged: (v) => onPeriod(v.first),
        ),
        const SizedBox(height: 12),
        types(rows),
        if (s.pending > 0) _PendingOdds(s),
        RecentWins(rows: rows),
        TrendLine(bins: trend(rows, today, period), period: period),
        SnsShare(rows: rows),
        EntryGrass(events: events, today: today),
        const SizedBox(height: 4),
      ],
    );
  }
}

/// The green card: the bunny's level, what it noticed, and three numbers.
class CoachHero extends StatelessWidget {
  final Summary summary;
  final String says;
  final int played;
  final int period;
  const CoachHero({
    super.key,
    required this.summary,
    required this.says,
    required this.played,
    required this.period,
  });

  @override
  Widget build(BuildContext context) {
    final s = summary;
    final grow = bunnyLevel(played);
    return Container(
      key: const Key('coach-hero'),
      clipBehavior: Clip.antiAlias,
      decoration: BoxDecoration(
        color: deep,
        borderRadius: BorderRadius.circular(28),
      ),
      child: Stack(
        children: [
          Positioned(
            right: -26,
            top: -6,
            child: Image.asset(
              'assets/usagi.webp',
              width: 136,
              excludeFromSemantics: true,
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Padding(
                  // Keep the words clear of the gift-box bunny.
                  padding: const EdgeInsets.only(right: 96),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Semantics(
                        header: true,
                        child: const Text(
                          '행운 코치',
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: 22,
                            fontWeight: FontWeight.w900,
                          ),
                        ),
                      ),
                      Text(
                        period == 0
                            ? '전체 응모 ${comma(s.total)}건을 살펴봤어요'
                            : '최근 $period일 응모 ${comma(s.total)}건을 살펴봤어요',
                        style: const TextStyle(color: mint, fontSize: 13),
                      ),
                      const SizedBox(height: 8),
                      Container(
                        key: const Key('coach-level'),
                        padding: const EdgeInsets.symmetric(
                          horizontal: 9,
                          vertical: 2,
                        ),
                        decoration: BoxDecoration(
                          color: glow,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Text(
                          'Lv.${grow.level} ${grow.name}',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            color: deep,
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),
                Container(
                  key: const Key('coach-says'),
                  padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
                  decoration: BoxDecoration(
                    color: mint,
                    borderRadius: BorderRadius.circular(18),
                  ),
                  child: Text(
                    says,
                    style: const TextStyle(
                      color: deep,
                      fontSize: 15,
                      height: 1.5,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: .08),
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Row(
                    children: [
                      for (final (i, (label, value)) in [
                        ('당첨률', percent(s.rate)),
                        ('당첨', '${comma(s.won)}건'),
                        ('결과 대기', '${comma(s.pending)}건'),
                      ].indexed) ...[
                        if (i > 0)
                          Container(
                            width: 1,
                            height: 34,
                            color: Colors.white24,
                          ),
                        Expanded(
                          child: Column(
                            children: [
                              Text(
                                label,
                                style: const TextStyle(
                                  color: mint,
                                  fontSize: 12,
                                ),
                              ),
                              FittedBox(
                                fit: BoxFit.scaleDown,
                                child: Text(
                                  value,
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontSize: 20,
                                    fontWeight: FontWeight.w900,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ],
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

/// A white card with a title, an optional note and its content.
class _Section extends StatelessWidget {
  final String title;
  final String? note, trailing;
  final List<Widget> children;
  const _Section({
    super.key,
    required this.title,
    this.note,
    this.trailing,
    required this.children,
  });
  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  title,
                  style: const TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.w800,
                    color: ink,
                  ),
                ),
              ),
              if (trailing != null)
                Text(
                  trailing!,
                  style: const TextStyle(fontSize: 12, color: muted),
                ),
            ],
          ),
          if (note != null)
            Text(note!, style: const TextStyle(fontSize: 12, color: muted)),
          const SizedBox(height: 10),
          ...children,
        ],
      ),
    );
  }
}

class _PendingOdds extends StatelessWidget {
  final Summary s;
  const _PendingOdds(this.s);
  @override
  Widget build(BuildContext context) {
    return Container(
      key: const Key('pending-odds'),
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: mint,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  '결과 대기 중 1건 이상 당첨될 확률',
                  style: TextStyle(fontWeight: FontWeight.w800, color: ink),
                ),
                const SizedBox(height: 4),
                Text(
                  s.known == 0
                      ? '결과 대기 ${comma(s.pending)}건 · 이벤트 상세에서 응모자 수를 입력하면 계산돼요.'
                      : '결과 대기 ${comma(s.pending)}건 중 응모자 수를 입력한 ${comma(s.known)}건으로 계산했어요.',
                  style: const TextStyle(fontSize: 12.5, color: muted),
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Text(
            percent(s.atLeastOne),
            style: const TextStyle(
              fontSize: 26,
              fontWeight: FontWeight.w900,
              color: pine,
            ),
          ),
        ],
      ),
    );
  }
}

String _day(Json e) {
  final applied = (e['applied'] ?? '').toString();
  return applied.length > 10 ? applied.substring(0, 10) : applied;
}

/// The latest three wins in the period.
class RecentWins extends StatelessWidget {
  final List<Json> rows;
  const RecentWins({super.key, required this.rows});
  @override
  Widget build(BuildContext context) {
    final wins = [
      for (final e in rows)
        if (e['state'] == 'won') e,
    ]..sort((a, b) => _day(b).compareTo(_day(a)));
    if (wins.isEmpty) return const SizedBox.shrink();
    return _Section(
      key: const Key('recent-wins'),
      title: '최근 당첨',
      trailing: '${comma(wins.length)}건',
      children: [
        for (final e in wins.take(3))
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 5),
            child: Row(
              children: [
                Container(
                  width: 40,
                  height: 40,
                  decoration: BoxDecoration(
                    color: _gold,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: const Icon(
                    Icons.emoji_events_outlined,
                    color: _goldInk,
                    size: 22,
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        (e['title'] ?? '').toString(),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w700,
                          color: ink,
                        ),
                      ),
                      Text(
                        [
                          if (_day(e).isNotEmpty) '${koDate(_day(e))} 응모',
                          if ((e['method'] ?? '').toString().isNotEmpty)
                            e['method'].toString(),
                          ...eventSns(e).take(2),
                        ].join(' · '),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontSize: 12, color: muted),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

/// Win rate per period as a line; a period without results is skipped
/// with a dotted line.
class TrendLine extends StatelessWidget {
  final List<Bin> bins;
  final int period;
  const TrendLine({super.key, required this.bins, required this.period});
  @override
  Widget build(BuildContext context) {
    final rates = [for (final b in bins) b.summary.rate];
    return _Section(
      key: const Key('trend-line'),
      title: '당첨률 추이',
      trailing: period == 0 ? '월 단위' : '${period ~/ 6}일 단위',
      note: '결과가 없는 기간은 점선으로 건너뛰어요',
      children: [
        if (rates.every((r) => r == null))
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 24),
            child: Text(
              '결과가 기록되면 추이를 보여 드릴게요.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 13, color: muted),
            ),
          )
        else
          Semantics(
            label:
                '당첨률 추이, ${[for (final b in bins) '${b.label} ${b.summary.rate == null ? '결과 없음' : percent(b.summary.rate)}'].join(', ')}',
            excludeSemantics: true,
            child: SizedBox(
              height: 140,
              width: double.infinity,
              child: CustomPaint(
                painter: TrendPainter(
                  rates,
                  labelStyle: DefaultTextStyle.of(context).style,
                ),
              ),
            ),
          ),
        const SizedBox(height: 6),
        Row(
          children: [
            for (final b in bins)
              Expanded(
                child: Text(
                  b.label,
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 11, color: muted),
                ),
              ),
          ],
        ),
      ],
    );
  }
}

class TrendPainter extends CustomPainter {
  final List<double?> rates;
  final TextStyle labelStyle;
  TrendPainter(this.rates, {this.labelStyle = const TextStyle()});

  @override
  void paint(Canvas canvas, Size size) {
    final n = rates.length;
    if (n == 0) return;
    final top = max(
      .2,
      (rates.whereType<double>().fold(0.0, max) * 5).ceil() / 5,
    );
    const above = 22.0, below = 8.0;
    double x(int i) => (i + .5) * size.width / n;
    double y(double r) =>
        size.height - below - (size.height - above - below) * r / top;
    final grid = Paint()
      ..color = _empty
      ..strokeWidth = 1;
    for (final r in [top / 2, top]) {
      canvas.drawLine(Offset(0, y(r)), Offset(size.width, y(r)), grid);
    }
    canvas.drawLine(
      Offset(0, y(0)),
      Offset(size.width, y(0)),
      grid..color = _line,
    );
    final points = [
      for (final (i, r) in rates.indexed)
        if (r != null) (i, Offset(x(i), y(r)), r),
    ];
    final stroke = Paint()
      ..color = pine
      ..strokeWidth = 3
      ..strokeCap = StrokeCap.round;
    for (var k = 1; k < points.length; k++) {
      final (i, a, _) = points[k - 1];
      final (j, b, _) = points[k];
      if (j - i == 1) {
        canvas.drawLine(a, b, stroke);
      } else {
        // Dots across the periods with no results.
        final d = b - a;
        final steps = (d.distance / 9).floor();
        for (var s = 0; s <= steps; s++) {
          canvas.drawCircle(a + d * (s / max(1, steps)), 1.6, stroke);
        }
      }
    }
    for (final (k, (_, at, r)) in points.indexed) {
      final last = k == points.length - 1;
      if (last) {
        canvas.drawCircle(at, 7, Paint()..color = glow);
        canvas.drawCircle(
          at,
          7,
          Paint()
            ..color = pine
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2.4,
        );
      } else {
        canvas.drawCircle(at, 4.5, Paint()..color = pine);
      }
      final label = TextPainter(
        text: TextSpan(
          text: percent(r),
          style: labelStyle.copyWith(
            fontSize: 11,
            color: last ? pine : muted,
            fontWeight: last ? FontWeight.w800 : FontWeight.w500,
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      label.paint(canvas, at - Offset(label.width / 2, label.height + 9));
    }
  }

  @override
  bool shouldRepaint(TrendPainter old) => !listEquals(old.rates, rates);
}

/// A stacked bar of entries per SNS with each one's win rate.
class SnsShare extends StatelessWidget {
  final List<Json> rows;
  const SnsShare({super.key, required this.rows});
  @override
  Widget build(BuildContext context) {
    final list = snsBreakdown(rows);
    if (list.isEmpty) return const SizedBox.shrink();
    Color color(String name) => _snsColors[name] ?? muted;
    return _Section(
      key: const Key('sns-share'),
      title: 'SNS별 응모와 당첨률',
      note: '두 SNS에 걸친 응모는 양쪽에 모두 세요',
      children: [
        Semantics(
          label: [
            for (final (name, s) in list) '$name ${comma(s.total)}건',
          ].join(', '),
          excludeSemantics: true,
          child: ClipRRect(
            borderRadius: BorderRadius.circular(7),
            child: SizedBox(
              height: 14,
              child: Row(
                children: [
                  for (final (name, s) in list)
                    Expanded(
                      flex: s.total,
                      child: Container(color: color(name)),
                    ),
                ],
              ),
            ),
          ),
        ),
        const SizedBox(height: 10),
        for (final (name, s) in list)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 4),
            child: Row(
              children: [
                Container(
                  width: 12,
                  height: 12,
                  decoration: BoxDecoration(
                    color: color(name),
                    borderRadius: BorderRadius.circular(3),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    name,
                    style: const TextStyle(fontSize: 13, color: ink),
                  ),
                ),
                Text(
                  '응모 ${comma(s.total)}',
                  style: const TextStyle(fontSize: 12, color: muted),
                ),
                SizedBox(
                  width: 72,
                  child: Text(
                    s.decided == 0 ? '결과 대기' : percent(s.rate),
                    textAlign: TextAlign.end,
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w800,
                      color: s.decided == 0 ? muted : ink,
                    ),
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

/// Entries per day for the last 13 weeks, a column per week, Monday on top.
class EntryGrass extends StatelessWidget {
  final List<Json> events;
  final String today;
  const EntryGrass({super.key, required this.events, required this.today});

  static const weeks = 13;
  static const shades = [_empty, Color(0xffb5ead2), Color(0xff4fb88f), pine];

  /// Each day's count from the Monday 12 weeks back; null after [today].
  static List<int?> days(List<Json> events, String today) {
    final end = DateTime.parse('${today}T00:00:00Z');
    final start = end.subtract(
      Duration(days: end.weekday - 1 + 7 * (weeks - 1)),
    );
    final count = <String, int>{};
    for (final e in records(events, today, 0)) {
      count.update(_day(e), (n) => n + 1, ifAbsent: () => 1);
    }
    return [
      for (var i = 0; i < weeks * 7; i++)
        if (start.add(Duration(days: i)).isAfter(end))
          null
        else
          count[start
                  .add(Duration(days: i))
                  .toIso8601String()
                  .substring(0, 10)] ??
              0,
    ];
  }

  @override
  Widget build(BuildContext context) {
    final cells = days(events, today);
    final total = cells.whereType<int>().fold(0, (a, b) => a + b);
    final most = cells.whereType<int>().fold(0, max);
    return _Section(
      key: const Key('entry-grass'),
      title: '응모 잔디',
      trailing: '최근 13주',
      note: '하루에 응모한 건수예요',
      children: [
        Semantics(
          label: '최근 13주 응모 ${comma(total)}건, 하루 최대 ${comma(most)}건',
          excludeSemantics: true,
          child: LayoutBuilder(
            builder: (context, box) {
              const gap = 4.0;
              final side = min(
                22.0,
                (box.maxWidth - gap * (weeks - 1)) / weeks,
              );
              return Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  for (var w = 0; w < weeks; w++)
                    Column(
                      children: [
                        for (var d = 0; d < 7; d++)
                          Container(
                            width: side,
                            height: side,
                            margin: EdgeInsets.only(top: d == 0 ? 0 : gap),
                            decoration: BoxDecoration(
                              color: switch (cells[w * 7 + d]) {
                                null => Colors.transparent,
                                final int n => shades[min(n, 3)],
                              },
                              borderRadius: BorderRadius.circular(side / 4),
                            ),
                          ),
                      ],
                    ),
                ],
              );
            },
          ),
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: Text(
                '13주 동안 ${comma(total)}건 응모',
                style: const TextStyle(fontSize: 12, color: muted),
              ),
            ),
            const Text('적음 ', style: TextStyle(fontSize: 11, color: muted)),
            for (final c in shades)
              Container(
                width: 11,
                height: 11,
                margin: const EdgeInsets.only(left: 3),
                decoration: BoxDecoration(
                  color: c,
                  borderRadius: BorderRadius.circular(3),
                ),
              ),
            const Text(' 많음', style: TextStyle(fontSize: 11, color: muted)),
          ],
        ),
      ],
    );
  }
}
