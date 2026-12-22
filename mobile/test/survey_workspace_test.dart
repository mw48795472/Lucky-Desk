import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/main.dart';
import 'package:luck_bunny/survey.dart';
import 'package:luck_bunny/survey_page.dart';
import 'package:luck_bunny/survey_workspace.dart';

const link = 'https://form.naver.com/response/qa-preview';
const google = 'https://docs.google.com/forms/d/e/abcdefghi12345678/viewform';
const event = <String, dynamic>{
  'id': 'e1',
  'title': '우리 동네 소식',
  'platform': '인스타그램',
  'state': 'open',
  'saved': true,
  'directUrl': '$link?prefill=private',
};
const response = <String, dynamic>{
  'title': '도서관 만족도',
  'url': link,
  'questions': [
    {
      'kind': 'text',
      'title': '어떤 점을 개선하면 좋을까요?',
      'field': '',
      'required': false,
      'options': <String>[],
      'page': 1,
    },
  ],
};
const empty = {
  'rev': 0,
  'document': {'url': '', 'answers': <Json>[]},
};

Finder field(String label) => find.byWidgetPredicate(
  (w) => w is TextField && w.decoration?.labelText == label,
);

Future<void> tap(WidgetTester tester, Finder target) async {
  await tester.ensureVisible(target);
  await tester.pumpAndSettle();
  await tester.tap(target);
  await tester.pumpAndSettle();
}

void main() {
  test('include original service and validated form hosts', () {
    expect(eventPlatforms(event), {'인스타그램', '네이버폼'});
    expect(
      eventPlatforms({
        'platform': 'Google Forms',
        'relatedLinks': [
          ['링크', link],
          ['기타', google],
        ],
      }),
      {'구글폼', '네이버폼'},
    );
    expect(
      eventPlatforms({'url': 'https://form.naver.com.invalid/response/abcde'}),
      isEmpty,
    );
  });

  testWidgets('platform selection, quick import and wide workspace', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1080, 880);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final calls = <String>[];
    Future<Json> api(String op, Json fields, String? key) async {
      if (op == 'sign-in') return {};
      if (op == 'data')
        return {
          'account': 'demo',
          'status': {'version': 1},
          'events': [
            event,
            {...event, 'title': '소식지', 'id': 'e2', 'directUrl': google},
          ],
        };
      expect(op, 'survey');
      expect(fields['id'], 'e1');
      calls.add(fields['action']);
      if (fields['action'] == 'load') return empty;
      expect(fields['action'], 'read');
      expect(fields['url'], link);
      return response;
    }

    await tester.pumpWidget(MaterialApp(home: Desk(transport: api)));
    await tester.enterText(field('아이디 또는 이메일'), 'demo');
    await tester.enterText(field('비밀번호'), 'test');
    await tap(tester, find.text('로그인'));
    await tap(tester, find.byTooltip('응모 방식 선택'));
    await tap(tester, find.text('네이버폼'));
    expect(find.text('우리 동네 소식'), findsOneWidget);
    expect(find.text('소식지'), findsNothing);
    await tap(tester, find.byTooltip('설문 초안 열기'));
    expect(calls, ['load', 'read']);
    expect(
      tester.widget<TextField>(field('문항')).controller!.text,
      '어떤 점을 개선하면 좋을까요?',
    );
    expect(
      tester.getCenter(field('문항')).dx,
      lessThan(tester.getCenter(find.text('form.naver.com')).dx),
    );
    expect(find.text('브라우저로 열기'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
    'tabs and rotation preserve edits and keep private text out of links',
    (tester) async {
      tester.view.physicalSize = const Size(340, 760);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      final opened = <String>[];
      final actions = <String>[];
      await tester.pumpWidget(
        MaterialApp(
          home: SurveyPage(
            event: event,
            request: (action, fields) async {
              actions.add(action);
              return action == 'load' ? empty : response;
            },
            open: (_, url) async => opened.add(url),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('form.naver.com'), findsNothing);
      await tap(tester, find.text('문항 불러오기'));
      await tester.ensureVisible(field('답변'));
      await tester.enterText(field('답변'), '저장하지 않은 초안');
      await tap(tester, find.text('설문 원본'));
      expect(find.text('form.naver.com'), findsOneWidget);
      expect(field('답변'), findsNothing);
      await tap(tester, find.text('브라우저로 열기'));
      expect(opened, [link]);
      tester.view.physicalSize = const Size(844, 390);
      await tester.pumpAndSettle();
      expect(
        tester.widget<TextField>(field('답변')).controller!.text,
        '저장하지 않은 초안',
      );
      expect(find.text('form.naver.com'), findsOneWidget);
      tester.view.physicalSize = const Size(340, 760);
      await tester.pumpAndSettle();
      await tap(tester, find.text('초안'));
      expect(
        tester.widget<TextField>(field('답변')).controller!.text,
        '저장하지 않은 초안',
      );
      await tester.ensureVisible(field('구글폼 또는 네이버폼 주소'));
      await tester.enterText(field('구글폼 또는 네이버폼 주소'), google);
      await tester.pumpAndSettle();
      expect(
        tester.widget<SurveyWorkspace>(find.byType(SurveyWorkspace)).address,
        '',
      );
      expect(find.text('form.naver.com', skipOffstage: false), findsNothing);
      expect(actions, ['load', 'read']);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'saved draft wins over event links and does not rerun the importer',
    (tester) async {
      final actions = <String>[];
      await tester.pumpWidget(
        MaterialApp(
          home: SurveyPage(
            event: event,
            importSingleLink: true,
            request: (action, _) async {
              actions.add(action);
              return {
                'rev': 1,
                'document': documentFor(google, [
                  Answer(question: '의견', answer: '저장한 답변'),
                ]),
              };
            },
            open: (_, __) async =>
                fail('Do not open any external page automatically'),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(actions, ['load']);
      expect(find.text('docs.google.com'), findsOneWidget);
      expect(tester.widget<TextField>(field('답변')).controller!.text, '저장한 답변');
      expect(tester.takeException(), isNull);
    },
  );
}
