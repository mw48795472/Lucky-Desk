import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/calendar.dart';

void main() {
  test('deadline and announcement days', () {
    expect(deadlineOf({'end': '2026-12-21'}), DateTime(2026, 12, 21));
    expect(deadlineOf({'end': ''}), isNull);
    expect(deadlineOf({'end': 'soon'}), isNull);
    expect(announcementOf({'announcement': '', 'result': '2026-12-30'}), DateTime(2026, 12, 30));
    expect(announcementOf({'announcement': '2027-01-05', 'result': '2027-01-06'}), DateTime(2027, 1, 5));
  });

  testWidgets('counts per day, day list, filters and months', (t) async {
    final opened = <String>[];
    final events = [
      {'id': 'a', 'title': '커피 설문', 'host': '카페', 'state': 'open', 'end': '2026-12-21', 'announcement': '2026-12-28'},
      {'id': 'b', 'title': '댓글 이벤트', 'host': '서점', 'state': 'entered', 'end': '2026-12-21', 'result': '2026-12-28'},
      {'id': 'c', 'title': '새해 퀴즈', 'host': '은행', 'state': 'won', 'end': '2027-01-03', 'announcement': ''},
      {'id': 'd', 'title': '날짜 없음', 'state': 'open'},
    ];
    await t.pumpWidget(MaterialApp(
      home: Scaffold(
        body: ListView(children: [
          EventCalendar(
            events: events,
            today: DateTime(2026, 12, 21, 9),
            onOpen: (e) => opened.add(e['id'] as String),
          ),
        ]),
      ),
    ));
    expect(find.text('2026년 12월'), findsOneWidget);
    expect(find.bySemanticsLabel('21일 마감 2건 발표 0건'), findsOneWidget);
    expect(find.bySemanticsLabel('28일 마감 0건 발표 2건'), findsOneWidget);
    // Today is selected: both deadlines are listed.
    expect(find.text('12.21 일정'), findsOneWidget);
    expect(find.text('커피 설문'), findsOneWidget);
    expect(find.text('서점 · 응모 완료'), findsOneWidget);
    await t.tap(find.text('커피 설문'));
    expect(opened, ['a']);

    await t.tap(find.bySemanticsLabel('28일 마감 0건 발표 2건'));
    await t.pump();
    expect(find.text('12.28 일정'), findsOneWidget);
    expect(find.text('발표'), findsNWidgets(2));
    await t.tap(find.text('마감일'));
    await t.pump();
    expect(find.text('이 날짜에는 일정이 없어요.'), findsOneWidget);

    await t.tap(find.byTooltip('다음 달'));
    await t.pump();
    expect(find.text('2027년 1월'), findsOneWidget);
    expect(find.bySemanticsLabel('3일 마감 1건 발표 0건'), findsOneWidget);
    await t.tap(find.text('오늘'));
    await t.pump();
    expect(find.text('2026년 12월'), findsOneWidget);
    expect(find.text('12.21 일정'), findsOneWidget);
  });
}
