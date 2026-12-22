import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';

void main() {
  testWidgets('the account menu is only as tall as its buttons', (t) async {
    t.view.physicalSize = const Size(390, 844);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    Future<Json> send(String op, Json body, String? key) async => op == 'data'
        ? {
            'account': 'bunny',
            'status': {'version': 1},
            'events': <Json>[],
          }
        : {};
    await t.pumpWidget(MaterialApp(home: Desk(transport: send)));
    await t.enterText(find.byType(TextField).first, 'bunny');
    await t.enterText(find.byType(TextField).last, 'password');
    await t.tap(find.text('로그인'));
    await t.pumpAndSettle();
    await t.tap(find.byKey(const Key('account')));
    await t.pumpAndSettle();
    final card = find.ancestor(
      of: find.text('로그아웃'),
      matching: find.byWidgetPredicate(
        (w) =>
            w is Container &&
            w.decoration is BoxDecoration &&
            (w.decoration as BoxDecoration).color == pine,
      ),
    );
    expect(t.getSize(card.first).height, lessThan(844 / 2));
  });
}
