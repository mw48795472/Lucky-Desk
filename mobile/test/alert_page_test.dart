import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/alert_page.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';

/// The Kakao settings of the web app, reduced to what the page uses.
class Server {
  Server({
    this.connected = true,
    this.old = false,
    this.member = false,
    this.refuse = false,
  });
  final bool connected, old, member, refuse;
  final calls = <Json>[];
  Json saved = {
    'choices': ['new', 'deadline'],
    'hours': alertPlans['매시간'],
    'weekend': true,
    'enabled': true,
  };
  Json? answer;

  Future<Json> send(String op, Json body, String? account) async {
    if (op == 'data') {
      return {
        'account': 'bunny',
        'member': member,
        'status': {'version': 1},
        'today': '2026-12-28',
        'events': <Json>[],
      };
    }
    if (op == 'ask' || op != 'kakao') return {};
    if (refuse) throw const CloudError('본인 계정으로 로그인하세요.', 403);
    calls.add(body);
    if (body['action'] == 'pause') saved['enabled'] = false;
    if (body['action'] == 'options') {
      saved = {
        ...saved,
        for (final key in ['choices', 'hours', 'weekend'])
          if (body.containsKey(key)) key: body[key],
      };
    }
    return {
      ...saved,
      if (old) 'hours': null,
      'connected': connected,
      'labels': {'new': '신규 이벤트', 'tomorrow': '내일 마감', 'deadline': '오늘 마감'},
      if (body['action'] == 'chat') 'answer': answer,
    };
  }
}

Future<void> show(WidgetTester t, Server server) async {
  t.view.physicalSize = const Size(390, 1600);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  await t.pumpWidget(MaterialApp(home: Desk(transport: server.send)));
  await t.pumpAndSettle();
  await t.enterText(find.byType(TextField).first, 'bunny');
  await t.enterText(find.byType(TextField).last, 'password');
  await t.tap(find.text('로그인'));
  await t.pumpAndSettle();
}

Future<void> openPage(WidgetTester t) async {
  await t.tap(find.byKey(const Key('account')));
  await t.pumpAndSettle();
  await t.tap(find.text('카카오톡 알림'));
  await t.pumpAndSettle();
}

void main() {
  test('settings sentences are told apart from event searches', () {
    for (final text in [
      '마감 알림 아침 9시만',
      '알림 꺼줘',
      '주말 알림 꺼줘',
      '알림 설정',
      '마감 알림만',
    ]) {
      expect(isAlertRequest(text), isTrue, reason: text);
    }
    for (final text in [
      '이번 주 마감 커피 쿠폰',
      '알림톡 받기 이벤트',
      '알림장 앱 추가 이벤트',
      '주말 여행',
    ]) {
      expect(isAlertRequest(text), isFalse, reason: text);
    }
  });

  testWidgets('a sentence is proposed first and saved when applied', (t) async {
    final server = Server()
      ..answer = {
        'kind': 'options',
        'reply': '이렇게 바꿀까요?\n· 시각: 오전 9시',
        'change': {
          'hours': [9],
        },
      };
    await show(t, server);
    await t.enterText(find.byType(TextField).first, '마감 알림 아침 9시만');
    await t.testTextInput.receiveAction(TextInputAction.search);
    await t.pumpAndSettle();
    expect(server.calls.map((c) => c['action']), ['status', 'chat']);
    expect(server.saved['hours'], alertPlans['매시간']);
    expect(find.textContaining('이렇게 바꿀까요?'), findsOneWidget);
    await t.tap(find.text('이대로 적용'));
    await t.pumpAndSettle();
    expect(server.calls.last, {
      'action': 'options',
      'enable': true,
      'hours': [9],
    });
    expect(find.text('알림 설정을 바꿨어요.'), findsOneWidget);
    final plan = t.widget<ChoiceChip>(find.widgetWithText(ChoiceChip, '하루 1번'));
    expect(plan.selected, isTrue);
  });

  testWidgets('kinds, times and weekends are saved together', (t) async {
    final server = Server();
    await show(t, server);
    await openPage(t);
    await t.tap(find.text('내일 마감'));
    await t.tap(find.text('하루 2번'));
    await t.tap(find.text('주말에도 받기'));
    await t.pumpAndSettle();
    await t.tap(find.text('설정 저장'));
    await t.pumpAndSettle();
    expect(server.calls.last, {
      'action': 'options',
      'choices': ['new', 'tomorrow', 'deadline'],
      'hours': [9, 18],
      'weekend': false,
    });
    await t.tap(find.text('일시 정지'));
    await t.pumpAndSettle();
    expect(server.calls.last, {'action': 'pause'});
    expect(find.text('알림 켜기'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets('before connecting only the web link is offered', (t) async {
    await show(t, Server(connected: false));
    await openPage(t);
    expect(find.text('웹에서 카카오 연결하기'), findsOneWidget);
    expect(find.text('설정 저장'), findsNothing);
  });

  testWidgets('an older web version is not sent new settings', (t) async {
    final server = Server(old: true);
    await show(t, server);
    await openPage(t);
    expect(find.textContaining('새 버전으로 바뀌면'), findsOneWidget);
    expect(server.calls.single, {'action': 'status'});
  });

  testWidgets('members set their own alerts, searches stay searches', (
    t,
  ) async {
    final server = Server(member: true)
      ..answer = {'kind': 'status', 'reply': '지금 자동 알림은 켜져 있어요.'};
    await show(t, server);
    await t.enterText(find.byType(TextField).first, '이번 주 마감 커피 쿠폰');
    await t.testTextInput.receiveAction(TextInputAction.search);
    await t.pumpAndSettle();
    expect(find.byType(AlertPage), findsNothing);
    await t.enterText(find.byType(TextField).first, '알림 상태');
    await t.testTextInput.receiveAction(TextInputAction.search);
    await t.pumpAndSettle();
    expect(find.text('지금 자동 알림은 켜져 있어요.'), findsOneWidget);
    expect(server.calls.map((c) => c['action']), ['status', 'chat']);
  });

  testWidgets('a web version without member alerts shows the reason', (
    t,
  ) async {
    final server = Server(member: true, refuse: true);
    await show(t, server);
    await openPage(t);
    expect(find.text('본인 계정으로 로그인하세요.'), findsOneWidget);
    expect(find.text('다시 불러오기'), findsOneWidget);
    expect(find.text('설정 저장'), findsNothing);
  });
}
