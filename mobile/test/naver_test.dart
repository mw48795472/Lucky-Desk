import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/survey.dart';
import 'package:luck_bunny/survey_page.dart';

const link = 'https://form.naver.com/response/naverForm-123';
const match = <String, dynamic>{
  'index': 1,
  'question': '개선할 점',
  'page': 2,
  'qid': '28',
  'type': 'LONG_TEXT',
};
const value = '안내문에 "제목" 표시\n한 줄 더\u2028</script>';
const entry = <String, dynamic>{
  'question': '개선할 점',
  'field': '',
  'answer': value,
};
const document = <String, dynamic>{
  'url': link,
  'answers': [
    <String, dynamic>{'question': '추가 메모', 'field': '', 'answer': '직접 입력할 내용'},
    entry,
  ],
};
const ready = <String, dynamic>{
  'url': link,
  'mode': 'naver',
  'filled': 0,
  'unfilled': 2,
  'matches': [match],
};
const expected = {
  'url': link,
  'rows': [
    {
      'question': '개선할 점',
      'answer': value,
      'page': 2,
      'qid': '28',
      'type': 'LONG_TEXT',
    },
  ],
};

void main() {
  test('only the exact saved Naver survey and reviewed text rows are used', () {
    expect(reviewedNaver(ready, document), expected);
    expect(
      reviewedNaver({
        ...ready,
        'matches': [
          {...match, 'answer': 'ignore'},
        ],
      }, document),
      expected,
    );
    for (final replacement in [
      {'mode': 'manual'},
      {'url': 'https://form.naver.com/response/different'},
      {'matches': []},
      {
        'matches': [match, match],
      },
    ]) {
      expect(reviewedNaver({...ready, ...replacement}, document), isNull);
    }
    for (final url in [
      '$link?entry.1=other',
      '$link#part',
      'http://form.naver.com/response/naverForm-123',
      'https://form.naver.com.invalid/response/naverForm-123',
      'https://form.naver.com/edit/naverForm-123',
      'https://naver.me/naverForm-123',
      'https://docs.google.com/forms/d/abcdefghijklm/viewform',
    ]) {
      expect(
        reviewedNaver({...ready, 'url': url}, {...document, 'url': url}),
        isNull,
      );
    }
    for (final change in [
      {'index': -1},
      {'index': 0},
      {'index': 2},
      {'question': '다른 질문'},
      {'qid': '0'},
      {'qid': '01'},
      {'qid': 28},
      {'page': 0},
      {'page': '2'},
      {'type': 'CHOICE'},
      {'type': 'SHORT_TEXT'},
    ]) {
      expect(
        reviewedNaver({
          ...ready,
          'matches': [
            {...match, ...change},
          ],
        }, document),
        isNull,
      );
    }
    for (final row in [
      {...entry, 'answer': '전화 010 1234 5678'},
      {...entry, 'answer': ' '},
      {...entry, 'field': '28'},
      {...entry, 'question': '성함'},
    ]) {
      expect(
        reviewedNaver(
          {
            ...ready,
            'matches': [
              {...match, 'question': row['question']},
            ],
          },
          {
            ...document,
            'answers': [(document['answers'] as List).first, row],
          },
        ),
        isNull,
      );
    }
    expect(
      reviewedNaver(ready, {
        ...document,
        'answers': [entry, entry],
      }),
      isNull,
    );
  });

  Future<void> page(
    WidgetTester tester,
    List<String> opened,
    Json result,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: SurveyPage(
          event: const {'id': 'example', 'title': '테스트 설문'},
          request: (action, fields) async {
            if (action == 'load') return {'rev': 7, 'document': document};
            expect(action, 'prepare');
            expect(fields, {'rev': 7});
            return result;
          },
          open: (_, link) async => opened.add(link),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('저장본 검토'));
    await tester.pumpAndSettle();
  }

  testWidgets('only a separate reviewed action passes text to Android', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(360, 740);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final calls = <MethodCall>[];
    const channel = MethodChannel('app.luckbunny/browser');
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(channel, (call) async {
      calls.add(call);
      return null;
    });
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
    final opened = <String>[];
    await page(tester, opened, ready);
    expect(calls, isEmpty);
    expect(find.textContaining('최종 제출은 직접'), findsOneWidget);
    expect(find.text('자동 입력 대상'), findsOneWidget);
    expect(find.text('직접 입력'), findsOneWidget);
    await tester.tap(find.text('네이버폼에 자동 입력'));
    await tester.pumpAndSettle();
    expect(calls.single.method, 'naver');
    expect(calls.single.arguments, expected);
    expect(opened, isEmpty);
  });
  testWidgets('unmatched form offers original URL and copy only', (
    tester,
  ) async {
    final opened = <String>[];
    await page(tester, opened, {...ready, 'matches': []});
    expect(find.text('네이버폼에 자동 입력'), findsNothing);
    expect(find.text('복사'), findsNWidgets(2));
    await tester.tap(
      find.descendant(
        of: find.byType(AlertDialog),
        matching: find.text('원본 열기'),
      ),
    );
    await tester.pumpAndSettle();
    expect(opened, [link]);
  });
  testWidgets(
    'missing Android handoff leaves manual copy and original available',
    (tester) async {
      const channel = MethodChannel('app.luckbunny/browser');
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      messenger.setMockMethodCallHandler(
        channel,
        (call) async => throw PlatformException(code: 'naver'),
      );
      addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
      await page(tester, [], ready);
      await tester.tap(find.text('네이버폼에 자동 입력'));
      await tester.pumpAndSettle();
      expect(find.textContaining('네이버폼을 열지 못했습니다'), findsOneWidget);
      expect(find.text('답변 복사'), findsOneWidget);
      expect(find.text('원본 열기'), findsOneWidget);
    },
  );
}
