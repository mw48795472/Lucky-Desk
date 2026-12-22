import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'reveal.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';

Json payload([String account = 'bunny', String state = 'open']) => {
  'account': account,
  'status': {'version': 7},
  'events': [
    {'id': 'a', 'title': '봄 설문', 'host': '도서관', 'state': state, 'saved': false},
  ],
};

void main() {
  test('email login and account isolation', () async {
    final api = Cloud((op, body, key) async {
      if (op == 'password-login') {
        expect(body, {'email': 'a@example.org', 'password': 'pass'});
        return {};
      }
      expect(op, 'data');
      return payload(key == null ? '' : 'another');
    });
    final first = await api.login('a@example.org', 'pass');
    expect(first.key, '@email');
    await expectLater(api.load(first), throwsA(isA<CloudError>()));
  });

  testWidgets('event detail offers the KakaoTalk channel to add', (t) async {
    Future<Json> fake(String op, Json body, String? account) async {
      if (op != 'data') return {};
      final data = payload();
      (data['events'] as List).first.addAll({
        'steps': '소방청 카카오톡 채널 친구 추가 후 네이버폼 제출',
        'relatedLinks': [
          ['카카오톡 채널 추가 · 소방청', 'https://pf.kakao.com/_LxixfhC/friend'],
        ],
      });
      return data;
    }

    await t.pumpWidget(MaterialApp(home: Desk(transport: fake)));
    await t.enterText(find.byType(TextField).first, 'bunny');
    await t.enterText(find.byType(TextField).last, 'test');
    await t.tap(find.text('로그인'));
    await t.pumpAndSettle();
    await reveal(t, find.text('봄 설문'));
    await t.tap(find.text('봄 설문'));
    await t.pumpAndSettle();
    expect(find.text('추가할 카카오톡 채널'), findsOneWidget);
    expect(find.text('채널 추가 열기'), findsOneWidget);
  });

  for (final conflict in [false, true]) {
    testWidgets('record update with version conflict=$conflict', (t) async {
      int writes = 0;
      String state = 'open';
      Future<Json> fake(String op, Json body, String? account) async {
        if (op == 'sign-in') {
          expect(body, {'username': 'bunny', 'password': 'test'});
          return {};
        }
        if (op == 'data') return payload('bunny', state);
        expect(op, 'mark');
        expect(account, 'bunny');
        expect(body, {
          'id': 'a',
          'state': 'entered',
          'memo': '확인',
          'saved': true,
          'version': 7,
        });
        writes++;
        if (conflict) throw const CloudError('버전 충돌', 409);
        state = 'entered';
        return {};
      }

      await t.pumpWidget(MaterialApp(home: Desk(transport: fake)));
      await t.enterText(find.byType(TextField).first, 'bunny');
      await t.enterText(find.byType(TextField).last, 'test');
      await t.tap(find.text('로그인'));
      await t.pumpAndSettle();
      await reveal(t, find.text('봄 설문'));
      await t.tap(find.text('봄 설문'));
      await t.pumpAndSettle();
      expect(find.text('설문 답변 · AI 초안'), findsNothing);
      expect(find.text('구독 인증 캡처'), findsNothing);
      expect(find.text('저장한 이벤트에서 AI 초안과 인증 캡처를 사용할 수 있어요.'), findsOneWidget);
      await t.tap(find.byTooltip('저장 표시'));
      await t.ensureVisible(find.text('응모 완료').last);
      await t.pumpAndSettle();
      await t.tap(find.text('응모 완료').last);
      await t.ensureVisible(find.byType(TextField).last);
      await t.enterText(find.byType(TextField).last, '확인');
      await t.ensureVisible(find.text('웹앱에 기록 저장'));
      await t.tap(find.text('웹앱에 기록 저장'));
      await t.pumpAndSettle();
      expect(writes, 1);
      expect(
        find.textContaining(conflict ? '버전 충돌' : '웹앱에 저장했습니다.'),
        findsOneWidget,
      );
      await t.tap(find.byKey(const Key('account')));
      await t.pumpAndSettle();
      expect(
        find.descendant(
          of: find.byKey(const Key('account-hero')),
          matching: find.text('bunny님'),
        ),
        findsOneWidget,
      );
      expect(
        t.widget<Semantics>(find.byKey(const Key('stat-응모'))).properties.label,
        conflict ? '응모 0건' : '응모 1건',
      );
    });
  }
}
