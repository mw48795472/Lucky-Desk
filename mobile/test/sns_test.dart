import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';
import 'package:luck_bunny/sns.dart';

const google = 'https://docs.google.com/forms/d/e/abcdefghi12345678/viewform';

Future<void> tap(WidgetTester t, Finder target) async {
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

void main() {
  test('stored platform names map to one SNS name', () {
    expect(snsName('인스타그램'), '인스타그램');
    expect(snsName('Instagram'), '인스타그램');
    expect(snsName('카카오톡'), '카카오');
    expect(snsName('카카오스토리'), '카카오');
    expect(snsName('Twitter'), 'X(트위터)');
    expect(snsName('SNS'), otherSns);
    for (final other in ['웹사이트', '네이버', '네이버폼', '구글폼', '']) {
      expect(snsName(other), isNull, reason: other);
    }
  });

  test(
    'a form entry that also asks for an Instagram comment is on Instagram',
    () {
      expect(
        eventSns({
          'platform': '웹사이트',
          'steps': '인스타그램 게시물에 댓글 남기고 구글폼 제출',
          'directUrl': google,
        }),
        {'인스타그램'},
      );
    },
  );

  test('links and steps add every SNS the event uses', () {
    expect(
      eventSns({
        'platform': '인스타그램',
        'steps': '공식 유튜브 구독 · 인스타그램 팔로우',
        'relatedLinks': [
          ['블로그', 'https://blog.naver.com/luckbunny/123'],
        ],
      }),
      {'인스타그램', '유튜브', '블로그'},
    );
    expect(
      eventSns({'platform': 'SNS', 'url': 'https://www.threads.net/@luck'}),
      {'스레드'},
    );
    expect(eventSns({'platform': 'SNS'}), {otherSns});
  });

  test('prizes and footers do not count as SNS', () {
    expect(
      eventSns({
        'platform': '웹사이트',
        'title': '유튜브 프리미엄 1개월 증정 퀴즈',
        'steps': '퀴즈를 풀고 카카오페이 상품권 받기',
      }),
      isEmpty,
    );
    expect(
      eventSns({'platform': '웹사이트', 'details': '설문에 답해 주세요.\n공식 인스타그램 @brand'}),
      isEmpty,
    );
    expect(
      eventSns({
        'platform': '웹사이트',
        'details': '설문 제출 후 인스타그램 게시물에 댓글을 남겨 주세요.',
      }),
      {'인스타그램'},
    );
  });

  testWidgets('pick by SNS and by how to enter, together', (t) async {
    t.view.physicalSize = const Size(390, 1600);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    Future<Json> send(String op, Json body, String? key) async {
      if (op == 'sign-in') return {};
      if (op == 'data') {
        return {
          'account': 'bunny',
          'status': {'version': 1},
          'events': [
            {
              'id': 'form',
              'title': '폼 이벤트',
              'state': 'open',
              'platform': '웹사이트',
              'steps': '구글폼 제출 후 인스타그램 게시물에 댓글',
              'directUrl': google,
            },
            {
              'id': 'ig',
              'title': '인스타 이벤트',
              'state': 'open',
              'platform': '인스타그램',
            },
            {
              'id': 'yt',
              'title': '유튜브 이벤트',
              'state': 'open',
              'platform': '유튜브',
            },
          ],
        };
      }
      throw StateError('unexpected $op');
    }

    await t.pumpWidget(MaterialApp(home: Desk(transport: send)));
    await t.enterText(find.byType(TextField).first, 'bunny');
    await t.enterText(find.byType(TextField).last, 'password');
    await t.tap(find.text('로그인'));
    await t.pumpAndSettle();
    await tap(t, find.byTooltip('SNS 선택'));
    expect(find.text('인스타그램').last, findsOneWidget);
    expect(find.text('웹사이트'), findsNothing);
    await tap(t, find.text('인스타그램').last);
    expect(find.text('폼 이벤트'), findsOneWidget);
    expect(find.text('인스타 이벤트'), findsOneWidget);
    expect(find.text('유튜브 이벤트'), findsNothing);
    await tap(t, find.byTooltip('응모 방식 선택'));
    expect(find.text('유튜브').hitTestable(), findsNothing);
    await tap(t, find.text('구글폼').last);
    expect(find.text('폼 이벤트'), findsOneWidget);
    expect(find.text('인스타 이벤트'), findsNothing);
  });
}
