import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'reveal.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';
import 'package:luck_bunny/profile.dart';

void main() {
  test(
    'profile validation accepts Unicode names and supports partial clearing',
    () {
      expect(MemberProfile.input('   ', '').isEmpty, isTrue);
      for (final name in [
        '김마리',
        '정·하나',
        "O’Neil",
        "D'Angelo",
        'Jean-Luc',
        'É. Lee',
        'E\u0301lodie',
      ]) {
        expect(MemberProfile.input(' $name ', '').name, name);
      }
      for (final name in [
        'a' * 41,
        '123',
        '<b>이름</b>',
        '김\n이',
        '이름@메일',
        '...',
      ]) {
        expect(() => MemberProfile.input(name, ''), throwsA(isA<CloudError>()));
      }
      expect(MemberProfile.input('', '02 123-4567').phone, '021234567');
      expect(formatPhone('0212345678'), '02-1234-5678');
      expect(formatPhone('0311234567'), '031-123-4567');
      for (final phone in [
        '---',
        '\t',
        '12345678901',
        '010123456789',
        '010-1234',
        '+82 10 1234 5678',
        '0101234567a',
      ]) {
        expect(
          () => MemberProfile.input('', phone),
          throwsA(isA<CloudError>()),
        );
      }
    },
  );

  testWidgets(
    'profile is loaded on demand from a survey and does not enter the draft',
    (t) async {
      t.view.physicalSize = const Size(320, 735);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.reset);
      final calls = <String>[];
      Future<Json> send(String op, Json body, String? actor) async {
        calls.add(op);
        if (op == 'sign-in') return {};
        if (op == 'data')
          return {
            'account': 'bunny',
            'status': {'version': 8},
            'events': [
              <String, dynamic>{
                'id': 'one',
                'title': '여름 행사',
                'state': 'open',
                'saved': true,
              },
            ],
          };
        expect(actor, 'bunny');
        if (op == 'profile') {
          expect(body, {'action': 'load'});
          return {'name': '홍길동', 'phone': '01012345678', 'rev': 1};
        }
        expect(op, 'survey');
        expect(body, {'action': 'load', 'id': 'one'});
        return {
          'rev': 0,
          'document': {'url': '', 'answers': <Json>[]},
        };
      }

      Future<void> tap(String label) async {
        final target = find.text(label);
        await reveal(t, target);
        await t.ensureVisible(target);
        await t.pumpAndSettle();
        await t.tap(target);
        await t.pumpAndSettle();
      }

      await t.pumpWidget(MaterialApp(home: Desk(transport: send)));
      await t.enterText(find.byType(TextField).first, 'bunny');
      await t.enterText(find.byType(TextField).last, '12345678');
      await tap('로그인');
      await tap('여름 행사');
      await tap('설문 답변 · AI 초안');
      final answer = find.byWidgetPredicate(
        (w) => w is TextField && w.decoration?.labelText == '답변',
      );
      await t.ensureVisible(answer);
      await t.enterText(answer, '여름 일정이 궁금합니다.');
      await t.pumpAndSettle();
      expect(calls, ['sign-in', 'data', 'survey']);
      await tap('내 정보');
      expect(find.text('홍**'), findsOneWidget);
      expect(calls, ['sign-in', 'data', 'survey', 'profile']);
      await t.pageBack();
      await t.pumpAndSettle();
      expect(t.widget<TextField>(answer).controller!.text, '여름 일정이 궁금합니다.');
      for (final field in t.widgetList<TextField>(
        find.byType(TextField, skipOffstage: false),
      )) {
        expect(field.controller?.text, isNot(contains('홍길동')));
        expect(field.controller?.text, isNot(contains('01012345678')));
      }
      expect(t.takeException(), isNull);
    },
  );
}
