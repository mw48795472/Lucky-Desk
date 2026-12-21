import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'reveal.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';
import 'package:luck_bunny/survey.dart';
import 'package:luck_bunny/survey_page.dart';

const form = 'https://docs.google.com/forms/d/e/abcdefghijklm/viewform';
const naver = 'https://form.naver.com/response/test123';
const event = {
  'id': 'abc',
  'title': '도서관 설문',
  'directUrl': 'https://forms.gle/example',
  'state': 'open',
  'saved': true,
};
Json version(int rev, [List<Json> answers = const []]) => {
  'rev': rev,
  'document': {'url': answers.isEmpty ? '' : form, 'answers': answers},
};
Json question(String name, String field, {String kind = 'text'}) => {
  'title': name,
  'kind': kind,
  'field': field,
  'required': true,
  'options': <String>[],
  'page': 1,
};
Finder input(String label) => find.byWidgetPredicate(
  (w) => w is TextField && w.decoration?.labelText == label,
);
Future<void> tap(WidgetTester t, String text) async {
  await reveal(t, find.text(text));
  final f = find.text(text).last;
  await t.ensureVisible(f);
  await t.pumpAndSettle();
  await t.tap(f);
  await t.pumpAndSettle();
}

Future<void> type(WidgetTester t, String label, String value) async {
  await t.ensureVisible(input(label));
  await t.enterText(input(label), value);
  await t.pumpAndSettle();
}

void main() {
  test('only supported forms are imported and answers are stripped', () {
    expect(
      formLinks({
        ...event,
        'steps': '($form?entry.123=private) $naver.',
        'url': 'https://form.naver.com.evil.example/response/test123',
      }),
      [event['directUrl'], form, naver],
    );
    expect(
      formAddress('https://user@docs.google.com/forms/d/abcde/viewform'),
      isNull,
    );
    expect(formAddress('https://forms.gle/example/else'), isNull);
    expect(formAddress('https://forms.gle/example', short: false), isNull);
    expect(formAddress('http://form.naver.com/response/test123'), isNull);
    expect(formAddress('https://forms.gle/other/../example'), isNull);
    expect(formAddress('https://forms.gle:443/example'), isNull);
  });
  test('personal data, duplicate, size and consent guards', () {
    final item = Answer(question: '개선점', answer: '안내', field: '12')
      ..notes = '표지판';
    expect(() => item.forDraft(false), throwsA(isA<CloudError>()));
    expect(
      item.forDraft(true).keys,
      unorderedEquals(['question', 'notes', 'context', 'consent']),
    );
    expect((documentFor(form, [item, Answer()])['answers'] as List).single, {
      'question': '개선점',
      'answer': '안내',
      'field': '12',
    });
    expect(() => documentFor(form, [item, item]), throwsA(isA<CloudError>()));
    expect(
      () => documentFor(form, [
        item,
        Answer(question: '다른 질문', field: '12', answer: '중복'),
      ]),
      throwsA(isA<CloudError>()),
    );
    for (final id in ['0', '012', '12345678901', 'text']) {
      expect(
        () => documentFor(form, [
          Answer(question: '의견', field: id, answer: '테스트'),
        ]),
        throwsA(isA<CloudError>()),
      );
    }
    expect(
      () => documentFor('', [
        Answer(question: '의견', answer: '첫 답변'),
        Answer(question: '  의견 ', answer: '다른 답변'),
      ]),
      throwsA(isA<CloudError>()),
    );
    expect(
      () => documentFor('', [Answer(question: '개인 정보 동의', answer: '예')]),
      throwsA(isA<CloudError>()),
    );
    expect(
      () => documentFor('', [Answer(question: '의견', answer: '010 1234 1234')]),
      throwsA(isA<CloudError>()),
    );
    expect(
      () => documentFor(
        '',
        List.generate(13, (i) => Answer(question: '의견 $i', answer: '테스트')),
      ),
      throwsA(isA<CloudError>()),
    );
    expect(
      () => documentFor(
        '',
        List.generate(6, (i) => Answer(question: '의견 $i', answer: '가' * 800)),
      ),
      throwsA(isA<CloudError>()),
    );
  });
  test('reject foreign, modified or extra prefill parameters', () {
    final saved = documentFor(form, [
      Answer(question: '개선점', field: '12', answer: 'hello there'),
    ]);
    String? verify(String url) =>
        reviewedPrefill({'url': url, 'filled': 1, 'mode': 'prefill'}, saved);
    const good = '$form?usp=pp_url&entry.12=hello+there';
    expect(verify(good), good);
    final longAnswer = '좋아요' * 150;
    final filled =
        '$form?usp=pp_url&entry.12=${Uri.encodeQueryComponent(longAnswer)}';
    expect(
      reviewedPrefill(
        {'url': filled, 'mode': 'prefill', 'filled': 1},
        documentFor(form, [
          Answer(question: '의견', answer: longAnswer, field: '12'),
        ]),
      ),
      filled,
    );
    expect(
      reviewedPrefill({
        'url': good,
        'mode': 'prefill',
        'filled': 1,
      }, documentFor(form, [Answer(question: '직접 입력', answer: 'hello there')])),
      isNull,
    );
    for (final invalid in [
      'https://example.org/',
      good.replaceFirst('entry.12', 'entry.13'),
      '$good#error',
      '$good&next=a',
      '${good}bad',
      good.replaceFirst('abcdefghijklm', 'abcdefghijkln'),
    ]) {
      expect(verify(invalid), isNull);
    }
  });
  testWidgets('event detail opens a separate survey version without marking', (
    t,
  ) async {
    final calls = <String>[];
    Future<Json> api(String op, Json payload, String? key) async {
      calls.add(op);
      if (op == 'sign-in') return {};
      if (op == 'data')
        return {
          'status': {'version': 18},
          'events': [event],
          'account': 'demo',
        };
      expect(key, 'demo');
      expect(payload, {'action': 'load', 'id': 'abc'});
      return version(2);
    }

    await t.pumpWidget(MaterialApp(home: Desk(transport: api)));
    await type(t, '아이디 또는 이메일', 'demo');
    await type(t, '비밀번호', 'secret');
    await tap(t, '로그인');
    await tap(t, '도서관 설문');
    await tap(t, '설문 답변 · AI 초안');
    expect(find.text('설문 답변'), findsOneWidget);
    expect(calls, ['sign-in', 'data', 'survey']);
  });
  testWidgets('preview, apply, store, review, open and clear only explicitly', (
    t,
  ) async {
    t.view.physicalSize = const Size(360, 780);
    t.view.devicePixelRatio = 1;
    addTearDown(t.view.reset);
    final calls = <String>[];
    final opened = <String>[];
    Future<Json> api(String action, Json body) async {
      calls.add(action);
      switch (action) {
        case 'load':
          return version(0);
        case 'read':
          expect(body, {'url': event['directUrl']});
          return {
            'title': '설문',
            'url': form,
            'questions': [
              question('개선점', '12'),
              question('성명', '13'),
              question('선호', '14', kind: 'choice'),
            ],
          };
        case 'draft':
          expect(body, {
            'question': '개선점',
            'context': '도서관 설문',
            'notes': '휴관일',
            'consent': true,
          });
          return {'draft': 'calendar'};
        case 'save':
          final clear = body['rev'] == 1;
          expect(
            body['document'],
            clear
                ? {'url': '', 'answers': []}
                : {
                    'url': form,
                    'answers': [
                      {'question': '개선점', 'answer': 'calendar', 'field': '12'},
                    ],
                  },
          );
          return {'rev': clear ? 2 : 1, 'document': body['document']};
        case 'prepare':
          expect(body, {'rev': 1});
          return {
            'url': '$form?usp=pp_url&entry.12=calendar',
            'filled': 1,
            'mode': 'prefill',
            'unfilled': 0,
          };
      }
      fail('Unexpected request');
    }

    await t.pumpWidget(
      MaterialApp(
        home: SurveyPage(
          event: event,
          request: api,
          open: (_, url) async => opened.add(url),
        ),
      ),
    );
    await t.pumpAndSettle();
    await tap(t, '문항 불러오기');
    await type(t, '답변', 'existing');
    await tap(t, 'AI 초안 작성');
    await type(t, '내 의견', '휴관일');
    expect(
      t
          .widget<OutlinedButton>(
            find.widgetWithText(OutlinedButton, '초안 미리보기'),
          )
          .onPressed,
      isNull,
    );
    await tap(
      t,
      find
          .textContaining('NVIDIA')
          .evaluate()
          .map((e) => (e.widget as Text).data!)
          .first,
    );
    await tap(t, '초안 미리보기');
    expect(t.widget<TextField>(input('답변')).controller!.text, 'existing');
    await tap(t, '답변에 적용');
    await tap(t, '웹에 답변 저장');
    await tap(t, '저장본 검토');
    expect(opened, isEmpty);
    expect(find.textContaining('방문 기록'), findsOneWidget);
    await tap(t, '자동 입력으로 열기');
    expect(opened, ['$form?usp=pp_url&entry.12=calendar']);
    await tap(t, '설문 답변 모두 삭제');
    await tap(t, '모두 삭제');
    expect(calls, ['load', 'read', 'draft', 'save', 'prepare', 'save']);
  });
  testWidgets('manual saved answers can be reviewed without a URL', (t) async {
    Future<Json> api(String action, Json fields) async {
      if (action == 'load') {
        return {
          'rev': 4,
          'document': documentFor('', [Answer(question: '개선점', answer: '안내')]),
        };
      }
      expect(action, 'prepare');
      expect(fields, {'rev': 4});
      return {'mode': 'manual', 'url': '', 'filled': 0, 'unfilled': 1};
    }

    await t.pumpWidget(
      MaterialApp(
        home: SurveyPage(
          event: const {'id': 'local'},
          request: api,
          open: (_, __) async => fail('no external link expected'),
        ),
      ),
    );
    await t.pumpAndSettle();
    await tap(t, '저장본 검토');
    expect(find.text('복사'), findsOneWidget);
    expect(find.text('자동 입력으로 열기'), findsNothing);
    expect(
      find.descendant(
        of: find.byType(AlertDialog),
        matching: find.text('원본 열기'),
      ),
      findsNothing,
    );
    await tap(t, '돌아가서 수정');
    expect(t.widget<TextField>(input('답변')).controller!.text, '안내');
  });
  testWidgets(
    'unavailable web version still offers local editing and copying',
    (t) async {
      await t.pumpWidget(
        MaterialApp(
          home: SurveyPage(
            event: event,
            request: (action, _) async => throw const CloudError('연결 실패'),
            open: (_, __) async => fail('no external link expected'),
          ),
        ),
      );
      await t.pumpAndSettle();
      expect(find.textContaining('웹 저장본에 연결되지 않았습니다.'), findsOneWidget);
      await type(t, '문항', '의견');
      await type(t, '답변', '작성 중');
      expect(find.text('웹에 답변 저장'), findsNothing);
      expect(find.text('답변 복사'), findsOneWidget);
    },
  );
  testWidgets(
    'manual work remains available on conflict and reload requires consent',
    (t) async {
      Future<Json> api(String action, Json body) async {
        if (action == 'load') return version(8);
        if (action == 'read') throw const CloudError('접근 제한');
        expect(action, 'save');
        expect(body['rev'], 8);
        throw const CloudError('충돌', 409);
      }

      await t.pumpWidget(
        MaterialApp(
          home: SurveyPage(event: event, request: api, open: (_, __) async {}),
        ),
      );
      await t.pumpAndSettle();
      await tap(t, '문항 불러오기');
      await type(t, '문항', '의견');
      await type(t, '답변', '직접 쓴 내용');
      await tap(t, '문항 추가');
      await tap(t, '문항 삭제');
      await tap(t, '웹에 답변 저장');
      expect(find.textContaining('다른 기기'), findsOneWidget);
      await t.tap(find.byTooltip('답변 새로고침'));
      await t.pumpAndSettle();
      await tap(t, '취소');
      expect(t.widget<TextField>(input('답변')).controller!.text, '직접 쓴 내용');
    },
  );
}
