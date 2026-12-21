import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/admin_page.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';

final now = DateTime.utc(2026, 12, 21, 12);
String hoursAgo(int h) => now.subtract(Duration(hours: h)).toIso8601String();

Json data({bool admin = true}) => {
  'account': 'owner1',
  'member': !admin,
  if (admin) 'admin': true,
  'status': {'version': 3},
  'events': <Json>[],
};

class Server {
  final calls = <Json>[];
  int? fail;
  late List<Json> members = [
    {
      'account': 'owner1',
      'owner': true,
      'joined': '2026-01-02T00:00:00Z',
      'lastSeen': hoursAgo(0),
      'events': 563,
      'entered': 40,
      'won': 3,
    },
    {
      'account': 'april',
      'joined': '2026-12-01T00:00:00Z',
      'lastSeen': hoursAgo(5),
      'events': 12,
      'entered': 5,
      'won': 1,
    },
    {
      'account': 'em0123456789abcdef0123456789abcd',
      'joined': '2026-11-03T00:00:00Z',
      'lastSeen': hoursAgo(24 * 20),
      'events': 2,
      'entered': 0,
      'won': 0,
      'suspended': true,
    },
  ];

  Json get overview => {
    'members': members,
    'collector': {
      'lastRun': hoursAgo(1),
      'lastSuccess': hoursAgo(8),
      'added24h': 14,
      'events': 563,
      'sources': [
        {'source': '프리티켓', 'state': 'ok', 'added': 9, 'checked': hoursAgo(1)},
        {
          'source': '이벤트하우스',
          'state': 'error',
          'added': 0,
          'checked': hoursAgo(1),
          'reason': '접속 차단',
        },
      ],
      'failures': [
        {'reason': 'blocked', 'label': '접속 차단', 'count': 6},
        {'reason': 'timeout', 'label': '시간 초과', 'count': 2},
      ],
      'ai': {'provider': 'Workers AI', 'requests24h': 21, 'limit': 300},
    },
  };

  Future<Json> send(String op, Json body, String? key) async {
    if (op == 'sign-in') return {};
    if (op == 'data') return data();
    if (op != 'admin') throw StateError('unexpected $op');
    calls.add(body);
    if (fail != null) throw CloudError('실패', fail!);
    final id = body['account'];
    switch (body['action']) {
      case 'suspend':
      case 'resume':
        for (final m in members) {
          if (m['account'] == id) m['suspended'] = body['action'] == 'suspend';
        }
      case 'delete':
        expect(body['confirm'], id);
        members = [
          for (final m in members)
            if (m['account'] != id) m,
        ];
    }
    return overview;
  }
}

Future<Server> open(WidgetTester t, {int? fail}) async {
  t.view.physicalSize = const Size(400, 900);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  final server = Server()..fail = fail;
  await t.pumpWidget(
    MaterialApp(
      home: AdminPage(
        account: Snapshot(data()),
        cloud: Cloud(server.send),
        now: () => now,
      ),
    ),
  );
  await t.pumpAndSettle();
  return server;
}

Future<void> tap(WidgetTester t, Finder finder) async {
  await t.ensureVisible(finder);
  await t.pumpAndSettle();
  await t.tap(finder);
  await t.pumpAndSettle();
}

void main() {
  testWidgets('the admin button shows only for the admin account', (t) async {
    for (final admin in [false, true]) {
      Future<Json> send(String op, Json body, String? key) async {
        if (op == 'sign-in') return {};
        if (op == 'data') return data(admin: admin);
        if (op == 'admin') return Server().overview;
        throw StateError('unexpected $op');
      }

      await t.pumpWidget(MaterialApp(home: Desk(transport: send)));
      await t.enterText(find.byType(TextField).first, 'owner1');
      await t.enterText(find.byType(TextField).last, '12345678');
      await t.tap(find.text('로그인'));
      await t.pumpAndSettle();
      await t.tap(find.byKey(const Key('account')));
      await t.pumpAndSettle();
      expect(
        find.byKey(const Key('admin')),
        admin ? findsOneWidget : findsNothing,
      );
      if (admin) {
        await tap(t, find.byKey(const Key('admin')));
        expect(find.text('april'), findsOneWidget);
      }
      await t.pumpWidget(const SizedBox());
    }
  });

  testWidgets('lists members with counts, search and the suspended filter', (
    t,
  ) async {
    await open(t);
    expect(find.text('owner1'), findsOneWidget);
    expect(find.text('소유자'), findsOneWidget);
    expect(find.text('이메일 회원 abcd'), findsOneWidget);
    expect(find.text('가입 2026. 12. 1. · 최근 접속 5시간 전'), findsOneWidget);
    expect(find.text('저장 563 · 응모 40 · 당첨 3'), findsOneWidget);
    expect(find.bySemanticsLabel('전체 회원 3명'), findsOneWidget);
    expect(find.bySemanticsLabel('7일 내 접속 2명'), findsOneWidget);
    expect(find.bySemanticsLabel('정지 1명'), findsOneWidget);

    await t.enterText(find.byKey(const Key('admin-search')), 'apr');
    await t.pumpAndSettle();
    expect(find.text('april'), findsOneWidget);
    expect(find.text('owner1'), findsNothing);

    await t.enterText(find.byKey(const Key('admin-search')), '');
    await tap(t, find.bySemanticsLabel('정지 1명'));
    expect(find.text('이메일 회원 abcd'), findsOneWidget);
    expect(find.text('april'), findsNothing);
  });

  testWidgets('suspends and resumes a member', (t) async {
    final server = await open(t);
    await tap(t, find.text('april'));
    await tap(t, find.text('이용 정지'));
    await tap(t, find.widgetWithText(FilledButton, '정지'));
    expect(server.calls.last, {'action': 'suspend', 'account': 'april'});
    expect(find.text('april 계정을 정지했어요.'), findsOneWidget);
    expect(find.bySemanticsLabel('정지 2명'), findsOneWidget);

    await tap(t, find.text('april'));
    await tap(t, find.text('정지 해제'));
    expect(server.calls.last, {'action': 'resume', 'account': 'april'});
    expect(find.bySemanticsLabel('정지 1명'), findsOneWidget);
  });

  testWidgets('deleting asks for the account id first', (t) async {
    final server = await open(t);
    await tap(t, find.text('april'));
    await tap(t, find.text('계정 삭제'));
    final delete = find.widgetWithText(FilledButton, '삭제');
    expect(t.widget<FilledButton>(delete).onPressed, isNull);
    await t.enterText(find.byKey(const Key('admin-delete-confirm')), 'apri');
    await t.pump();
    expect(t.widget<FilledButton>(delete).onPressed, isNull);
    await t.enterText(find.byKey(const Key('admin-delete-confirm')), 'april');
    await t.pump();
    await tap(t, delete);
    expect(server.calls.last, {
      'action': 'delete',
      'account': 'april',
      'confirm': 'april',
    });
    expect(find.text('april'), findsNothing);
    expect(find.text('april 계정을 삭제했어요.'), findsOneWidget);
  });

  testWidgets('the owner cannot be suspended or deleted', (t) async {
    final server = await open(t);
    await tap(t, find.text('owner1'));
    expect(find.text('소유자 계정은 정지하거나 삭제할 수 없어요.'), findsOneWidget);
    expect(find.text('이용 정지'), findsNothing);
    expect(find.text('계정 삭제'), findsNothing);
    expect(server.calls, [
      {'action': 'overview'},
    ]);
  });

  testWidgets('collector status warns when nothing succeeded for 6 hours', (
    t,
  ) async {
    await open(t);
    await tap(t, find.text('수집기·서버'));
    expect(find.text('수집이 멈춘 것 같아요'), findsOneWidget);
    expect(find.text('8시간 전'), findsOneWidget);
    expect(find.text('14건'), findsOneWidget);
    expect(find.text('프리티켓'), findsOneWidget);
    expect(find.text('1시간 전 · 0건 추가 · 접속 차단'), findsOneWidget);
    expect(find.text('6건'), findsOneWidget);
    expect(find.text('21 / 300회'), findsOneWidget);
  });

  testWidgets('explains a server without admin support or permission', (
    t,
  ) async {
    await open(t, fail: 404);
    expect(find.textContaining('서버에 관리자 기능이 아직 없어요'), findsOneWidget);
    await t.pumpWidget(const SizedBox());
    await open(t, fail: 403);
    expect(find.text('관리자 권한이 없는 계정이에요.'), findsOneWidget);
  });
}
