import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/comment_page.dart';
import 'package:luck_bunny/follow_list.dart';
import 'package:luck_bunny/phone_store.dart';

const post = 'https://www.instagram.com/p/abcD_4';

class FakeStore extends PhoneStore {
  FakeStore([Set<String>? start]) : kept = {'demo': start ?? {}};
  final Map<String, Set<String>> kept;

  @override
  Future<Set<String>> follows(String account) async => {...?kept[account]};

  @override
  Future<void> saveFollows(String account, Set<String> follows) async =>
      kept[account] = {...follows};
}

class Service {
  final opened = <String>[];
  Json saved = {
    'rev': 1,
    'document': {'url': '', 'text': '', 'checked': <String>[]},
  };

  Future<Json> send(String op, Json body, String? key) async {
    if (op == 'data') {
      return {
        'account': 'demo',
        'status': {'version': 1},
        'events': <Json>[],
      };
    }
    switch (body['action']) {
      case 'load':
        return saved;
      case 'prefs':
        return {
          'rev': 1,
          'preferences': {
            'instagram': 'me.myself',
            'facebook': '',
            'friends': ['april'],
            'tone': '다정하게',
            'interests': '',
            'emoji': false,
          },
        };
      case 'analyze':
        return {
          'platform': 'instagram',
          'url': post,
          'tasks': [
            <String, dynamic>{'key': 'follow', 'label': '계정 팔로우'},
            <String, dynamic>{'key': 'comment', 'label': '댓글 달기'},
          ],
          'mentions': 0,
          'kind': '기대평',
          'hashtags': <String>[],
        };
      case 'save':
        return saved = {'rev': body['rev'] + 1, 'document': body['document']};
    }
    throw StateError('unexpected $op ${body['action']}');
  }
}

const channel = 'https://pf.kakao.com/_LxixfhC/friend';
const kakao = <String, dynamic>{
  'id': 'fire',
  'title': '소방시설 인증샷 이벤트',
  'steps': '소화기 사진 촬영 소방청 카카오톡 채널 친구 추가 네이버폼 제출',
  'relatedLinks': [
    ['주최자 공지', 'https://example.com/notice'],
    ['카카오톡 채널 추가 · 소방청', channel],
  ],
};

Future<Service> open(
  WidgetTester t,
  FakeStore store, {
  Json extra = const {},
}) async {
  t.view.physicalSize = const Size(390, 900);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  final service = Service();
  await t.pumpWidget(
    MaterialApp(
      home: CommentPage(
        cloud: Cloud(service.send),
        event: {
          'id': 'spring',
          'title': '봄 기대평 이벤트',
          'steps':
              '1. @luck.shop 계정 팔로우\n2. 댓글로 친구 @april 태그\n3. 협찬 @partner_brand',
          'url': post,
          'state': 'open',
          'saved': true,
          ...extra,
        },
        account: Snapshot(await service.send('data', {}, null)),
        open: (_, uri) async => service.opened.add(uri),
        store: store,
        onEntered: () async {},
      ),
    ),
  );
  await t.pumpAndSettle();
  return service;
}

/// Leaves for Instagram and comes back.
Future<void> roundTrip(WidgetTester t) async {
  for (final state in [
    AppLifecycleState.inactive,
    AppLifecycleState.hidden,
    AppLifecycleState.paused,
    AppLifecycleState.hidden,
    AppLifecycleState.inactive,
    AppLifecycleState.resumed,
  ]) {
    t.binding.handleAppLifecycleStateChanged(state);
  }
  await t.pumpAndSettle();
}

List<String> keys(List<FollowTarget> targets) => [
  for (final t in targets) t.key,
];

Future<void> card(WidgetTester t, Json event, FakeStore store, List<String> out) =>
    t.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ChannelCard(
            event: event,
            account: 'demo',
            store: store,
            open: (_, uri) async => out.add(uri),
          ),
        ),
      ),
    );

void main() {
  test('only a named or linked KakaoTalk channel is a target', () {
    final found = channelTargets(kakao);
    expect(keys(found), ['kakao:_LxixfhC']); // case is kept
    expect((found.single.label, found.single.url), ('소방청', channel));
    // The event no longer asks for a channel, or the link is something else.
    expect(channelTargets({...kakao, 'steps': '댓글 작성'}), isEmpty);
    for (final link in [
      'https://pf.kakao.com.evil.example/_LxixfhC',
      'https://evil.example/?u=https://pf.kakao.com/_LxixfhC/friend',
      'https://pf.kakao.com/_LxixfhC/12345',
    ]) {
      expect(
        channelTargets({
          ...kakao,
          'relatedLinks': [
            ['카카오톡 채널 추가 · 소방청', link],
          ],
        }),
        isEmpty,
      );
    }
    final linked = channelTargets({
      'steps': '카카오톡 채널 추가 (http://pf.kakao.com/_AbCd1) 후 폼 제출',
    });
    expect(linked.single.url, 'https://pf.kakao.com/_AbCd1/friend');
    expect(needsChannel({'steps': '카카오톡 친구에게 공유하고 추가 응모'}), isFalse);
  });

  testWidgets('add a channel from the event detail and remember it', (t) async {
    final store = FakeStore({'instagram:brand'}), out = <String>[];
    await card(t, kakao, store, out);
    await t.pumpAndSettle();
    expect(find.text('추가할 카카오톡 채널'), findsOneWidget);
    await t.tap(find.text('채널 추가 열기'));
    await t.pumpAndSettle();
    expect(out, [channel]);
    await roundTrip(t);
    expect(find.text('소방청 채널 추가했어요?'), findsOneWidget);
    await t.tap(find.text('아직이에요'));
    await t.pumpAndSettle();
    expect(store.kept['demo'], {'instagram:brand'});

    await t.tap(find.text('채널 추가 열기'));
    await roundTrip(t);
    await t.tap(find.text('추가했어요'));
    await t.pumpAndSettle();
    // The accounts already followed stay remembered.
    expect(store.kept['demo'], {'instagram:brand', 'kakao:_LxixfhC'});
    expect(find.text('카카오톡 채널 · 추가함'), findsOneWidget);

    // Another event of the same organizer starts as done.
    await card(t, {...kakao, 'id': 'next'}, store, out);
    await t.pumpAndSettle();
    expect(find.text('이미 추가한 채널이에요. 다음 단계로 넘어가세요.'), findsOneWidget);
  });

  testWidgets('without a confirmed channel the card says to search', (t) async {
    await card(t, {...kakao, 'relatedLinks': null}, FakeStore(), []);
    await t.pumpAndSettle();
    expect(find.textContaining('카카오톡에서 검색해 주세요'), findsOneWidget);
    expect(find.byType(Checkbox), findsNothing);
  });

  testWidgets('the comment page lists accounts and channels apart', (t) async {
    final store = FakeStore({'instagram:luck.shop'});
    final service = await open(
      t,
      store,
      extra: {
        'steps': '1. @luck.shop 계정 팔로우\n2. 소방청 카카오톡 채널 추가',
        'relatedLinks': kakao['relatedLinks'],
      },
    );
    Future<bool?> followTicked() async {
      await t.ensureVisible(find.byKey(const Key('copy-open')));
      await t.tap(find.byKey(const Key('copy-open')));
      await t.pumpAndSettle();
      await roundTrip(t);
      return t
          .widget<CheckboxListTile>(
            find.ancestor(
              of: find.descendant(
                of: find.byType(BottomSheet),
                matching: find.text('계정 팔로우'),
              ),
              matching: find.byType(CheckboxListTile),
            ),
          )
          .value;
    }

    expect(find.byKey(const Key('follow-list')), findsOneWidget);
    expect(find.byKey(const Key('channel-list')), findsOneWidget);
    // The channel is still to be added, so the step is not done yet.
    expect(await followTicked(), isFalse);
    Navigator.pop(t.element(find.byType(BottomSheet)));
    await t.pumpAndSettle();
    await t.ensureVisible(find.text('채널 추가 열기'));
    await t.tap(find.text('채널 추가 열기'));
    await t.pumpAndSettle();
    expect(service.opened.last, channel);
    await roundTrip(t);
    await t.tap(find.text('추가했어요'));
    await t.pumpAndSettle();
    expect(await followTicked(), isTrue);
  });

  test('accounts on follow lines come first; friends and emails are not', () {
    expect(
      keys(
        followTargets(
          '1. @luck.shop 계정 팔로우\n2. 댓글로 친구 @april 태그\n3. 협찬 @partner',
          post,
          required: true,
          skip: {'april'},
        ),
      ),
      ['instagram:luck.shop'],
    );
    expect(
      keys(followTargets('문의 help@brand.com 팔로우 부탁해요', post, required: true)),
      isEmpty,
    );
    expect(keys(followTargets('@Brand_KR. 을 팔로우하세요!', post)), [
      'instagram:brand_kr',
    ]);
    expect(keys(followTargets('@brand 팔로우 후 댓글로 친구 @april 태그하세요. 끝!', post)), [
      'instagram:brand',
    ]);
    expect(
      keys(followTargets('공식 계정을 팔로우해요. @next_one 은 협찬사예요.', post)),
      isEmpty,
    );
    expect(
      keys(
        followTargets(
          'https://www.instagram.com/shop_kr/ 팔로우, instagram.com/p/xyz 확인',
          post,
        ),
      ),
      ['instagram:shop_kr'],
    );
  });

  test('other mentions count only when following is required', () {
    const notice = '주최 @host_kr\n댓글을 남겨 주세요';
    expect(keys(followTargets(notice, post)), isEmpty);
    expect(keys(followTargets(notice, post, required: true)), [
      'instagram:host_kr',
    ]);
    expect(
      keys(followTargets(notice, post, required: true, skip: {'host_kr'})),
      isEmpty,
    );
  });

  test('a Facebook post names its page once', () {
    final targets = followTargets(
      '페이지 팔로우 @luckpage',
      'https://www.facebook.com/luckpage/posts/123',
    );
    expect(keys(targets), ['facebook:luckpage']);
    expect(targets.single.url, 'https://www.facebook.com/luckpage');
  });

  testWidgets('open a profile, confirm on return and remember the follow', (
    t,
  ) async {
    final store = FakeStore();
    final service = await open(t, store);
    expect(find.text('@luck.shop'), findsOneWidget);
    final list = find.byKey(const Key('follow-list'));
    expect(
      find.descendant(of: list, matching: find.textContaining('@')),
      findsOneWidget,
    );
    expect(find.text('0 / 1'), findsOneWidget);

    await t.tap(find.text('프로필 열기'));
    await t.pumpAndSettle();
    expect(service.opened, ['https://www.instagram.com/luck.shop/']);
    await roundTrip(t);
    expect(find.text('@luck.shop 팔로우했어요?'), findsOneWidget);
    await t.tap(find.text('팔로우했어요'));
    await t.pumpAndSettle();
    expect(store.kept['demo'], {'instagram:luck.shop'});
    expect(find.text('1 / 1'), findsOneWidget);
    expect(find.text('모두 팔로우한 계정이에요. 바로 댓글로 넘어가세요.'), findsOneWidget);

    // Back from the post, the follow step is already ticked.
    await t.ensureVisible(find.byKey(const Key('copy-open')));
    await t.tap(find.byKey(const Key('copy-open')));
    await t.pumpAndSettle();
    await roundTrip(t);
    final follow = t.widget<CheckboxListTile>(
      find.ancestor(
        of: find.descendant(
          of: find.byType(BottomSheet),
          matching: find.text('계정 팔로우'),
        ),
        matching: find.byType(CheckboxListTile),
      ),
    );
    expect(follow.value, isTrue);
  });

  testWidgets('the entry sheet opens the post to check your own comment', (
    t,
  ) async {
    final service = await open(t, FakeStore());
    await t.ensureVisible(find.text('응모했어요'));
    await t.tap(find.text('응모했어요'));
    await t.pumpAndSettle();
    await t.tap(find.byKey(const Key('check-comment')));
    await t.pumpAndSettle();
    expect(service.opened, [post]);
    // The sheet stays open to record the entry after checking.
    expect(find.text('응모하셨나요?'), findsOneWidget);
  });

  testWidgets('a remembered follow shows as done and can be cleared', (
    t,
  ) async {
    final store = FakeStore({'instagram:luck.shop'});
    await open(t, store);
    expect(find.text('인스타그램 · 팔로우함'), findsOneWidget);
    expect(find.text('프로필 열기'), findsNothing);
    await t.tap(find.byType(Checkbox).first);
    await t.pumpAndSettle();
    expect(store.kept['demo'], isEmpty);
    expect(find.text('프로필 열기'), findsOneWidget);
  });

  testWidgets('saying not yet keeps the account unticked', (t) async {
    final store = FakeStore();
    await open(t, store);
    await t.tap(find.text('프로필 열기'));
    await t.pumpAndSettle();
    await roundTrip(t);
    await t.tap(find.text('아직이에요'));
    await t.pumpAndSettle();
    expect(store.kept['demo'], isEmpty);
    expect(find.text('0 / 1'), findsOneWidget);
  });
}
