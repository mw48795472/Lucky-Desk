import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';

const opaque = 'em0123456789abcdef0123456789abcd';

Json data(String account) => {
  'account': account,
  'status': {'version': 1},
  'events': <Json>[],
};

void main() {
  test('reject invalid signup fields before preparing an account', () async {
    var calls = 0;
    final cloud = Cloud((op, body, key) async {
      calls++;
      return {};
    });
    for (final id in [
      'a' * 33,
      'abc',
      '_abcd',
      'bad id',
      'a@b',
      '한글@example.org',
      '${'a' * 250}@example.org',
    ]) {
      await expectLater(
        cloud.register(id, '12345678', '12345678'),
        throwsA(isA<CloudError>()),
      );
    }
    await expectLater(
      cloud.register('bunny', '1234567', '1234567'),
      throwsA(isA<CloudError>()),
    );
    await expectLater(
      cloud.register('bunny', '12345678', 'other'),
      throwsA(isA<CloudError>()),
    );
    expect(calls, 0);
  });

  test(
    'email login, recovery and account header use the correct identities',
    () async {
      final cloud = Cloud((op, body, key) async {
        if (op == 'password-login') expect(body['email'], 'a@example.org');
        if (op == 'recover') expect(body['username'], 'a@example.org');
        if (op == 'mark') expect(key, opaque);
        return op == 'data' ? data(opaque) : {'ok': true};
      });
      final snapshot = await cloud.login('A@example.org', 'secret');
      expect(snapshot.displayName, '내 계정');
      await cloud.mark(snapshot, 'e', {'saved': true});
      await cloud.recover('A@example.org', 'code', 'abcdefgh', 'abcdefgh');
    },
  );

  for (final input in ['Bun_04.t-x', 'Bunny@Example.org']) {
    testWidgets(
      'native signup prepares cookie and never attaches owner data with $input',
      (t) async {
        final ops = <String>[];
        Future<Json> fake(String op, Json body, String? key) async {
          ops.add(op);
          expect(key, isNull);
          if (op == 'signup-info') {
            expect(body, isEmpty);
            return {'ready': true};
          }
          if (op == 'register') {
            expect(body, {
              'username': input.toLowerCase(),
              'password': '12345678',
              'confirm': '12345678',
              'attach': false,
            });
            return {};
          }
          expect(op, 'data');
          return data(input.contains('@') ? opaque : input.toLowerCase());
        }

        await t.pumpWidget(MaterialApp(home: Desk(transport: fake)));
        await t.tap(find.text('회원가입'));
        await t.pumpAndSettle();
        expect(find.text('비밀번호 찾기'), findsNothing);
        await t.enterText(find.byType(TextField).at(0), input);
        await t.enterText(find.byType(TextField).at(1), '12345678');
        await t.enterText(find.byType(TextField).at(2), '12345678');
        await t.ensureVisible(find.text('가입하기'));
        await t.tap(find.text('가입하기'));
        await t.pumpAndSettle();
        expect(ops, ['signup-info', 'register', 'data']);
        expect(find.textContaining(opaque), findsNothing);
        expect(find.byKey(const Key('account')), findsOneWidget);
      },
    );
  }

  testWidgets(
    'failed login retains identifier and hides the entered password',
    (t) async {
      Future<Json> fake(String op, Json body, String? key) async {
        expect(op, 'sign-in');
        expect(body, {'username': 'bunny', 'password': 'failed'});
        throw const CloudError('denied', 401);
      }

      await t.pumpWidget(MaterialApp(home: Desk(transport: fake)));
      await t.enterText(find.byType(TextField).first, 'Bunny');
      await t.enterText(find.byType(TextField).last, 'failed');
      await t.tap(find.byTooltip('비밀번호 보기'));
      await t.pumpAndSettle();
      expect(
        t.widget<TextField>(find.byType(TextField).last).obscureText,
        isFalse,
      );
      await t.tap(find.text('로그인'));
      await t.pumpAndSettle();
      expect(
        t.widget<TextField>(find.byType(TextField).last).obscureText,
        isTrue,
      );
      expect(
        t.widget<TextField>(find.byType(TextField).last).controller?.text,
        '',
      );
      expect(
        t.widget<TextField>(find.byType(TextField).first).controller?.text,
        'Bunny',
      );
      expect(find.textContaining('비밀번호를 확인하세요'), findsOneWidget);
    },
  );
}
