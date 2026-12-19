import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';

final account = {
  'account': 'bunny',
  'status': {'version': 1},
  'events': <Json>[],
};

Finder field(String label) => find.byKey(ValueKey(label));

/// Account actions live in the sheet behind the "name님" button.
Future<void> openAccountFor(WidgetTester t, Finder target) async {
  final account = find.byKey(const Key('account'));
  if (target.evaluate().isEmpty && account.evaluate().isNotEmpty) {
    await t.tap(account);
    await t.pumpAndSettle();
  }
}

Future<void> tap(WidgetTester t, String label) async {
  await openAccountFor(t, find.text(label));
  final button = find.text(label).last;
  await t.ensureVisible(button);
  await t.tap(button);
  await t.pumpAndSettle();
}

Future<void> openSettings(
  WidgetTester t,
  Transport endpoint, {
  bool mailEnabled = false,
}) async {
  Future<Json> fake(String op, Json body, String? key) async {
    if (op == 'sign-in') return {};
    if (op == 'data') return account;
    if (op == 'mail-options' && !mailEnabled) return {'enabled': false};
    return endpoint(op, body, key);
  }

  await t.pumpWidget(MaterialApp(home: Desk(transport: fake)));
  await t.enterText(find.byType(TextField).first, 'bunny');
  await t.enterText(find.byType(TextField).last, 'old password');
  await tap(t, '로그인');
  await tap(t, '계정 설정');
}

void main() {
  test(
    'new passwords check Unicode character length, spaces and confirmation before sending',
    () async {
      var sent = 0;
      final cloud = Cloud((op, body, key) async {
        sent++;
        return {'ok': true};
      });
      final user = Snapshot(account);
      for (final invalid in ['가나다라마바사', '🐰' * 7, ' ' * 8, 'a' * 257]) {
        await expectLater(
          cloud.recover('user', 'code', invalid, invalid),
          throwsA(isA<CloudError>()),
        );
        await expectLater(
          cloud.changePassword(user, 'old', invalid, invalid),
          throwsA(isA<CloudError>()),
        );
      }
      await expectLater(
        cloud.changePassword(user, 'old', 'abcdefgh', 'abcdefff'),
        throwsA(isA<CloudError>()),
      );
      expect(sent, 0);
      for (final valid in ['🐰' * 8, 'a' * 256]) {
        await cloud.recover('user', 'code', valid, valid);
        await cloud.changePassword(user, 'old', valid, valid);
      }
      expect(sent, 4);
    },
  );

  testWidgets('ID recovery with exactly eight characters returns to login', (
    t,
  ) async {
    int calls = 0;
    Future<Json> fake(String op, Json body, String? account) async {
      if (op == 'mail-options') return {'enabled': false};
      calls++;
      expect(op, 'recover');
      expect(account, isNull);
      expect(body, {
        'username': 'bunny',
        'code': 'saved-code',
        'password': '12345678',
        'confirm': '12345678',
      });
      return {'ok': true};
    }

    await t.pumpWidget(MaterialApp(home: Desk(transport: fake)));
    await tap(t, '비밀번호 찾기');
    expect(find.text('복구 이메일로 인증'), findsNothing);
    await t.enterText(field('아이디 또는 이메일'), 'Bunny');
    await t.enterText(field('복구 코드'), 'saved-code');
    await t.enterText(field('새 비밀번호 (8~256자)'), '12345678');
    await t.enterText(field('새 비밀번호 확인'), '12345678');
    await tap(t, '비밀번호 재설정');
    expect(calls, 1);
    expect(find.text('새 비밀번호로 로그인하세요.'), findsOneWidget);
    expect(find.text('로그인'), findsOneWidget);
  });

  testWidgets('owner recovery sends only the email and never signs in', (
    t,
  ) async {
    Future<Json> fake(String op, Json body, String? account) async {
      if (op == 'mail-options') throw const CloudError('not found', 404);
      expect(op, 'login');
      expect(account, isNull);
      expect(body, {'email': 'bunny@example.org'});
      return {};
    }

    await t.pumpWidget(MaterialApp(home: Desk(transport: fake)));
    await tap(t, '비밀번호 찾기');
    expect(find.text('복구 이메일로 인증'), findsNothing);
    await tap(t, '소유자 이메일');
    await t.enterText(field('등록한 이메일'), 'bunny@example.org');
    await tap(t, '복구 메일 받기');
    expect(find.textContaining('메일함을 확인하세요'), findsOneWidget);
    expect(find.text('로그인'), findsOneWidget);
  });

  testWidgets(
    'recovery code requires password and is only displayed in settings',
    (t) async {
      await openSettings(t, (op, body, key) async {
        expect(op, 'recovery-code');
        expect(key, 'bunny');
        expect(body, {'current': 'old password'});
        return {'code': 'issued-code'};
      });
      await t.enterText(field('현재 비밀번호'), 'old password');
      await tap(t, '복구 코드 발급');
      expect(find.text('issued-code'), findsOneWidget);
      await tap(t, '보관했어요');
      await tap(t, '계정 설정');
      expect(find.text('issued-code'), findsNothing);
    },
  );

  testWidgets(
    'changing password submits current and new password then clears session',
    (t) async {
      await openSettings(t, (op, body, key) async {
        expect(op, 'set-password');
        expect(key, 'bunny');
        expect(body, {
          'current': 'old password',
          'password': '12345678',
          'confirm': '12345678',
        });
        return {};
      });
      await tap(t, '비밀번호 변경');
      await t.enterText(field('현재 비밀번호'), 'old password');
      await t.enterText(field('새 비밀번호 (8~256자)'), '12345678');
      await t.enterText(field('새 비밀번호 확인'), '12345678');
      await tap(t, '비밀번호 변경');
      expect(find.text('새 비밀번호로 로그인하세요.'), findsOneWidget);
      expect(find.text('로그인'), findsOneWidget);
    },
  );

  testWidgets('expired session clears dashboard', (t) async {
    await openSettings(
      t,
      (op, body, key) async => throw const CloudError('Expired', 401),
    );
    await t.enterText(field('현재 비밀번호'), 'old password');
    await tap(t, '복구 코드 발급');
    expect(find.textContaining('세션이 만료'), findsOneWidget);
    expect(find.text('로그인'), findsOneWidget);
  });

  testWidgets(
    'ID account binds, confirms, removes recovery email with current password',
    (t) async {
      final calls = <String>[];
      await openSettings(t, (op, body, key) async {
        calls.add(op);
        expect(key, 'bunny');
        if (op == 'mail-options') {
          expect(body, isEmpty);
          return {'enabled': true};
        }
        expect(body, {
          'current': 'secret',
          if (op != 'mail-remove') 'email': 'Bunny@example.org',
          if (op == 'mail-confirm') 'otp': '01234567',
        });
        return {'ok': true};
      }, mailEnabled: true);
      await tap(t, '복구 이메일 관리');
      await t.enterText(field('현재 비밀번호'), 'secret');
      await t.enterText(field('복구 이메일'), 'Bunny@example.org');
      await tap(t, '인증번호 받기');
      await t.enterText(field('인증번호 8자리'), '0123456x');
      await tap(t, '인증번호 확인');
      expect(find.textContaining('8자리 숫자'), findsOneWidget);
      await t.enterText(field('인증번호 8자리'), '01234567');
      await tap(t, '인증번호 확인');
      expect(find.text('복구 이메일을 등록했습니다.'), findsOneWidget);
      await tap(t, '복구 이메일 관리');
      await tap(t, '복구 이메일 해제');
      await t.enterText(field('현재 비밀번호'), 'secret');
      await tap(t, '연결 해제');
      expect(calls, [
        'mail-options',
        'mail-bind',
        'mail-confirm',
        'mail-remove',
      ]);
    },
  );

  testWidgets(
    'ID email recovery uses an 8-digit code as the existing recover code',
    (t) async {
      final calls = <String>[];
      Future<Json> fake(String op, Json body, String? key) async {
        calls.add(op);
        expect(key, isNull);
        if (op == 'mail-options') {
          expect(body, isEmpty);
          return {'enabled': true};
        }
        if (op == 'mail-reset') {
          expect(body, {'username': 'bunny', 'email': 'bunny@example.org'});
        } else {
          expect(op, 'recover');
          expect(body, {
            'username': 'bunny',
            'code': '00000123',
            'password': 'abcdefgh',
            'confirm': 'abcdefgh',
          });
        }
        return {'ok': true};
      }

      await t.pumpWidget(MaterialApp(home: Desk(transport: fake)));
      await tap(t, '비밀번호 찾기');
      await tap(t, '복구 이메일로 인증');
      await t.enterText(field('아이디 또는 이메일'), 'Bunny');
      await t.enterText(field('복구 이메일'), 'bunny@example.org');
      await tap(t, '인증번호 받기');
      expect(find.textContaining('일치하는 경우에만'), findsOneWidget);
      await t.enterText(field('인증번호 8자리'), '00000123');
      await t.enterText(field('새 비밀번호 (8~256자)'), 'abcdefgh');
      await t.enterText(field('새 비밀번호 확인'), 'abcdefgh');
      await tap(t, '비밀번호 재설정');
      expect(find.text('새 비밀번호로 로그인하세요.'), findsOneWidget);
      expect(calls, ['mail-options', 'mail-reset', 'recover']);
    },
  );
}
