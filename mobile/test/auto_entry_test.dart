import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/auto_entry.dart';
import 'package:luck_bunny/auto_entry_page.dart';
import 'package:luck_bunny/cloud.dart' show Json;

const google =
    'https://docs.google.com/forms/d/e/1FAIpQLSabcdefghijkl/viewform';
const naver = 'https://form.naver.com/response/AbCdEf123';

final rows = [
  [
    1,
    '성함',
    null,
    0,
    [
      [101, null, 1],
    ],
  ],
  [
    2,
    '연락처',
    null,
    0,
    [
      [102, null, 1],
    ],
  ],
  [
    3,
    '기대평',
    null,
    1,
    [
      [103, null, 1],
    ],
  ],
  [9, '다음', null, 8],
  [
    4,
    '개인정보 수집 및 이용',
    null,
    2,
    [
      [
        104,
        [
          ['동의합니다'],
          ['동의하지 않습니다'],
        ],
        1,
      ],
    ],
  ],
  [
    5,
    '관심 상품',
    null,
    4,
    [
      [
        105,
        [
          ['커피'],
          ['케이크'],
        ],
        0,
      ],
    ],
  ],
  [
    6,
    '방문일',
    null,
    9,
    [
      [106, null, 0],
    ],
  ],
];

String page({int email = 1}) {
  final data = [
    null,
    [
      null,
      rows,
      null,
      null,
      null,
      null,
      null,
      null,
      '경품 응모',
      null,
      [null, null, null, null, null, null, email],
    ],
  ];
  return '<script>var FB_PUBLIC_LOAD_DATA_ = ${jsonEncode(data)};</script><p>"]</p>';
}

final naverJson = {
  'status': 'IN_PROGRESS',
  'title': '네이버 응모',
  'pages': [
    {
      'questions': [
        {
          'id': 30,
          'title': '이름',
          'type': 'SHORT_TEXT',
          'options': {'required': true},
        },
        {
          'id': 31,
          'title': '좋아하는 메뉴',
          'type': 'CHOICE',
          'items': [
            {'value': 'A'},
          ],
        },
      ],
    },
    {
      'questions': [
        {'id': 32, 'title': '기대평', 'type': 'LONG_TEXT'},
      ],
    },
  ],
};

Json event([Json extra = const {}]) => {
  'id': 'e1',
  'title': '커피 이벤트',
  'state': 'open',
  'closed': false,
  'directUrl': google,
  ...extra,
};

Fetch fake({
  String? html,
  List<(Uri, String?)>? sent,
  String reply = '<p>응답이 기록되었습니다.</p>',
}) => (url, {body}) async {
  sent?.add((url, body));
  if (body != null) return (url, reply);
  if (url.host == 'survey-api.naver.com') return (url, jsonEncode(naverJson));
  return (url, html ?? page());
};

EntryStore memory([Map<String, String>? data]) {
  final box = data ?? {};
  return EntryStore(
    read: (k) async => box[k],
    write: (k, v) async => box[k] = v,
  );
}

void main() {
  const filled = EntryProfile({
    'name': '홍길동',
    'phone': '010-1234-5678',
    'email': 'me@example.com',
  });

  test('reads Google questions and kinds', () async {
    final form = await loadForm(event(), fetch: fake());
    final kinds = {for (final q in form.questions) q.title: q.kind};
    expect(form.title, '경품 응모');
    expect(kinds['성함'], Kind.text);
    expect(kinds['개인정보 수집 및 이용'], Kind.consent);
    expect(kinds['관심 상품'], Kind.multi);
    expect(kinds['방문일'], Kind.manual);
    expect(form.questions.first.profile, 'name');
    expect(form.questions[1].profile, 'phone');
  });

  test('holds what it must not automate', () async {
    final cases = {
      event({'closed': true}): '마감',
      event({'state': 'entered'}): '이미',
      event({'directUrl': 'https://www.suto.co.kr/a'}): '이용규칙',
      event({'directUrl': '', 'steps': '$google $naver'}): '여러',
      event({'directUrl': '', 'url': 'https://example.com'}): '찾지 못',
    };
    for (final c in cases.entries) {
      expect(
        () => loadForm(c.key, fetch: fake()),
        throwsA(
          isA<Hold>().having((h) => h.message, 'message', contains(c.value)),
        ),
      );
    }
    expect(
      () => loadForm(event(), fetch: fake(html: page(email: 2))),
      throwsA(isA<Hold>().having((h) => h.message, 'message', contains('로그인'))),
    );
    expect(
      () => loadForm(
        event(),
        fetch: (u, {body}) async =>
            (Uri.parse('https://accounts.google.com/x'), ''),
      ),
      throwsA(isA<Hold>()),
    );
  });

  test('prefill agrees only after the consent tick', () async {
    final form = await loadForm(event(), fetch: fake());
    final answers = <String, Object>{
      '101': '홍길동',
      '102': '010',
      '103': '좋아요',
      '105': ['커피', '케이크'],
    };
    var r = googlePrefill(form, answers);
    var q = Uri.parse(r.url).queryParametersAll;
    expect(q['entry.105'], ['커피', '케이크']);
    expect(q.containsKey('entry.104'), isFalse);
    expect(r.missing, ['개인정보 수집 및 이용']);
    r = googlePrefill(form, answers, consent: true);
    expect(Uri.parse(r.url).queryParameters['entry.104'], '동의합니다');
    expect(
      () => googlePrefill(form, {
        '105': ['없음'],
      }),
      throwsA(anything),
    );
  });

  test('direct submit is opt-in, complete and spaced out', () async {
    final form = await loadForm(event(), fetch: fake());
    final answers = <String, Object>{'101': '홍길동', '102': '010', '103': '좋아요'};
    expect(
      () => googleSubmit(form, answers, profile: filled, consent: true),
      throwsA(isA<Hold>()),
    );
    const on = EntryProfile({'email': 'me@example.com'}, autoSubmit: true);
    expect(
      () => googleSubmit(form, answers, profile: on),
      throwsA(isA<Hold>()),
    );
    final sent = <(Uri, String?)>[];
    final waits = <Duration>[];
    var clock = DateTime(2026);
    Future<void> submit() => googleSubmit(
      form,
      answers,
      profile: on,
      consent: true,
      fetch: fake(sent: sent),
      now: () => clock,
      wait: (d) async => waits.add(d),
    );
    await submit();
    expect(sent.single.$1.path, endsWith('/formResponse'));
    final body = Uri.splitQueryString(sent.single.$2!);
    expect(body['entry.104'], '동의합니다');
    expect(body['pageHistory'], '0,1');
    clock = clock.add(const Duration(seconds: 5));
    await submit();
    expect(waits, [const Duration(seconds: 15)]);
    expect(
      () => googleSubmit(
        form,
        answers,
        profile: on,
        consent: true,
        fetch: fake(reply: page()),
        wait: (_) async {},
      ),
      throwsA(
        isA<Hold>().having((h) => h.message, 'message', contains('완료되지')),
      ),
    );
  });

  test(
    'Naver text boxes become a personal payload; choices stay manual',
    () async {
      final form = await loadForm(event({'directUrl': naver}), fetch: fake());
      expect(form.naver, isTrue);
      expect(
        [for (final q in form.questions) q.kind],
        [Kind.text, Kind.manual, Kind.text],
      );
      final payload = naverPayload(form, {'30': '홍길동', '32': '기대돼요'});
      expect(payload['personal'], isTrue);
      expect(payload['url'], naver);
      expect(
        (payload['rows'] as List).map((r) => [r['qid'], r['page'], r['type']]),
        [
          ['30', 1, 'SHORT_TEXT'],
          ['32', 2, 'LONG_TEXT'],
        ],
      );
      expect(() => naverPayload(form, {}), throwsA(isA<Hold>()));
      expect(
        () => parseNaver({'status': 'IN_PROGRESS', 'restricted': true}, naver),
        throwsA(isA<Hold>()),
      );
    },
  );

  test('profile validation and storage', () async {
    expect(
      () => EntryProfile.input({'phone': 'call me'}, false),
      throwsA(anything),
    );
    expect(
      () => EntryProfile.input({'email': 'nope'}, false),
      throwsA(anything),
    );
    final box = <String, String>{};
    final store = memory(box);
    await store.saveProfile(EntryProfile.input({'name': ' 홍길동 '}, true));
    final p = await store.profile();
    expect(p['name'], '홍길동');
    expect(p.autoSubmit, isTrue);
    await store.record('이벤트', 'held', '로그인');
    expect((await store.log()).single.reason, '로그인');
    expect(box['log'], isNot(contains('홍길동')));
    expect(profileKey('휴대폰 번호'), 'phone');
    expect(profileKey('배송지 주소'), 'address');
  });

  testWidgets('page fills from the profile and opens the reviewed form', (
    tester,
  ) async {
    final box = {'profile': filled.encode()};
    final opened = <String>[];
    var entered = 0;
    await tester.pumpWidget(
      MaterialApp(
        home: AutoEntryPage(
          event: event(),
          store: memory(box),
          fetch: fake(),
          open: (_, url) async => opened.add(url),
          onEntered: () async => entered++,
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('홍길동'), findsOneWidget);
    expect(find.text('바로 제출'), findsNothing);
    await tester.enterText(find.widgetWithText(TextFormField, '기대평 *'), '기대돼요');
    final agree = find.text('이 폼의 개인정보 수집·이용 안내를 읽었고 동의합니다.');
    await tester.scrollUntilVisible(
      agree,
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(agree);
    await tester.scrollUntilVisible(
      find.text('채워서 열기 · 제출 전 확인'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(find.text('채워서 열기 · 제출 전 확인'));
    await tester.pumpAndSettle();
    final q = Uri.parse(opened.single).queryParameters;
    expect(q['entry.101'], '홍길동');
    expect(q['entry.103'], '기대돼요');
    expect(q['entry.104'], '동의합니다');
    await tester.scrollUntilVisible(
      find.text('제출했어요 · 응모 완료로 기록'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(find.text('제출했어요 · 응모 완료로 기록'));
    await tester.pumpAndSettle();
    expect(entered, 1);
    expect(box['log'], contains('submitted'));
    expect(box['log'], isNot(contains('홍길동')));
  });

  testWidgets('Naver hands a personal payload to the app helper', (
    tester,
  ) async {
    final calls = <MethodCall>[];
    const channel = MethodChannel('test/browser');
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (
      call,
    ) async {
      calls.add(call);
      return null;
    });
    await tester.pumpWidget(
      MaterialApp(
        home: AutoEntryPage(
          event: event({'directUrl': naver}),
          store: memory({'profile': filled.encode()}),
          fetch: fake(),
          browser: channel,
          open: (_, _) async {},
          onEntered: () async {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('네이버폼에 채우기 · 제출 전 확인'));
    await tester.pumpAndSettle();
    expect(calls.single.method, 'naver');
    final args = calls.single.arguments as Map;
    expect(args['personal'], isTrue);
    expect((args['rows'] as List).single['answer'], '홍길동');
  });
}
