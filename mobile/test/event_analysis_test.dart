import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'reveal.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/event_analysis.dart';
import 'package:luck_bunny/event_analysis_page.dart';
import 'package:luck_bunny/main.dart';

const _form = 'https://form.naver.com/response/demoTest';
const _event = <String, dynamic>{
  'id': 'e1',
  'state': 'open',
  'title': '봄 이벤트',
  'steps': '공식 계정 팔로우\n댓글 남겨 주세요. https://t.co/a?secret=skip',
  'details': '공유는 선택\n성명 김토끼\n전화 010-2222-3333\n문의 test@example.com',
  'directUrl': '$_form?secret=private',
  'memo': 'private memo',
  'user': 'private user',
  'analysis': {
    'labels': ['기존 메모'],
  },
};
const _text = '봄 이벤트\n공식 채널 팔로우\n댓글 남겨 주세요.\n공유는 선택';
const _step = {'label': '댓글', 'priority': 'required', 'evidence': '댓글 남겨 주세요.'};
const _response = {
  'steps': [
    _step,
    {'label': '공유', 'priority': 'optional', 'evidence': '공유는 선택'},
  ],
};

Future<void> _tap(WidgetTester t, Finder target) async {
  await reveal(t, target);
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

Future<void> _login(WidgetTester t, Transport handle) async {
  t.view.physicalSize = const Size(320, 740);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  Future<Json> send(String op, Json fields, String? key) async {
    if (op == 'sign-in') return {};
    if (op == 'data') {
      return {
        'account': 'bunny',
        'member': true,
        'status': {'version': 1},
        'events': [_event],
      };
    }
    return handle(op, fields, key);
  }

  await t.pumpWidget(MaterialApp(home: Desk(transport: send)));
  await t.enterText(find.byType(TextField).first, 'bunny');
  await t.enterText(find.byType(TextField).last, '12345678');
  await _tap(t, find.text('로그인'));
}

void main() {
  test('preview only includes edited public notice text and strips links', () {
    expect(noticeForAnalysis(_event), _text);
    expect(
      noticeForAnalysis({
        'title': '참여 안내',
        'steps': '참여 안내\n@brand 구독\nhttps://form.naver.com/response/demo',
        'details': 'token: abcdef\n010.1234.5678',
        'memo': '비공개',
      }),
      '참여 안내\n구독',
    );
    expect(noticeForAnalysis({'title': '🐇' * 2000}).runes.length, 1600);
    for (final text in [
      '문의 010-3333-4444',
      '실명 이름',
      'https://example.com',
      'form.example',
      'test@company.io',
      '＠handle',
      'bearer abc',
      'token=xyz',
      '//secret',
    ]) {
      expect(privateNotice(text), isTrue, reason: text);
    }
  });

  test('only finite labels and verbatim evidence may render', () {
    expect(parseEventAnalysis(_response, _text).first.evidence, '댓글 남겨 주세요.');
    expect(parseEventAnalysis({'steps': []}, _text), isEmpty);
    for (final bad in [
      null,
      {},
      List.filled(13, _step),
      [_step, _step],
      [
        {..._step, 'label': '악성 링크'},
      ],
      [
        {..._step, 'evidence': '구독하세요'},
      ],
      [
        {..._step, 'evidence': ''},
      ],
      [
        {..._step, 'priority': 'maybe'},
      ],
      [
        {..._step, 'url': 'https://example.com'},
      ],
    ]) {
      expect(
        () => parseEventAnalysis({'steps': bad}, _text),
        throwsA(isA<CloudError>()),
      );
    }
  });

  testWidgets('analysis requires fresh consent and only sends reviewed text', (
    t,
  ) async {
    final requests = <(String, Json, String?)>[];
    final future = Completer<Json>();
    await _login(t, (op, fields, account) async {
      requests.add((op, fields, account));
      return future.future;
    });
    // Cards no longer carry the button; analysis opens from the detail.
    expect(find.text('AI 분석'), findsNothing);
    await _tap(t, find.text('봄 이벤트'));
    await _tap(t, find.text('AI 에이전트 분석'));
    expect(find.byType(EventAnalysisPage), findsOneWidget);
    expect(find.text(_text), findsOneWidget);
    expect(find.text('기존 메모'), findsNothing);
    expect(find.text('form.naver.com'), findsOneWidget);
    final box = find.byType(CheckboxListTile);
    await _tap(t, find.text('참여 조건 분석'));
    expect(requests, isEmpty);
    await _tap(t, box);
    await t.enterText(find.byType(TextField), '개인정보 01012345678');
    await t.pumpAndSettle();
    expect(t.widget<CheckboxListTile>(box).value, isFalse);
    expect(t.widget<CheckboxListTile>(box).onChanged, isNull);
    const approved = '댓글 남겨 주세요. 공유는 선택';
    await t.enterText(find.byType(TextField), approved);
    await t.pumpAndSettle();
    expect(t.widget<CheckboxListTile>(box).value, isFalse);
    await _tap(t, box);
    await t.ensureVisible(find.text('참여 조건 분석'));
    await t.pumpAndSettle();
    await t.tap(find.text('참여 조건 분석'));
    await t.pump();
    expect(find.byType(LinearProgressIndicator), findsOneWidget);
    expect(requests, hasLength(1));
    expect(requests.single.$1, 'survey');
    expect(requests.single.$2, {
      'action': 'analyzeEvent',
      'id': 'e1',
      'source': approved,
      'consent': true,
    });
    expect(requests.single.$3, 'bunny');
    future.complete(_response);
    await t.pumpAndSettle();
    expect(find.text('AI 분석 결과'), findsOneWidget);
    expect(find.text('필수'), findsOneWidget);
    expect(find.text('선택'), findsOneWidget);
    expect(find.text('댓글 남겨 주세요.'), findsOneWidget);
    await _tap(t, find.text('공지 수정 후 다시 분석'));
    expect(find.text(approved), findsOneWidget);
    expect(t.widget<CheckboxListTile>(box).value, isFalse);
    await t.pageBack();
    await t.pumpAndSettle();
    expect(requests, hasLength(1));
    expect(t.takeException(), isNull);
  });

  testWidgets('detail sheet expires the account on a 401', (t) async {
    await _login(t, (_, _, _) => throw const CloudError('다시 로그인', 401));
    await _tap(t, find.text('봄 이벤트'));
    await _tap(t, find.text('AI 에이전트 분석'));
    await _tap(t, find.byType(CheckboxListTile));
    await _tap(t, find.text('참여 조건 분석'));
    expect(find.byType(EventAnalysisPage), findsNothing);
    expect(find.text('로그인'), findsOneWidget);
    expect(find.text('세션이 만료됐습니다. 다시 로그인하세요.'), findsOneWidget);
    expect(t.takeException(), isNull);
  });

  testWidgets(
    'rate limiting and invalid responses preserve the reviewed text',
    (t) async {
      var calls = 0;
      await _login(t, (_, _, _) async {
        calls++;
        if (calls == 1) throw const CloudError('요청 제한', 429);
        if (calls == 2)
          return {
            'steps': [
              {..._step, 'evidence': '근거 없음'},
            ],
          };
        return {'steps': []};
      });
      await _tap(t, find.text('봄 이벤트'));
      await _tap(t, find.text('AI 에이전트 분석'));
      for (final expected in [
        '요청 제한',
        '분석 근거를 확인하지 못했습니다.',
        '참여 조건을 찾지 못했습니다.',
      ]) {
        expect(find.text(_text), findsOneWidget);
        final box = find.byType(CheckboxListTile);
        expect(t.widget<CheckboxListTile>(box).value, isFalse);
        await _tap(t, box);
        await _tap(t, find.text('참여 조건 분석'));
        expect(find.textContaining(expected), findsOneWidget);
      }
      expect(calls, 3);
      expect(t.takeException(), isNull);
    },
  );
}
