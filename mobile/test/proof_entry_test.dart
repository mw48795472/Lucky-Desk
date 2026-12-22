import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/main.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/proof_page.dart';

void main() {
  testWidgets(
    'filter and detail open the local helper without changing event status',
    (t) async {
      t.view.physicalSize = const Size(320, 740);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.reset);
      final calls = <String>[];
      Future<Json> send(String op, Json fields, String? key) async {
        calls.add(op);
        if (op == 'sign-in') return {};
        if (op == 'data')
          return {
            'account': 'bunny',
            'status': {'version': 2},
            'events': [
              {
                'id': '1',
                'title': '혼합 행사',
                'state': 'open',
                'saved': true,
                'platform': '인스타그램',
                'conditions': [
                  {'key': 'capture', 'kind': 'required'},
                ],
                'channelPage': ['구독', 'https://www.youtube.com/@bunny'],
                'directUrl':
                    'https://docs.google.com/forms/d/e/123456789abcdef/viewform',
              },
              {'id': '2', 'title': '기타 행사', 'state': 'open', 'saved': true},
            ],
          };
        throw StateError('unexpected network request');
      }

      Future<void> tap(Finder target) async {
        if (target.evaluate().isEmpty) {
          await t.scrollUntilVisible(
            target,
            200,
            scrollable: find.byType(Scrollable).first,
          );
        }
        await t.ensureVisible(target);
        await t.pumpAndSettle();
        await t.tap(target);
        await t.pumpAndSettle();
      }

      await t.pumpWidget(MaterialApp(home: Desk(transport: send)));
      await t.enterText(find.byType(TextField).first, 'bunny');
      await t.enterText(find.byType(TextField).last, '12345678');
      await tap(find.text('로그인'));
      await tap(find.text('기타 행사'));
      await tap(find.text('구독 인증 캡처'));
      expect(find.byType(ProofPage), findsOneWidget);
      expect(find.text('구독 페이지 열기'), findsNothing);
      await t.pageBack();
      await t.pumpAndSettle();
      await tap(find.text('닫기'));
      await tap(find.byTooltip('응모 방식 선택'));
      await tap(find.text('구독 인증'));
      expect(find.text('기타 행사'), findsNothing);
      expect(find.byTooltip('설문 초안 열기'), findsOneWidget);
      expect(find.byTooltip('댓글 초안 열기'), findsOneWidget);
      await tap(find.text('인증 캡처'));
      expect(find.text('구독 페이지 열기'), findsOneWidget);
      expect(find.text('응모 페이지 열기'), findsOneWidget);
      expect(find.text('캡처 이미지 선택'), findsOneWidget);
      expect(calls, ['sign-in', 'data']);
      expect(t.takeException(), isNull);
    },
  );
}
