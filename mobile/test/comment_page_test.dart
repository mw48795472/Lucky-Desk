import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/comment_page.dart';
import 'package:luck_bunny/main.dart';

const post = 'https://www.instagram.com/p/abcD_4';
const event = <String, dynamic>{
  'id': 'festival',
  'title': '봄 축제 #축제 @sponsor',
  'steps': '친구 1명과 함께 참여하세요.',
  'memo': '개인 비밀',
  'url': '$post/?utm_source=example',
  'state': 'open',
  'saved': true,
};

class Service {
  final requests = <Json>[];
  final opened = <String>[];
  final marks = <Json>[];
  int? failSave;
  Json saved = {
    'rev': 2,
    'document': {
      'url': '',
      'text': '이전 댓글',
      'checked': ['like'],
    },
  };
  Future<Json> send(String op, Json body, String? key) async {
    if (op == 'sign-in') return {};
    if (op == 'data')
      return {
        'account': 'demo',
        'status': {'version': 4},
        'events': [
          event,
          {'id': 'other', 'title': '기타 행사', 'state': 'open', 'saved': true},
        ],
      };
    if (op == 'mark') {
      marks.add(body);
      return {};
    }
    requests.add({'op': op, 'key': key, ...body});
    if (op != 'comment') throw StateError('unexpected request');
    switch (body['action']) {
      case 'load':
        return saved;
      case 'prefs':
        return {
          'rev': 1,
          'preferences': {
            'instagram': 'secret',
            'facebook': '',
            'friends': ['april'],
            'tone': '다정하게',
            'interests': '여행',
            'emoji': true,
          },
        };
      case 'analyze':
        return {
          'platform': 'instagram',
          'url': post,
          'tasks': [
            <String, dynamic>{'key': 'comment', 'label': '댓글 달기'},
            <String, dynamic>{'key': 'tag', 'label': '친구 태그'},
          ],
          'mentions': 1,
          'kind': '기대평',
          'hashtags': ['#축제'],
        };
      case 'draft':
        return {
          'drafts': ['꽃길을 함께 걷고 싶어요.', '축제가 기다려져요.', '다 같이 나들이 가요.'],
        };
      case 'save':
        if (failSave != null) throw CloudError('저장 실패', failSave!);
        return saved = {'rev': body['rev'] + 1, 'document': body['document']};
      default:
        throw StateError('unknown action');
    }
  }
}

Finder field(String text) => find.byWidgetPredicate(
  (w) => w is TextField && w.decoration?.labelText == text,
);
Future<void> tap(WidgetTester t, Finder finder) async {
  // The home header is tall, so later events may need a scroll first.
  if (finder.evaluate().isEmpty) {
    await t.scrollUntilVisible(
      finder,
      200,
      scrollable: find.byType(Scrollable).first,
    );
  }
  await t.ensureVisible(finder);
  await t.pumpAndSettle();
  await t.tap(finder);
  await t.pumpAndSettle();
}

String current(WidgetTester t) =>
    t.widget<TextField>(field('내 댓글')).controller!.text;

Future<Service> setup(
  WidgetTester t, {
  bool wide = false,
  Future<void> Function()? onEntered,
}) async {
  t.view.physicalSize = Size(wide ? 1024 : 320, 768);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  final service = Service();
  await t.pumpWidget(
    MaterialApp(
      home: CommentPage(
        cloud: Cloud(service.send),
        event: event,
        account: Snapshot(await service.send('data', {}, null)),
        open: (_, uri) async {
          service.opened.add(uri);
        },
        onEntered: onEntered,
      ),
    ),
  );
  await t.pumpAndSettle();
  return service;
}

void mockClipboard(WidgetTester t, List<MethodCall> calls) {
  final mock = t.binding.defaultBinaryMessenger;
  mock.setMockMethodCallHandler(SystemChannels.platform, (call) async {
    if (call.method == 'Clipboard.setData') calls.add(call);
    return null;
  });
  addTearDown(
    () => mock.setMockMethodCallHandler(SystemChannels.platform, null),
  );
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

Finder inSheet(String text) =>
    find.descendant(of: find.byType(BottomSheet), matching: find.text(text));

void main() {
  testWidgets(
    'private drafts require consent and local tags are explicit and deduplicated',
    (t) async {
      final service = await setup(t);
      expect(service.requests.map((r) => r['action']), [
        'load',
        'prefs',
        'analyze',
      ]);
      expect(service.requests.last['url'], post);
      expect(service.requests.last['source'], isNot(contains('개인 비밀')));
      expect(current(t), '이전 댓글');
      await tap(t, find.text('AI 댓글 초안'));
      expect(
        t
            .widget<FilledButton>(
              find.widgetWithText(FilledButton, '초안 3개 만들기'),
            )
            .onPressed,
        isNull,
      );
      await tap(t, find.text('이번 AI 전송에 동의합니다'));
      await tap(t, find.text('초안 3개 만들기'));
      expect(service.requests.last, {
        'op': 'comment',
        'key': 'demo',
        'action': 'draft',
        'id': 'festival',
        'topic': '봄 축제',
        'notes': '',
        'tone': '다정하게',
        'interests': '여행',
        'emoji': true,
        'consent': true,
      });
      expect(current(t), '이전 댓글');
      await tap(t, find.text('초안 1 적용'));
      for (var i = 0; i < 2; i++) {
        await tap(t, find.text('#축제'));
        await tap(t, find.text('@april'));
        await tap(t, find.text('선택한 태그 추가'));
      }
      expect(current(t), '꽃길을 함께 걷고 싶어요. #축제 @april');
      await tap(t, find.text('댓글 달기'));
      await tap(t, find.text('웹에 댓글 저장'));
      expect(service.requests.last, {
        'op': 'comment',
        'key': 'demo',
        'action': 'save',
        'id': 'festival',
        'rev': 2,
        'document': {
          'url': post,
          'text': current(t),
          'checked': ['like', 'comment'],
        },
      });
      expect(service.opened, isEmpty);
      expect(t.takeException(), isNull);
    },
  );

  testWidgets(
    'wide layout opens only a validated post, never marks on copy or open',
    (t) async {
      final clipboard = <MethodCall>[];
      final mock = t.binding.defaultBinaryMessenger;
      mock.setMockMethodCallHandler(SystemChannels.platform, (call) async {
        if (call.method == 'Clipboard.setData') clipboard.add(call);
        return null;
      });
      addTearDown(
        () => mock.setMockMethodCallHandler(SystemChannels.platform, null),
      );
      final service = await setup(t, wide: true);
      expect(
        t.getCenter(field('내 댓글')).dx,
        lessThan(t.getCenter(field('게시물 주소')).dx),
      );
      expect(clipboard, isEmpty);
      await tap(t, find.text('댓글 복사'));
      expect(clipboard.single.arguments, {'text': '이전 댓글'});
      await tap(t, find.text('게시물 열기'));
      expect(service.opened, [post]);
      await t.enterText(field('게시물 주소'), 'https://instagram.com.fake/p/id');
      await t.pumpAndSettle();
      await tap(t, find.text('게시물 열기'));
      expect(service.opened, [post]);
      await tap(t, find.text('웹에 댓글 저장'));
      expect(service.requests.length, 3);
      expect(t.takeException(), isNull);
    },
  );
  testWidgets('a conflict retains unsaved text until explicitly reloaded', (
    t,
  ) async {
    final service = await setup(t);
    service.failSave = 409;
    await t.enterText(field('내 댓글'), '수정한 댓글');
    await tap(t, find.text('웹에 댓글 저장'));
    expect(current(t), '수정한 댓글');
    expect(
      t
          .widget<FilledButton>(find.widgetWithText(FilledButton, '웹에 댓글 저장'))
          .onPressed,
      isNull,
    );
    await tap(t, find.text('최신 정보 불러오기'));
    await tap(t, find.text('불러오기'));
    expect(current(t), '이전 댓글');
    expect(service.requests.where((r) => r['action'] == 'save'), hasLength(1));
  });

  testWidgets(
    'dashboard filters, preserves survey and clears comment on expiry',
    (t) async {
      final service = Service();
      await t.pumpWidget(MaterialApp(home: Desk(transport: service.send)));
      await t.enterText(field('아이디 또는 이메일'), 'demo');
      await t.enterText(field('비밀번호'), 'password');
      await tap(t, find.text('로그인'));
      await tap(t, find.text('기타 행사'));
      expect(find.text('설문 답변 · AI 초안'), findsOneWidget);
      expect(find.text('댓글 응모 · AI 초안'), findsOneWidget);
      await tap(t, find.text('닫기'));
      await tap(t, find.byTooltip('응모 방식 선택'));
      await tap(t, find.text('댓글형'));
      expect(find.text('기타 행사'), findsNothing);
      await tap(t, find.byTooltip('댓글 초안 열기'));
      await tap(t, find.text('응모 상태 기록'));
      expect(find.text('웹앱에 기록 저장'), findsOneWidget);
      expect(service.requests.every((r) => r['op'] == 'comment'), isTrue);
      await tap(t, find.text('댓글 응모 · AI 초안'));
      service.failSave = 401;
      await tap(t, find.text('웹에 댓글 저장'));
      expect(find.text('로그인'), findsOneWidget);
      expect(field('내 댓글'), findsNothing);
      expect(t.takeException(), isNull);
    },
  );

  testWidgets(
    'one tap saves, copies and opens the post; on return it records the entry',
    (t) async {
      final clipboard = <MethodCall>[];
      mockClipboard(t, clipboard);
      var entered = 0;
      final service = await setup(t, onEntered: () async => entered++);
      await t.enterText(field('내 댓글'), '꽃 구경 가고 싶어요');
      await t.pumpAndSettle();
      await tap(t, find.text('복사하고 인스타에서 열기'));
      expect(service.requests.last['action'], 'save');
      expect(clipboard.single.arguments, {'text': '꽃 구경 가고 싶어요'});
      expect(service.opened, [post]);
      expect(entered, 0);
      await roundTrip(t);
      expect(find.text('응모하셨나요?'), findsOneWidget);
      await tap(t, inSheet('댓글 달기'));
      await tap(t, find.widgetWithText(FilledButton, '응모 완료로 기록'));
      expect(entered, 1);
      final saved = service.requests.lastWhere((r) => r['action'] == 'save');
      expect(
        (saved['document'] as Json)['checked'],
        unorderedEquals(['like', 'comment']),
      );
      expect(find.text('응모 완료로 기록했어요.'), findsOneWidget);
      expect(find.text('응모했어요'), findsNothing);
      // Coming back again does not ask twice.
      await roundTrip(t);
      expect(find.text('응모하셨나요?'), findsNothing);
    },
  );

  testWidgets('not yet keeps the page and records nothing', (t) async {
    mockClipboard(t, []);
    var entered = 0;
    final service = await setup(t, onEntered: () async => entered++);
    await tap(t, find.text('복사하고 인스타에서 열기'));
    await roundTrip(t);
    await tap(t, inSheet('아직이에요'));
    expect(entered, 0);
    expect(service.requests.where((r) => r['action'] == 'save'), isEmpty);
    expect(find.text('응모했어요'), findsOneWidget);
  });

  testWidgets('in a run, recording goes to the next event and skip leaves', (
    t,
  ) async {
    t.view.physicalSize = const Size(320, 768);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final service = Service();
    final account = Snapshot(await service.send('data', {}, null));
    final results = <CommentOutcome?>[];
    await t.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () async => results.add(
              await Navigator.push<CommentOutcome>(
                context,
                MaterialPageRoute(
                  builder: (_) => CommentPage(
                    cloud: Cloud(service.send),
                    event: event,
                    account: account,
                    open: (_, uri) async => service.opened.add(uri),
                    step: (1, 2),
                    onEntered: () async {},
                  ),
                ),
              ),
            ),
            child: const Text('시작'),
          ),
        ),
      ),
    );
    await tap(t, find.text('시작'));
    expect(find.text('1 / 2번째'), findsOneWidget);
    await tap(t, find.text('응모했어요'));
    await tap(t, find.widgetWithText(FilledButton, '응모 완료로 기록하고 다음'));
    expect(results, [CommentOutcome.next]);
    await tap(t, find.text('시작'));
    await tap(t, find.text('건너뛰기'));
    expect(results, [CommentOutcome.next, CommentOutcome.next]);
  });

  testWidgets('dashboard runs saved comment events and marks the entry', (
    t,
  ) async {
    final service = Service();
    await t.pumpWidget(MaterialApp(home: Desk(transport: service.send)));
    await t.enterText(field('아이디 또는 이메일'), 'demo');
    await t.enterText(field('비밀번호'), 'password');
    await tap(t, find.text('로그인'));
    expect(find.text('댓글 응모 1건 연속으로 하기'), findsOneWidget);
    await tap(t, find.byKey(const Key('comment-run')));
    expect(find.text('1 / 1번째'), findsOneWidget);
    expect(find.text('마치기'), findsOneWidget);
    await tap(t, find.text('응모했어요'));
    await tap(t, find.widgetWithText(FilledButton, '응모 완료로 기록하고 다음'));
    expect(service.marks, [
      {'state': 'entered', 'id': 'festival', 'version': 4},
    ]);
    expect(find.text('댓글 응모를 마쳤어요. 이번에 응모 완료 1건'), findsOneWidget);
  });
}
