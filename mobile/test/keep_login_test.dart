import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';
import 'package:luck_bunny/phone_store.dart';

class FakeStore extends PhoneStore {
  bool keep;
  Map<String, String>? login;
  final calls = <String>[];
  FakeStore({this.keep = false, this.login});
  @override
  Future<bool> canKeepLogin() async => true;
  @override
  Future<bool> keepLogin() async => keep;
  @override
  Future<void> setKeepLogin(bool value) async {
    calls.add('keep $value');
    keep = value;
  }

  @override
  Future<Map<String, String>?> readLogin() async => login;
  @override
  Future<void> saveLogin(Map<String, String> cookies) async {
    calls.add('save');
    login = cookies;
  }

  @override
  Future<void> clearLogin() async {
    calls.add('clear');
    login = null;
  }

  @override
  Future<Map<String, Json>> counts(String account) async => {};
  @override
  Future<void> saveCounts(String account, Map<String, Json> counts) async {}
}

Json data() => {
  'account': 'bunny',
  'status': {'version': 1},
  'today': '2026-12-21',
  'events': [
    {'id': 'a', 'title': '봄 설문', 'state': 'open', 'saved': false},
  ],
};

void main() {
  testWidgets('checkbox choice is remembered at login', (t) async {
    final store = FakeStore();
    final ops = <String>[];
    await t.pumpWidget(
      MaterialApp(
        home: Desk(
          store: store,
          transport: (op, body, key) async {
            ops.add(op);
            return op == 'data' ? data() : {};
          },
        ),
      ),
    );
    await t.pumpAndSettle();
    final box = find.byKey(const Key('keep-login'));
    expect(box, findsOneWidget);
    expect(find.text('로그인 상태 유지'), findsOneWidget);
    await t.tap(box);
    await t.pump();
    await t.enterText(find.byType(TextField).first, 'bunny');
    await t.enterText(find.byType(TextField).last, 'secret-pass');
    await t.tap(find.text('로그인'));
    await t.pumpAndSettle();
    expect(ops, ['sign-in', 'data']);
    expect(store.calls.first, 'keep true');
    expect(find.byKey(const Key('account')), findsOneWidget);
  });

  testWidgets('a kept login opens the dashboard and logout forgets it', (
    t,
  ) async {
    final store = FakeStore(keep: true, login: {'__Host-lucky-account': 'x'});
    final ops = <String>[];
    await t.pumpWidget(
      MaterialApp(
        home: Desk(
          store: store,
          transport: (op, body, key) async {
            ops.add(op);
            return op == 'data' ? data() : {};
          },
        ),
      ),
    );
    await t.pumpAndSettle();
    expect(ops, ['data']);
    expect(find.text('bunny님'), findsOneWidget);
    expect(find.text('대시보드'), findsOneWidget);
    await t.tap(find.byKey(const Key('account')));
    await t.pumpAndSettle();
    // Logout sits at the bottom of the account sheet, below the menus.
    await t.ensureVisible(find.text('로그아웃'));
    await t.pumpAndSettle();
    await t.tap(find.text('로그아웃'));
    await t.pumpAndSettle();
    expect(ops.last, 'logout');
    expect(store.calls, contains('clear'));
    expect(store.login, isNull);
    expect(find.text('로그인 상태 유지'), findsOneWidget);
  });

  testWidgets('an expired kept login asks to sign in again', (t) async {
    final store = FakeStore(keep: true, login: {'__Host-lucky-account': 'x'});
    await t.pumpWidget(
      MaterialApp(
        home: Desk(
          store: store,
          transport: (op, body, key) async =>
              throw const CloudError('세션 만료', 401),
        ),
      ),
    );
    await t.pumpAndSettle();
    expect(store.login, isNull);
    expect(find.text('로그인 유지 기간이 끝났어요. 다시 로그인하세요.'), findsOneWidget);
    expect(find.byKey(const Key('account')), findsNothing);
  });
}
