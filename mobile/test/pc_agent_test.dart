import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/pc_agent.dart';

void main() {
  const event = <String, dynamic>{
    'state': 'open',
    'id': 'entry-1',
    'end': '2027-01-01',
    'closed': false,
    'title': '구독 행사',
    'lookup': {},
    'memo': '비공개',
    'analysis': {
      'status': 'review',
      'labels': ['구독', '공유'],
    },
  };
  Widget panel(
    Transport send, {
    Json item = event,
    bool member = false,
    VoidCallback? expired,
    bool connected = true,
  }) {
    final account = Snapshot({
      'account': 'bunny',
      'member': member,
      if (connected) 'agent': {},
      'events': [item],
      'status': {'version': 1},
    });
    return MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: PcAgentPanel(
            event: item,
            account: account,
            cloud: Cloud(send),
            onExpired: expired ?? () {},
          ),
        ),
      ),
    );
  }

  const title = 'PC 에이전트 · 응모 링크 찾기';
  const button = 'PC 분석 예약';
  testWidgets('PC control requires owner capability and an eligible event', (
    t,
  ) async {
    Future<Json> fail(String op, Json body, String? key) async =>
        throw StateError('no network');
    await t.pumpWidget(panel(fail, member: true));
    expect(find.text(title), findsNothing);
    await t.pumpWidget(panel(fail, connected: false));
    expect(find.text(title), findsNothing);
    await t.pumpWidget(panel(fail, item: {...event, 'closed': true}));
    await t.tap(find.text(title));
    await t.pumpAndSettle();
    expect(find.text('최근 PC 분석 · 원문과 대조 필요'), findsOneWidget);
    expect(find.text('구독 → 공유'), findsOneWidget);
    expect(find.text(button), findsNothing);
  });
  testWidgets(
    'PC queue receives an explicit single ID only and blocks repeat taps',
    (t) async {
      t.view.physicalSize = const Size(320, 720);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.reset);
      final pending = Completer<Json>();
      final calls = <List<Object?>>[];
      await t.pumpWidget(
        panel((op, body, key) {
          calls.add([op, body, key]);
          return pending.future;
        }),
      );
      await t.tap(find.text(title));
      await t.pumpAndSettle();
      expect(calls, isEmpty);
      await t.tap(find.text(button));
      await t.tap(find.text(button));
      await t.pump();
      expect(calls, [
        [
          'agent',
          {'action': 'run', 'mode': '', 'id': 'entry-1'},
          'bunny',
        ],
      ]);
      pending.complete({'ok': true});
      await t.pumpAndSettle();
      expect(find.textContaining('PC에 분석을 요청했습니다'), findsOneWidget);
      expect(find.text(button), findsNothing);
    },
  );
  testWidgets('rejection remains retryable, expired sessions return to login', (
    t,
  ) async {
    var expired = false;
    var attempt = 0;
    await t.pumpWidget(
      panel((op, body, key) async {
        if (attempt++ == 0) return {'ok': false};
        throw const CloudError('만료', 401);
      }, expired: () => expired = true),
    );
    await t.tap(find.text(title));
    await t.pumpAndSettle();
    await t.tap(find.text(button));
    await t.pumpAndSettle();
    expect(find.textContaining('요청을 확인할 수 없습니다'), findsOneWidget);
    await t.tap(find.text(button));
    await t.pumpAndSettle();
    expect(expired, isTrue);
  });
}
