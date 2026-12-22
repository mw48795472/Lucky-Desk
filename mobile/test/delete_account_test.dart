import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';

import 'account_test.dart' show tap;

Future<List<Json>> signIn(
  WidgetTester t, {
  bool owner = false,
  int? fail,
}) async {
  final sent = <Json>[];
  Future<Json> send(String op, Json body, String? key) async {
    if (op == 'sign-in') return {};
    if (op == 'mail-options') return {'enabled': false};
    if (op == 'data') {
      return {
        'account': 'bunny',
        'member': !owner,
        'status': {'version': 1},
        'events': <Json>[],
      };
    }
    sent.add({'op': op, ...body});
    if (fail != null) throw CloudError('없음', fail);
    return {'ok': true};
  }

  t.view.physicalSize = const Size(400, 900);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  await t.pumpWidget(MaterialApp(home: Desk(transport: send)));
  await t.enterText(find.byType(TextField).first, 'bunny');
  await t.enterText(find.byType(TextField).last, 'old password');
  await tap(t, '로그인');
  await tap(t, '계정 설정');
  return sent;
}

FilledButton submit(WidgetTester t) =>
    t.widget<FilledButton>(find.widgetWithText(FilledButton, '계정 영구 삭제'));

void main() {
  testWidgets('a member deletes the account after confirming', (t) async {
    final sent = await signIn(t);
    await t.tap(find.byKey(const Key('delete-account')));
    await t.pumpAndSettle();
    expect(find.textContaining('되돌릴 수 없어요'), findsOneWidget);
    expect(submit(t).onPressed, isNull);

    await t.enterText(find.byKey(const ValueKey('현재 비밀번호')), 'old password');
    await t.tap(find.byKey(const Key('delete-understood')));
    await t.pump();
    expect(submit(t).onPressed, isNotNull);
    await t.tap(find.widgetWithText(FilledButton, '계정 영구 삭제'));
    await t.pumpAndSettle();

    expect(sent, [
      {'op': 'delete-account', 'current': 'old password', 'confirm': 'bunny'},
    ]);
    expect(find.text('로그인'), findsWidgets);
    expect(find.text('계정과 저장한 기록을 삭제했어요. 그동안 이용해 주셔서 고마워요.'), findsOneWidget);
  });

  testWidgets('without server support it points to the request page', (
    t,
  ) async {
    await signIn(t, fail: 404);
    await t.tap(find.byKey(const Key('delete-account')));
    await t.pumpAndSettle();
    await t.enterText(find.byKey(const ValueKey('현재 비밀번호')), 'old password');
    await t.tap(find.byKey(const Key('delete-understood')));
    await t.pump();
    await t.tap(find.widgetWithText(FilledButton, '계정 영구 삭제'));
    await t.pumpAndSettle();
    expect(find.textContaining('삭제 요청 페이지에서 요청해 주세요'), findsOneWidget);
    expect(find.text('삭제 요청 페이지 열기'), findsOneWidget);
    await t.tap(find.text('취소'));
    await t.pumpAndSettle();
    expect(find.byKey(const Key('delete-account')), findsOneWidget);
  });

  testWidgets('the owner account has no delete button', (t) async {
    await signIn(t, owner: true);
    expect(find.text('계정 설정'), findsWidgets);
    expect(find.byKey(const Key('delete-account')), findsNothing);
  });

  testWidgets('the privacy policy is linked before signing in', (t) async {
    await t.pumpWidget(
      MaterialApp(home: Desk(transport: (op, body, key) async => {})),
    );
    expect(find.byKey(const Key('privacy')), findsOneWidget);
    await t.tap(find.text('회원가입'));
    await t.pumpAndSettle();
    expect(find.textContaining('만 14세 미만은 가입할 수 없어요'), findsOneWidget);
    expect(find.byKey(const Key('privacy')), findsOneWidget);
  });
}
