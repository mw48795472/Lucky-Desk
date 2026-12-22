import 'dart:math';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'cloud.dart' show Json, states;
import 'insights.dart';
import 'sns.dart';
import 'survey.dart' show eventPlatforms;

/// The web's palette, shared by every screen.
const pine = Color(0xff00694e);
const mint = Color(0xffd9f6e8);
const ink = Color(0xff17392e);
const deep = Color(0xff0d4f3c);
const glow = Color(0xff7be0b4);
const muted = Color(0xff4d6b60);
const alarm = Color(0xffb3261e);

/// SNS tags (인스타그램, 유튜브…), told apart from how-to-enter tags.
const snsInk = Color(0xff3456b8);
const snsTint = Color(0xffe3ebff);

const _week = '월화수목금토일';

/// "12월 22일 (화)" from "2026-12-22", or the text as it is.
String koDate(Object? value) {
  final text = (value ?? '').toString().trim();
  final date = DateTime.tryParse(
    text.length >= 10 ? text.substring(0, 10) : '',
  );
  if (date == null) return text.isEmpty ? '미정' : text;
  return '${date.month}월 ${date.day}일 (${_week[date.weekday - 1]})';
}

/// The deadline chip: 오늘 마감, D-3 or 마감, and whether it is urgent.
(String, bool)? dueOf(Json e) {
  if (e['closed'] == true) return ('마감', false);
  final days = e['days'];
  if (days is! int) return null;
  if (days < 0) return ('마감', false);
  if (days == 0) return ('오늘 마감', true);
  return ('D-$days', days <= 1);
}

/// Brand badges drawn by tools/platform-icons.mjs from src/static/platforms.ts.
const platformAssets = {
  '인스타그램': 'instagram',
  '페이스북': 'facebook',
  '유튜브': 'youtube',
  '블로그': 'blog',
  '카카오': 'kakao',
  '스레드': 'threads',
  'X(트위터)': 'x',
  '틱톡': 'tiktok',
  '네이버폼': 'naver',
  '구글폼': 'google-forms',
  otherSns: 'sns',
};

/// A brand badge, or nothing for a platform without one. Pass [label] only
/// where the name is not written beside it.
class PlatformIcon extends StatelessWidget {
  final String name;
  final double size;
  final bool label;
  const PlatformIcon(
    this.name, {
    super.key,
    this.size = 18,
    this.label = false,
  });
  @override
  Widget build(BuildContext context) {
    final file = platformAssets[name];
    if (file == null) return const SizedBox.shrink();
    final image = Image.asset(
      'assets/platforms/$file.png',
      width: size,
      height: size,
      filterQuality: FilterQuality.medium,
      semanticLabel: label ? name : null,
      excludeFromSemantics: !label,
    );
    return label
        ? Tooltip(message: name, excludeFromSemantics: true, child: image)
        : image;
  }
}

/// The SNS and forms of an event that have a badge, in filter order.
List<String> eventBadges(Json e) {
  final found = {...eventSns(e), ...eventPlatforms(e)};
  return platformAssets.keys.where(found.contains).toList();
}

class Tag extends StatelessWidget {
  final String text;
  final Color color, background;

  /// Show this platform's badge before the text.
  final String? platform;
  const Tag(
    this.text, {
    super.key,
    this.platform,
    this.color = muted,
    this.background = const Color(0xffeef3f0),
  });
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
    decoration: BoxDecoration(
      color: background,
      borderRadius: BorderRadius.circular(8),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      spacing: 5,
      children: [
        if (platformAssets.containsKey(platform))
          PlatformIcon(platform!, size: 16),
        Flexible(
          child: Text(
            text,
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w700,
              color: color,
            ),
          ),
        ),
      ],
    ),
  );
}

const _tints = {
  '설문': (Color(0xfffff1dc), Color(0xffb26a00)),
  '퀴즈': (Color(0xffdff5ea), pine),
  '댓글': (Color(0xffe3ebff), Color(0xff3456b8)),
  '팔로우': (Color(0xfff6e3f4), Color(0xff9b3c8f)),
  '인증': (Color(0xffe8f0e1), Color(0xff4c6b1f)),
  '간편응모': (Color(0xffe0f3f6), Color(0xff16707f)),
};

/// "내 당첨률" on the dashboard, like the web's score card.
class WinRateCard extends StatelessWidget {
  final Summary summary;
  final VoidCallback? onTap;
  const WinRateCard({super.key, required this.summary, this.onTap});

  @override
  Widget build(BuildContext context) {
    final s = summary;
    final caption = s.decided == 0
        ? '결과가 확정되면 집계돼요'
        : '결과 확정 ${comma(s.decided)}건 중 ${comma(s.won)}건 당첨';
    return Semantics(
      button: onTap != null,
      label: '내 당첨률 ${percent(s.rate)}, $caption, 당첨 분석 보기',
      excludeSemantics: true,
      child: Material(
        color: deep,
        borderRadius: BorderRadius.circular(24),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 18, 20, 16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text(
                            '내 당첨률',
                            style: TextStyle(color: mint, fontSize: 13),
                          ),
                          Text(
                            percent(s.rate),
                            style: const TextStyle(
                              color: Colors.white,
                              fontSize: 38,
                              fontWeight: FontWeight.w900,
                              height: 1.15,
                            ),
                          ),
                          Text(
                            caption,
                            style: const TextStyle(color: mint, fontSize: 13),
                          ),
                        ],
                      ),
                    ),
                    SizedBox.square(
                      dimension: 66,
                      child: Stack(
                        fit: StackFit.expand,
                        children: [
                          CircularProgressIndicator(
                            value: s.rate ?? 0,
                            strokeWidth: 8,
                            strokeCap: StrokeCap.round,
                            color: glow,
                            backgroundColor: Colors.white.withValues(
                              alpha: .15,
                            ),
                          ),
                          const Icon(
                            Icons.emoji_events_outlined,
                            color: Colors.white,
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const Divider(color: Colors.white24, height: 26),
                Row(
                  children: [
                    for (final (label, n) in [
                      ('총 응모', s.total),
                      ('당첨', s.won),
                      ('미당첨', s.lost),
                      ('결과 대기', s.pending),
                    ])
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              label,
                              style: const TextStyle(color: mint, fontSize: 12),
                            ),
                            Text(
                              '${comma(n)}건',
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 17,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class StatTile {
  final IconData icon;
  final Color tint, color;
  final String label;
  final int value;
  final bool selected;
  final VoidCallback? onTap;
  final String unit;
  const StatTile(
    this.icon,
    this.tint,
    this.color,
    this.label,
    this.value, {
    this.selected = false,
    this.onTap,
    this.unit = '건',
  });
}

/// Four counts in one white card, like the web's tiles. Each one filters.
class StatTiles extends StatelessWidget {
  final List<StatTile> tiles;
  const StatTiles({super.key, required this.tiles});
  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(6),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(20),
    ),
    child: Row(
      children: [
        for (final t in tiles)
          Expanded(
            child: Semantics(
              selected: t.selected,
              button: true,
              label: '${t.label} ${t.value}${t.unit}',
              excludeSemantics: true,
              child: Material(
                color: t.selected ? mint : Colors.transparent,
                borderRadius: BorderRadius.circular(14),
                child: InkWell(
                  borderRadius: BorderRadius.circular(14),
                  onTap: t.onTap,
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 10),
                    child: Column(
                      children: [
                        CircleAvatar(
                          radius: 15,
                          backgroundColor: t.tint,
                          child: Icon(t.icon, size: 17, color: t.color),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          t.label,
                          maxLines: 1,
                          style: const TextStyle(fontSize: 12, color: muted),
                        ),
                        Text(
                          comma(t.value),
                          style: const TextStyle(
                            fontSize: 18,
                            fontWeight: FontWeight.w800,
                            color: ink,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
      ],
    ),
  );
}

/// An event card titled by its prize, with the expected chance on the right.
class EventCard extends StatelessWidget {
  final Json event;
  final Estimate? estimate;
  final VoidCallback? onTap;
  final List<Widget> actions;
  const EventCard({
    super.key,
    required this.event,
    this.estimate,
    this.onTap,
    this.actions = const [],
  });

  @override
  Widget build(BuildContext context) {
    final e = event;
    final prize = (e['prize'] ?? '').toString().trim();
    final title = (e['title'] ?? '').toString();
    final sub = [
      e['host'],
      e['source'],
    ].whereType<String>().where((s) => s.trim().isNotEmpty).join(' · ');
    final method = (e['method'] ?? '').toString();
    final (tint, color) = _tints[method] ?? (mint, pine);
    final due = dueOf(e);
    final state = e['state'];
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 10),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: EdgeInsets.fromLTRB(14, 14, 14, actions.isEmpty ? 14 : 4),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Container(
                    width: 44,
                    height: 44,
                    decoration: BoxDecoration(
                      color: tint,
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Icon(
                      Icons.card_giftcard_outlined,
                      color: color,
                      size: 22,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          prize.isEmpty ? title : prize,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontWeight: FontWeight.w800,
                            fontSize: 15.5,
                            color: ink,
                            height: 1.3,
                          ),
                        ),
                        if (prize.isNotEmpty && title.isNotEmpty)
                          Text(
                            title,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontSize: 12.5,
                              color: muted,
                            ),
                          ),
                        if (sub.isNotEmpty)
                          Text(
                            sub,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontSize: 12.5,
                              color: muted,
                            ),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  ChanceBox(estimate: estimate, winners: e['winners']),
                ],
              ),
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 4,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  if (method.isNotEmpty) Tag(method),
                  for (final name in eventBadges(e).take(5))
                    PlatformIcon(name, size: 24, label: true),
                  if (due != null)
                    Tag(
                      due.$1,
                      color: due.$2 ? alarm : muted,
                      background: due.$2
                          ? const Color(0xfffde8e6)
                          : const Color(0xffeef3f0),
                    ),
                  if (state != 'open' && states[state] != null)
                    Tag(
                      states[state]!,
                      color: state == 'won' ? const Color(0xff8a5a00) : pine,
                      background: state == 'won'
                          ? const Color(0xfffff1cc)
                          : mint,
                    ),
                  if (e['saved'] == true)
                    const Tag('저장', color: pine, background: mint),
                ],
              ),
              if (actions.isNotEmpty)
                Row(
                  children: [
                    Expanded(child: Wrap(spacing: 12, children: actions)),
                  ],
                ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The right side of a card: the expected chance, or how many win.
class ChanceBox extends StatelessWidget {
  final Estimate? estimate;
  final Object? winners;
  const ChanceBox({super.key, this.estimate, this.winners});
  @override
  Widget build(BuildContext context) {
    final p = estimate?.probability;
    final count = winners is int ? winners as int : 0;
    if (p == null && count <= 0) return const SizedBox.shrink();
    return SizedBox(
      width: 74,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Text(
            p == null
                ? '당첨'
                : estimate!.kind == '추첨 기준'
                ? '추첨 확률'
                : '예상 확률',
            style: const TextStyle(fontSize: 11, color: muted),
          ),
          Text(
            p == null ? '${comma(count)}명' : percent(p),
            maxLines: 1,
            style: TextStyle(
              fontSize: p == null ? 16 : 18,
              fontWeight: FontWeight.w900,
              color: p == null ? ink : pine,
            ),
          ),
          if (p != null) ...[
            const SizedBox(height: 4),
            LinearProgressIndicator(
              value: max(.04, sqrt(p)),
              minHeight: 5,
              color: pine,
              backgroundColor: mint,
              borderRadius: BorderRadius.circular(3),
            ),
          ],
        ],
      ),
    );
  }
}

/// "나의 당첨 분석": period switch, rate with trend, types and pending odds.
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
    final bins = trend(rows, today, period);
    final top = max(
      .2,
      (bins.map((b) => b.summary.rate ?? 0).fold(0.0, max) * 5).ceil() / 5,
    );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Text(
          '나의 당첨 분석',
          style: TextStyle(
            fontSize: 22,
            fontWeight: FontWeight.w900,
            color: ink,
          ),
        ),
        const Text(
          '응모일 기준으로 집계해요',
          style: TextStyle(fontSize: 13, color: muted),
        ),
        const SizedBox(height: 12),
        SegmentedButton<int>(
          showSelectedIcon: false,
          style: SegmentedButton.styleFrom(
            backgroundColor: const Color(0xffe6eeea),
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
        Container(
          padding: const EdgeInsets.fromLTRB(20, 18, 20, 14),
          decoration: BoxDecoration(
            color: deep,
            borderRadius: BorderRadius.circular(24),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Text(
                    '내 당첨률',
                    style: TextStyle(color: mint, fontSize: 13),
                  ),
                  const Spacer(),
                  Text(
                    s.decided == 0
                        ? '결과 확정 전'
                        : '결과 확정 ${comma(s.decided)}건 중 ${comma(s.won)}건',
                    style: const TextStyle(color: mint, fontSize: 12),
                  ),
                ],
              ),
              Text(
                percent(s.rate),
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 36,
                  fontWeight: FontWeight.w900,
                ),
              ),
              const SizedBox(height: 10),
              Semantics(
                label:
                    '당첨률 추이, ${[for (final b in bins) '${b.label} ${percent(b.summary.rate)}'].join(', ')}',
                excludeSemantics: true,
                child: SizedBox(
                  height: 118,
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      for (final (i, b) in bins.indexed)
                        Expanded(
                          child: Column(
                            mainAxisAlignment: MainAxisAlignment.end,
                            children: [
                              Text(
                                percent(b.summary.rate),
                                style: const TextStyle(
                                  color: mint,
                                  fontSize: 11,
                                ),
                              ),
                              const SizedBox(height: 4),
                              Container(
                                width: 26,
                                height: b.summary.rate == null
                                    ? 4
                                    : 4 + 70 * b.summary.rate! / top,
                                decoration: BoxDecoration(
                                  color: b.summary.rate == null
                                      ? Colors.white12
                                      : i == bins.length - 1
                                      ? glow
                                      : Colors.white.withValues(alpha: .35),
                                  borderRadius: BorderRadius.circular(7),
                                ),
                              ),
                              const SizedBox(height: 6),
                              Text(
                                b.label,
                                style: const TextStyle(
                                  color: mint,
                                  fontSize: 11,
                                ),
                              ),
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
              ),
              Text(
                period == 0 ? '최근 6개월 · 결과가 없는 기간은 비워둬요' : '${period ~/ 6}일 단위',
                style: const TextStyle(color: mint, fontSize: 11),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        types(rows),
        if (s.pending > 0)
          Container(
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
                        style: TextStyle(
                          fontWeight: FontWeight.w800,
                          color: ink,
                        ),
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
          ),
        const SizedBox(height: 16),
      ],
    );
  }
}

/// The detail's dark card: expected chance and what it is based on.
class EstimateCard extends StatelessWidget {
  final Json event;
  final Estimate estimate;
  final VoidCallback? onCounts;
  const EstimateCard({
    super.key,
    required this.event,
    required this.estimate,
    this.onCounts,
  });

  @override
  Widget build(BuildContext context) {
    final est = estimate;
    final e = event;
    final k = e['drawWinners'] ?? e['winners'];
    final draw = chance(e) != null
        ? '${comma(k as int)}명 ÷ ${comma(e['applicants'] as int)}명'
        : k is int && k > 0
        ? '${comma(k)}명 ÷ 미입력'
        : '미입력';
    return Container(
      padding: const EdgeInsets.fromLTRB(20, 18, 20, 16),
      decoration: BoxDecoration(
        color: deep,
        borderRadius: BorderRadius.circular(24),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Expanded(
                child: Text(
                  '예상 당첨 확률',
                  style: TextStyle(color: mint, fontSize: 13),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 3,
                ),
                decoration: BoxDecoration(
                  color: glow,
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Text(
                  est.kind,
                  style: const TextStyle(
                    color: deep,
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
          Text(
            est.probability == null ? '자료 부족' : percent(est.probability),
            style: TextStyle(
              color: Colors.white,
              fontSize: est.probability == null ? 28 : 38,
              fontWeight: FontWeight.w900,
            ),
          ),
          const Divider(color: Colors.white24, height: 24),
          for (final (label, value) in [
            ('당첨 인원 ÷ 응모자 수', draw),
            ('주최사 과거 경쟁률', est.competition),
            ('내 기록', est.record),
          ])
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 3),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      label,
                      style: const TextStyle(color: mint, fontSize: 13),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Flexible(
                    child: Text(
                      value,
                      textAlign: TextAlign.end,
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 13,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          const SizedBox(height: 6),
          Text(
            est.note,
            style: TextStyle(color: mint.withValues(alpha: .85), fontSize: 12),
          ),
          if (onCounts != null) ...[
            const SizedBox(height: 12),
            OutlinedButton.icon(
              onPressed: onCounts,
              style: OutlinedButton.styleFrom(
                foregroundColor: Colors.white,
                side: const BorderSide(color: Colors.white38),
                minimumSize: const Size(0, 44),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(14),
                ),
              ),
              icon: const Icon(Icons.calculate_outlined, size: 18),
              label: Text(chance(e) == null ? '응모자 수 입력' : '응모자 수 고치기'),
            ),
          ],
        ],
      ),
    );
  }
}

/// Deadline, announcement, winners and method in a 2 × 2 grid.
class InfoGrid extends StatelessWidget {
  final Json event;
  const InfoGrid({super.key, required this.event});
  @override
  Widget build(BuildContext context) {
    final e = event;
    final winners = e['winners'];
    final cells = [
      ('마감', koDate(e['end'])),
      ('발표', koDate(e['announcement'] ?? e['result'])),
      ('당첨 인원', winners is int && winners > 0 ? '${comma(winners)}명' : '미정'),
      ('참여 방식', (e['method'] ?? '').toString().isEmpty ? '미정' : e['method']),
    ];
    return Container(
      padding: const EdgeInsets.fromLTRB(18, 14, 18, 4),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Wrap(
        children: [
          for (final (label, value) in cells)
            FractionallySizedBox(
              widthFactor: .5,
              child: Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      label,
                      style: const TextStyle(fontSize: 12, color: muted),
                    ),
                    Text(
                      value.toString(),
                      style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w800,
                        color: ink,
                      ),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// Asks how many applied and how many are drawn. Returns null if cancelled,
/// `{'clear': true}` to remove the numbers.
Future<Json?> askCounts(BuildContext context, Json e) {
  final listed = e['winners'] is int && (e['winners'] as int) > 0
      ? e['winners'] as int
      : null;
  final winners = TextEditingController(
    text: '${e['drawWinners'] ?? listed ?? ''}',
  );
  final applicants = TextEditingController(text: '${e['applicants'] ?? ''}');
  String error = '';
  return showDialog<Json>(
    context: context,
    builder: (context) => StatefulBuilder(
      builder: (context, redraw) => AlertDialog(
        title: const Text('응모자 수 입력'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              '공지나 댓글 수로 본 예상 응모자 수를 넣으면 당첨 확률을 계산해요. 이 폰에만 저장돼요.',
              style: TextStyle(fontSize: 13, color: muted),
            ),
            const SizedBox(height: 12),
            for (final (field, label) in [
              (winners, '당첨 인원 (명)'),
              (applicants, '예상 응모자 수 (명)'),
            ])
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: TextField(
                  controller: field,
                  keyboardType: TextInputType.number,
                  inputFormatters: [
                    FilteringTextInputFormatter.digitsOnly,
                    LengthLimitingTextInputFormatter(9),
                  ],
                  decoration: InputDecoration(labelText: label),
                ),
              ),
            if (error.isNotEmpty)
              Text(error, style: const TextStyle(color: alarm, fontSize: 13)),
          ],
        ),
        actions: [
          if (e['applicants'] != null)
            TextButton(
              onPressed: () => Navigator.pop(context, {'clear': true}),
              child: const Text('지우기'),
            ),
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('취소'),
          ),
          FilledButton(
            onPressed: () {
              final k = int.tryParse(winners.text);
              final n = int.tryParse(applicants.text);
              if (k == null || n == null || k <= 0 || n < k) {
                redraw(() => error = '당첨 인원은 1명 이상, 응모자 수는 당첨 인원 이상으로 입력하세요.');
                return;
              }
              Navigator.pop(context, {
                'applicants': n,
                if (k != listed) 'drawWinners': k,
              });
            },
            child: const Text('계산하기'),
          ),
        ],
      ),
    ),
  );
}
