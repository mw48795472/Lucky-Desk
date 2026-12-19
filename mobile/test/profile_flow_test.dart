import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';

const _member = 'em0123456789abcdef0123456789abcd';
const _first = {'name': '홍길동', 'phone': '01012345678', 'rev': 1};
const _save = {
  'action': 'save',
  'name': '홍길동',
  'phone': '01012345678',
  'rev': 0,
};

class _Server {
  final calls = <String>[];
  final profiles = <Json>[];
  final actors = <String?>[];
  Json? registration;
  String sessionAccount = _member;
  Json current = {'name': '', 'phone': '', 'rev': 0};
  CloudError? failSave;

  Future<Json> send(String op, Json body, String? account) async {
    calls.add(op);
    actors.add(account);
    switch (op) {
      case 'signup-info':
        return {'ready': true};
      case 'register':
        registration = body;
        return {'registeredAccount': _member};
      case 'data':
        return {
          'account': sessionAccount,
          'status': {'version': 1},
          'events': <Json>[],
        };
      case 'profile':
        profiles.add(body);
        if (body['action'] == 'save') {
          if (failSave != null) throw failSave!;
          current = {
            'name': body['name'],
            'phone': body['phone'],
            'rev': (body['rev'] as int) + 1,
          };
        }
        return current;
      default:
        fail('Unexpected operation $op');
    }
  }
}

Finder _field(String label) => find.byWidgetPredicate(
  (w) => w is TextField && w.decoration?.labelText == label,
);

/// Account actions live in the sheet behind the "name님" button.
Future<void> openAccountFor(WidgetTester t, Finder target) async {
  final account = find.byKey(const Key('account'));
  if (target.evaluate().isEmpty && account.evaluate().isNotEmpty) {
    await t.tap(account);
    await t.pumpAndSettle();
  }
}

Future<void> _press(WidgetTester t, Finder target) async {
  await openAccountFor(t, target);
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

Future<void> _tap(WidgetTester t, String label) => _press(t, find.text(label));

Future<void> _type(WidgetTester t, String label, String text) async {
  await t.ensureVisible(_field(label));
  await t.enterText(_field(label), text);
  await t.pumpAndSettle();
}

Future<void> _join(
  WidgetTester t,
  _Server server, {
  String phone = '010-1234-5678',
}) async {
  t.view.physicalSize = const Size(390, 844);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  await t.pumpWidget(MaterialApp(home: Desk(transport: server.send)));
  await _tap(t, '회원가입');
  await _type(t, '아이디 또는 이메일', 'Guest@example.org');
  await _type(t, '비밀번호', '12345678');
  await _type(t, '비밀번호 확인', '12345678');
  await _type(t, '이름', '홍길동');
  await _type(t, '전화번호', phone);
  await _tap(t, '가입하기');
}

void main() {
  testWidgets('reject an incomplete phone before any signup request', (
    t,
  ) async {
    final server = _Server();
    await _join(t, server, phone: '010-123');
    expect(server.calls, isEmpty);
    expect(find.text('가입하기'), findsOneWidget);
    expect(find.textContaining('전화번호는 0으로 시작'), findsOneWidget);
    expect(t.widget<TextField>(_field('이름')).controller!.text, '홍길동');
  });

  testWidgets('do not save details to a different account after registration', (
    t,
  ) async {
    final server = _Server()
      ..sessionAccount = 'em0123456789abcdef0123456789abce';
    await _join(t, server);
    expect(server.calls.take(3), ['signup-info', 'register', 'data']);
    expect(server.profiles, isEmpty);
    expect(server.calls, isNot(contains('profile')));
    expect(find.text('로그인'), findsOneWidget);
    expect(find.textContaining('다시 로그인'), findsOneWidget);
    expect(find.byKey(const Key('account')), findsNothing);
  });

  testWidgets(
    'store optional details separately and mask each value until requested',
    (t) async {
      final server = _Server();
      await _join(t, server);
      expect(server.calls, ['signup-info', 'register', 'data', 'profile']);
      expect(server.actors, [null, null, null, _member]);
      expect(server.registration, {
        'username': 'guest@example.org',
        'password': '12345678',
        'confirm': '12345678',
        'attach': false,
      });
      expect(server.profiles, [_save]);
      expect(find.textContaining('홍길동'), findsNothing);
      final copied = <String>[];
      final messenger = t.binding.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
        if (call.method == 'Clipboard.setData') {
          copied.add(call.arguments['text'] as String);
        }
        return null;
      });
      addTearDown(
        () => messenger.setMockMethodCallHandler(SystemChannels.platform, null),
      );
      await _tap(t, '내 정보');
      expect(server.profiles.last, {'action': 'load'});
      expect(server.actors.last, _member);
      expect(find.text('홍**'), findsOneWidget);
      expect(find.text('010-****-5678'), findsOneWidget);
      expect(find.textContaining('홍길동'), findsNothing);
      expect(find.textContaining('1234'), findsNothing);
      await _press(t, find.byTooltip('이름 보기'));
      expect(find.text('홍길동'), findsOneWidget);
      expect(find.text('010-****-5678'), findsOneWidget);

      expect(copied, isEmpty);
      await _press(t, find.byTooltip('이름 복사'));
      await _press(t, find.byTooltip('전화번호 복사'));
      expect(copied, ['홍길동', '01012345678']);
      expect(server.profiles.length, 2);
    },
  );

  testWidgets('retry only the profile after the account was already created', (
    t,
  ) async {
    final server = _Server()..failSave = const CloudError('저장 실패', 503);
    await _join(t, server);
    expect(find.byKey(const Key('account')), findsOneWidget);
    expect(server.profiles, [_save]);
    server.failSave = null;
    await _tap(t, '내 정보');
    expect(find.textContaining('홍길동'), findsNothing);
    await _tap(t, '정보 입력');
    expect(t.widget<TextField>(_field('이름')).controller!.text, '홍길동');
    expect(
      t.widget<TextField>(_field('전화번호')).controller!.text.replaceAll('-', ''),
      '01012345678',
    );
    await _tap(t, '저장하기');
    expect(server.calls.where((op) => op == 'register'), hasLength(1));
    expect(server.profiles, [
      _save,
      {'action': 'load'},
      _save,
    ]);
    expect(server.current, _first);
    expect(find.text('홍**'), findsOneWidget);
  });

  testWidgets('clear both fields only after saving and hide copy controls', (
    t,
  ) async {
    final server = _Server();
    await _join(t, server);
    await _tap(t, '내 정보');
    await _tap(t, '정보 수정');
    await _tap(t, '모두 지우기');
    expect(t.widget<TextField>(_field('이름')).controller!.text, isEmpty);
    expect(t.widget<TextField>(_field('전화번호')).controller!.text, isEmpty);
    expect(server.current, _first);
    expect(server.profiles.length, 2);
    await _tap(t, '저장하기');
    expect(server.profiles.last, {
      'action': 'save',
      'name': '',
      'phone': '',
      'rev': 1,
    });
    expect(server.current, {'name': '', 'phone': '', 'rev': 2});
    expect(find.text('미등록'), findsNWidgets(2));
    expect(find.byTooltip('이름 복사'), findsNothing);
    expect(find.byTooltip('전화번호 복사'), findsNothing);
    expect(find.text('정보 입력'), findsOneWidget);
  });

  testWidgets(
    'conflicting changes require an explicit reload and a fresh revision',
    (t) async {
      final server = _Server();
      await _join(t, server);
      await _tap(t, '내 정보');
      await _tap(t, '정보 수정');
      await _type(t, '이름', '김새봄');
      server.current = {..._first, 'phone': '01056781234', 'rev': 2};
      server.failSave = const CloudError('충돌', 409);
      await _tap(t, '저장하기');
      expect(find.textContaining('다른 기기에서 내 정보가 바뀌었습니다'), findsOneWidget);
      expect(t.widget<TextField>(_field('이름')).controller!.text, '김새봄');
      expect(server.profiles.last, {..._save, 'name': '김새봄', 'rev': 1});
      expect(server.profiles.length, 3);
      final save = find.widgetWithText(FilledButton, '저장하기');
      expect(t.widget<FilledButton>(save).onPressed, isNull);
      server.failSave = null;
      await _tap(t, '최신 정보 불러오기');
      expect(server.profiles.last, {'action': 'load'});
      expect(find.text('010-****-1234'), findsOneWidget);
      await _tap(t, '정보 수정');
      await _type(t, '이름', '김새봄');
      await _tap(t, '저장하기');
      expect(server.profiles.last, {
        ..._save,
        'name': '김새봄',
        'phone': '01056781234',
        'rev': 2,
      });
      expect(find.text('김**'), findsOneWidget);
      expect(server.actors.skip(3), everyElement(_member));
    },
  );
}
