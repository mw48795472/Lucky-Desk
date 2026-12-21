import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/insights.dart';

Json event(
  String id,
  String state, {
  String host = '카페',
  String method = '설문',
  String applied = '2026-12-01',
  int winners = 0,
  int? applicants,
  String end = '2026-12-30',
}) => {
  'id': id,
  'state': state,
  'host': host,
  'source': '프리티켓',
  'method': method,
  'applied': '${applied}T10:00:00+09:00',
  'winners': winners,
  'applicants': ?applicants,
  'end': end,
  'closed': false,
};

void main() {
  test('percent matches the web', () {
    expect(percent(null), '—');
    expect(percent(.18), '18%');
    expect(percent(.063), '6.3%');
    expect(percent(.005), '0.5%');
    expect(percent(.00005), '0.01% 미만');
    expect(percent(.99995), '99.99% 초과');
    expect(comma(1234567), '1,234,567');
  });

  test('chance needs whole counts with winners up to applicants', () {
    expect(chance({'winners': 50, 'applicants': 800}), 50 / 800);
    expect(chance({'winners': 50, 'drawWinners': 10, 'applicants': 100}), .1);
    expect(chance({'winners': 50}), isNull);
    expect(chance({'winners': 900, 'applicants': 800}), isNull);
    expect(chance({'winners': 0, 'applicants': 800}), isNull);
  });

  test('estimates use lottery odds, history and host pools like the web', () {
    const today = '2026-12-21';
    final past = [
      for (var i = 0; i < 6; i++)
        event('w$i', i < 2 ? 'won' : 'lost', host: '서점', method: '퀴즈'),
    ];
    // No counts and little history: nothing to show.
    expect(estimates([], today)(event('a', 'open'))!.probability, isNull);
    expect(estimates([], today)(event('a', 'open'))!.kind, '자료 부족');
    // Six decided quiz results, no counts: record-only estimate.
    final quiz = estimates(past, today)(event('b', 'open', method: '퀴즈'))!;
    expect(quiz.kind, '기록만 반영');
    expect(quiz.probability, closeTo(2.5 / 7, 1e-9));
    expect(quiz.scope, '같은 참여 방식');
    // Counts but no history: the plain draw odds.
    final draw = estimates([], today)(
      event('c', 'open', winners: 50, applicants: 800),
    )!;
    expect(draw.kind, '추첨 기준');
    expect(draw.probability, 50 / 800);
    // Counts and history: odds adjusted by the history, within bounds.
    final mine = estimates(past, today)(
      event('d', 'entered', method: '퀴즈', winners: 50, applicants: 800),
    )!;
    expect(mine.kind, '인원 기준');
    const base = 50 / 800;
    final factor = ((2 + 3) / (6 * base + 3)).clamp(.5, 2.0);
    expect(
      mine.probability,
      closeTo(base * factor / (1 - base + base * factor), 1e-12),
    );
    // Decided and closed events get no estimate.
    expect(estimates(past, today)(past.first), isNull);
    expect(
      estimates(past, today)({...event('e', 'open'), 'closed': true}),
      isNull,
    );
  });

  test('summary, periods, types and trend', () {
    const today = '2026-12-21';
    final rows = [
      event('1', 'won', applied: '2026-12-20'),
      event('2', 'lost', applied: '2026-12-10', method: '퀴즈'),
      event('3', 'lost', applied: '2026-10-02', method: '퀴즈'),
      event('4', 'entered', applied: '2026-12-19', winners: 1, applicants: 4),
      event('5', 'entered', applied: '2026-12-18', winners: 1, applicants: 2),
      event('6', 'open', applied: ''),
    ];
    final all = Summary.of(records(rows, today, 0));
    expect((all.total, all.won, all.lost, all.pending), (5, 1, 2, 2));
    expect(all.rate, closeTo(1 / 3, 1e-12));
    // 1 - (3/4 × 1/2)
    expect(all.atLeastOne, closeTo(.625, 1e-12));
    expect(records(rows, today, 30).map((e) => e['id']), ['1', '2', '4', '5']);
    final types = breakdown(records(rows, today, 0), 'method');
    expect(types.map((r) => r.$1), ['설문', '퀴즈']);
    expect(types.first.$2.rate, 1.0);
    final months = trend(records(rows, today, 0), today, 0);
    expect(months.map((b) => b.label), ['7월', '8월', '9월', '10월', '11월', '12월']);
    expect(months[3].summary.rate, 0.0);
    expect(months[4].summary.rate, isNull);
    expect(months.last.to, today);
    final days = trend(records(rows, today, 30), today, 30);
    expect(days.first.from, '2026-11-22');
    expect(days.last.label, '12.17');
  });
}
