import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/account_sheet.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';

Json event(
  String id, {
  bool saved = true,
  Object? days,
  String state = 'open',
}) => {'id': id, 'saved': saved, 'days': days, 'state': state};

Future<void> openSheet(WidgetTester t, List<Json> events) async {
  t.view.physicalSize = const Size(390, 844);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  Future<Json> send(String op, Json body, String? key) async => op == 'data'
      ? {
          'account': 'bunny',
          'status': {'version': 1},
          'events': events,
        }
      : {};
  await t.pumpWidget(MaterialApp(home: Desk(transport: send)));
  await t.enterText(find.byType(TextField).first, 'bunny');
  await t.enterText(find.byType(TextField).last, 'password');
  await t.tap(find.text('로그인'));
  await t.pumpAndSettle();
  await t.tap(find.byKey(const Key('account')));
  await t.pumpAndSettle();
}

void main() {
  testWidgets('the profile card hugs its content and every row is reachable', (
    t,
  ) async {
    await openSheet(t, []);
    expect(
      t.getSize(find.byKey(const Key('account-hero'))).height,
      lessThan(844 / 2),
    );
    expect(find.text('bunny님'), findsWidgets);
    for (final label in [
      '내 정보',
      '계정 설정',
      'PC 연결',
      '웹에서 열기',
      '앱 업데이트',
      '개인정보처리방침',
      '로그아웃',
    ]) {
      await t.ensureVisible(find.text(label));
      expect(t.getRect(find.text(label)).bottom, lessThanOrEqualTo(844));
    }
    expect(t.takeException(), isNull);
  });

  testWidgets('the stats count entries, wins and the win rate', (t) async {
    await openSheet(t, [
      event('a', state: 'entered'),
      event('b', state: 'won'),
      event('c', state: 'entered'),
      event('d', state: 'open', days: 0),
    ]);
    String stat(String label) =>
        t.widget<Semantics>(find.byKey(Key('stat-$label'))).properties.label!;
    expect(stat('응모'), '응모 3건');
    expect(stat('당첨'), '당첨 1건');
    expect(stat('당첨률'), '당첨률 33.3%');
    expect(find.textContaining('오늘 마감이 1건'), findsOneWidget);
  });

  test('the bunny points at saved events closing soonest', () {
    expect(
      bunnyTip([
        event('a', days: 0),
        event('b', days: 0),
        event('c', days: 1),
        event('d', days: 0, saved: false),
        event('e', days: 0, state: 'entered'),
        {...event('f', days: 0), 'closed': true},
      ]),
      startsWith('저장한 이벤트 중 오늘 마감이 2건'),
    );
    expect(
      bunnyTip([event('a', days: 1), event('b', days: 4)]),
      startsWith('내일 마감하는 저장 이벤트가 1건'),
    );
    expect(
      bunnyTip([event('a', days: 4), event('b', days: -1), event('c')]),
      '저장한 이벤트 2건이 응모를 기다려요.',
    );
    expect(
      bunnyTip([event('a', saved: false, days: 0)]),
      startsWith('오늘도 행운을'),
    );
  });

  test('the bunny levels up with entries', () {
    final start = bunnyLevel(0);
    expect((start.level, start.name, start.next), (1, '새싹 토끼', ('잎새 토끼', 5)));
    expect(start.progress, 0);
    final mid = bunnyLevel(26);
    expect((mid.level, mid.name, mid.next), (3, '클로버 토끼', ('네잎클로버 토끼', 4)));
    expect(mid.progress, closeTo(11 / 15, 1e-9));
    expect(bunnyLevel(30).name, '네잎클로버 토끼');
    final top = bunnyLevel(250);
    expect((top.level, top.name, top.next), (5, '황금 클로버 토끼', null));
    expect(top.progress, 1);
  });

  testWidgets('the level sits under the name, the sync time below the stats', (
    t,
  ) async {
    await openSheet(t, [
      for (var i = 0; i < 6; i++) event('e$i', state: 'entered'),
    ]);
    expect(find.text('Lv.2 잎새 토끼'), findsOneWidget);
    expect(find.text('다음 레벨 클로버 토끼까지'), findsOneWidget);
    expect(find.text('응모 9건'), findsOneWidget);
    final name = t.getRect(find.text('bunny님').last);
    final level = t.getRect(find.byKey(const Key('bunny-level')));
    expect(level.top, greaterThan(name.bottom - 1));
    final synced = t.getRect(find.textContaining('동기화'));
    final stats = t.getRect(find.byKey(const Key('stat-응모')));
    expect(synced.top, greaterThan(stats.bottom));
  });

  test('the win rate drops a trailing .0 and shows - before any entry', () {
    expect(winRate(0, 0), '-');
    expect(winRate(4, 2), '50%');
    expect(winRate(26, 2), '7.7%');
  });
}
