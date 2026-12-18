import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/entry_links.dart';
import 'package:luck_bunny/main.dart';

const form = 'https://form.naver.com/response/abcd123456';
Json data({String? state, String user = 'bunny'}) => {
  'account': user,
  'status': {'version': 1},
  'member': true,
  'agent': {'running': true},
  'pcLinks': {
    'connected': true,
    'jobs': [
      if (state != null) {'id': '1', 'jobId': 'job-1', 'state': state},
    ],
  },
  'events': [
    {
      'id': '1',
      'state': 'open',
      'title': '봄 행사',
      'source': '프리티켓',
      'end': '2099-01-01',
      'memo': '개인 기록',
      'url': 'https://freeticket.co.kr/deal/abc/',
      if (state == 'verified') ...{'directUrl': form, 'directKind': 'pc'},
    },
  ],
};

Future<void> tap(WidgetTester t, String label) async {
  final target = find.text(label);
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

Future<void> login(WidgetTester t, Transport send) async {
  await t.pumpWidget(MaterialApp(home: Desk(transport: send)));
  await t.enterText(find.byType(TextField).first, 'bunny');
  await t.enterText(find.byType(TextField).last, '12345678');
  await tap(t, '로그인');
}

void main() {
  test(
    'separate saved links from intermediaries, candidates and credentials',
    () {
      expect(Snapshot(data()).pcAgent, isNull);
      for (final url in [
        'https://www.freeticket.co.kr/1',
        'https://linktr.ee/my',
        'https://example.org/go?url=e',
        'https://private@example.org/index',
        'javascript:alert(1)',
        'https://127.0.0.1/home',
      ]) {
        expect(eventDirectLink({'directUrl': url}), isNull);
      }
      final saved = eventEntryLinks({
        'directUrl': '$form?entry.1=private',
        'directKind': 'saved',
      });
      expect(saved.first.address, form);
      expect(saved.first.label, '내가 저장한 응모 링크');
      final candidates = eventEntryLinks({
        'analysis': {
          'links': [
            {'url': form},
          ],
        },
      });
      expect(candidates.first.label, '검색 후보 · 직접 확인 필요');
    },
  );

  testWidgets(
    'personal PC refresh keeps drafts in editor and analysis and updates the list',
    (t) async {
      final calls = <String>[];
      Json? payload;
      await login(t, (op, body, key) async {
        calls.add(op);
        if (op == 'sign-in') return {};
        if (op == 'pc') {
          payload = {...body, 'key': key};
          return {'ok': true, 'jobId': 'job-1', 'state': 'queued'};
        }
        return data(state: key == null ? null : 'verified');
      });
      await tap(t, '봄 행사');
      await t.enterText(find.byType(TextField).last, '편집 중');
      await tap(t, 'AI 에이전트 분석');
      await t.enterText(find.byType(TextField).last, '변경한 공지');
      await tap(t, '내 PC · 응모 링크 찾기');
      await tap(t, '최종 링크 탐색 요청');
      expect(payload, {'action': 'queue', 'id': '1', 'key': 'bunny'});
      await t.pump(const Duration(seconds: 5));
      await t.pumpAndSettle();
      expect(find.text('최종 응모 링크'), findsOneWidget);
      expect(find.text('form.naver.com'), findsOneWidget);
      expect(find.text('변경한 공지'), findsOneWidget);
      await t.pump(const Duration(minutes: 2));
      await t.pageBack();
      await t.pumpAndSettle();
      expect(find.text('편집 중'), findsOneWidget);
      expect(find.text('최종 응모 링크 · form.naver.com'), findsOneWidget);
      await tap(t, '닫기');
      expect(find.byTooltip('설문 초안 열기'), findsOneWidget);
      expect(calls, ['sign-in', 'data', 'pc', 'data']);
    },
  );

  testWidgets(
    'pause suspends polling, account change on resume closes status page',
    (t) async {
      int checks = 0;
      await login(t, (op, body, key) async {
        if (op == 'sign-in') return {};
        return ++checks == 1
            ? data(state: 'running')
            : data(state: 'verified', user: 'another');
      });
      await tap(t, 'PC 연결');
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      await t.pump(const Duration(minutes: 1));
      expect(checks, 1);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      t.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await t.pumpAndSettle();
      expect(checks, 2);
      expect(find.text('로그인'), findsOneWidget);
      expect(find.text('봄 행사'), findsNothing);
    },
  );
}
