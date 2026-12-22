import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart' show Json;
import 'package:luck_bunny/result_check.dart';

Json event(
  String id,
  String state, {
  String announcement = '',
  String end = '',
}) => {
  'id': id,
  'title': '이벤트 $id',
  'host': '주최사',
  'state': state,
  'announcement': announcement,
  'end': end,
  'url': 'https://example.com/$id',
  'result': '',
};

void main() {
  const today = '2026-12-22';
  final events = [
    event('past', 'entered', announcement: '2026-12-20'),
    event('today', 'entered', announcement: today),
    event('future', 'entered', announcement: '2027-01-05'),
    event('old', 'entered', end: '2026-12-01'),
    event('recent', 'entered', end: '2026-12-15'),
    event('open', 'open', announcement: '2026-12-01'),
    event('won', 'won', announcement: '2026-12-01'),
  ];

  test('only entered events past their announcement or grace period', () {
    expect(dueResults(events, today).map((e) => e['id']), [
      'old',
      'past',
      'today',
    ]);
  });

  test('links include the notice, a result URL and a search', () {
    final links = resultLinks({
      ...event('x', 'entered'),
      'result': '2026.12.20 https://example.com/winners 에서 발표',
    });
    expect(links.map((l) => l.$1), ['발표 안내', '원문 공지', '당첨자 발표 검색']);
    expect(links.first.$2, 'https://example.com/winners');
    expect(
      Uri.parse(links.last.$2).queryParameters['query'],
      '주최사 이벤트 x 당첨자 발표',
    );
  });

  test('an Instagram event links the organizer, stories, post and DMs', () {
    final links = resultLinks({
      ...event('ig', 'entered'),
      'title': '봄 기대평 이벤트',
      'steps': '1. @luck.shop 계정 팔로우\n2. 친구 @april 태그 댓글',
      'url': 'https://www.instagram.com/p/abcD_4/?igsh=x',
    });
    expect(links.map((l) => l.$1), [
      '게시물 · 내 댓글 확인',
      '@luck.shop 프로필',
      '@luck.shop 스토리',
      '인스타 DM함',
      '당첨자 발표 검색',
    ]);
    final urls = {for (final (label, url) in links) label: url};
    expect(urls['@luck.shop 프로필'], 'https://www.instagram.com/luck.shop/');
    expect(
      urls['@luck.shop 스토리'],
      'https://www.instagram.com/stories/luck.shop/',
    );
    expect(urls['인스타 DM함'], instagramInbox);
  });

  test('a Facebook event links its page and post, without stories or DMs', () {
    final links = resultLinks({
      ...event('fb', 'entered'),
      'url': 'https://www.facebook.com/luckpage/posts/123',
    });
    expect(links.map((l) => l.$1), [
      '게시물 · 내 댓글 확인',
      '@luckpage 프로필',
      '당첨자 발표 검색',
    ]);
  });

  test('an Instagram notice without a post still links the inbox', () {
    final links = resultLinks({
      ...event('note', 'entered'),
      'steps': '인스타그램 @host_kr 팔로우 후 DM 확인',
    });
    expect(links.map((l) => l.$1), [
      '원문 공지',
      '@host_kr 프로필',
      '@host_kr 스토리',
      '인스타 DM함',
      '당첨자 발표 검색',
    ]);
  });

  testWidgets('the DM link comes with a warning about fake winner DMs', (
    tester,
  ) async {
    final opened = <String>[];
    await tester.pumpWidget(
      MaterialApp(
        home: ResultCheckPage(
          events: [
            {
              ...event('ig', 'entered', announcement: '2026-12-20'),
              'steps': '@luck.shop 팔로우',
              'url': 'https://www.instagram.com/p/abcD_4',
            },
            event('plain', 'entered', announcement: '2026-12-20'),
          ],
          today: today,
          open: (_, url) async => opened.add(url),
          onMark: (ids, state) async => [],
        ),
      ),
    );
    expect(find.textContaining('사칭일 수 있어요'), findsOneWidget);
    await tester.tap(find.text('인스타 DM함'));
    await tester.pumpAndSettle();
    expect(opened, [instagramInbox]);
  });

  testWidgets('records one or many and drops them from the list', (
    tester,
  ) async {
    final marked = <(List<String>, String)>[];
    var current = [...events];
    await tester.pumpWidget(
      MaterialApp(
        home: ResultCheckPage(
          events: current,
          today: today,
          open: (_, _) async {},
          onMark: (ids, state) async {
            marked.add((ids, state));
            current = [
              for (final e in current)
                ids.contains(e['id']) ? {...e, 'state': state} : e,
            ];
            return current;
          },
        ),
      ),
    );
    expect(find.text('이벤트 old'), findsOneWidget);
    await tester.tap(find.widgetWithText(OutlinedButton, '당첨').first);
    await tester.pumpAndSettle();
    expect(marked.single.$1, ['old']);
    expect(marked.single.$2, 'won');
    expect(find.text('이벤트 old'), findsNothing);
    await tester.tap(find.text('전체 선택 (2건)'));
    await tester.pump();
    await tester.tap(find.text('선택 미당첨 (2)'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('기록'));
    await tester.pumpAndSettle();
    expect(marked.last.$2, 'lost');
    expect(marked.last.$1.toSet(), {'past', 'today'});
    expect(find.text('확인할 발표가 없어요.'), findsOneWidget);
  });
}
