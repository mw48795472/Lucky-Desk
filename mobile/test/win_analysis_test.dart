import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/win_analysis.dart';

Json entry(
  String state, {
  String method = '설문',
  String day = '2026-12-10',
  String platform = '',
  int? winners,
  int? applicants,
  String title = '이벤트',
}) => {
  'state': state,
  'method': method,
  'applied': '${day}T10:00:00+09:00',
  'platform': platform,
  'winners': ?winners,
  'applicants': ?applicants,
  'title': title,
};

List<Json> sample() => [
  for (var i = 0; i < 12; i++)
    entry(
      i < 2 ? 'won' : (i < 7 ? 'lost' : 'entered'),
      method: '설문',
      day: '2026-12-${(i + 1).toString().padLeft(2, '0')}',
      platform: i.isEven ? '인스타그램' : '유튜브',
      winners: 10,
      applicants: 300,
      title: '설문 이벤트 $i',
    ),
  for (var i = 0; i < 20; i++)
    entry(
      i == 0 ? 'won' : (i < 12 ? 'lost' : 'entered'),
      method: '댓글',
      day: '2026-11-${(i + 5).toString().padLeft(2, '0')}',
      platform: '인스타그램',
      title: '아주 긴 제목의 댓글 이벤트 이름이 화면을 넘어가도 잘려야 해요 $i',
    ),
  entry('open', method: '퀴즈'),
];

void main() {
  test('the coach says what fits, or that it is too early', () {
    expect(coachSays([]), contains('기록된 응모가 없어요'));
    expect(
      coachSays([entry('entered', winners: 1, applicants: 4)]),
      allOf(contains('아직 발표된 결과가 없어요'), contains('25%')),
    );
    expect(
      coachSays([entry('won'), entry('lost'), entry('entered')]),
      allOf(contains('결과가 2건뿐'), contains('응모자 수를 입력하면')),
    );
    expect(
      coachSays(sample()),
      startsWith('설문 응모의 당첨률이 28.6%로 가장 높아요 (7건 중 2건).'),
    );
    expect(
      coachSays([for (var i = 0; i < 6; i++) entry('lost')]),
      contains('결과 6건 중 아직 당첨이 없어요'),
    );
  });

  test('SNS counts each tag and keeps entries without one last', () {
    final list = snsBreakdown([
      entry('won', platform: '유튜브'),
      entry('lost', platform: '인스타그램'),
      entry('lost', platform: '인스타그램'),
      entry('entered'),
    ]);
    expect(
      [for (final (name, s) in list) (name, s.total, s.won)],
      [('인스타그램', 2, 0), ('유튜브', 1, 1), (noSns, 1, 0)],
    );
  });

  test('the grass starts on a Monday and stops at today', () {
    final cells = EntryGrass.days([
      entry('entered', day: '2026-12-22'),
      entry('won', day: '2026-12-22'),
      entry('lost', day: '2026-09-28'),
      entry('lost', day: '2026-09-27'),
      entry('open', day: '2026-12-21'),
    ], '2026-12-22');
    expect(cells, hasLength(91));
    expect(cells.first, 1);
    expect(cells[85], 2);
    expect(cells.sublist(86), everyElement(isNull));
    expect(cells.whereType<int>().fold(0, (a, b) => a + b), 3);
  });

  for (final width in [390.0, 320.0]) {
    testWidgets('coach first, then the report, then the charts at $width', (
      t,
    ) async {
      t.view.physicalSize = Size(width, 900);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.reset);
      var period = 90;
      await t.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: StatefulBuilder(
              builder: (context, setState) => ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  AnalysisPanel(
                    events: sample(),
                    today: '2026-12-22',
                    period: period,
                    onPeriod: (p) => setState(() => period = p),
                    types: (rows) =>
                        Text('유형 ${rows.length}', key: const Key('types')),
                  ),
                ],
              ),
            ),
          ),
        ),
      );
      expect(t.takeException(), isNull);
      expect(find.text('행운 코치'), findsOneWidget);
      expect(find.text('Lv.4 네잎클로버 토끼'), findsOneWidget);
      expect(find.text('최근 90일 응모 32건을 살펴봤어요'), findsOneWidget);
      final order = [
        'coach-hero',
        'types',
        'pending-odds',
        'recent-wins',
        'trend-line',
        'sns-share',
        'entry-grass',
      ];
      // The panel is one list item, so every card is laid out already.
      final tops = [
        for (final key in order)
          t.getTopLeft(find.byKey(Key(key), skipOffstage: false)).dy,
      ];
      for (var i = 1; i < order.length; i++) {
        expect(tops[i], greaterThan(tops[i - 1]), reason: order[i]);
      }
      await t.tap(find.text('전체'));
      await t.pumpAndSettle();
      expect(period, 0);
      expect(find.text('전체 응모 32건을 살펴봤어요'), findsOneWidget);
      expect(t.takeException(), isNull);
    });
  }
}
