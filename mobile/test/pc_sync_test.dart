import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'reveal.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/entry_links.dart';
import 'package:luck_bunny/main.dart';
import 'package:luck_bunny/pc_monitor.dart';

const form = 'https://form.naver.com/response/abcd123456';
Json data({
  String? state,
  String user = 'bunny',
  String? provider,
  bool keepLink = false,
}) => {
  'account': user,
  'status': {'version': 1},
  'member': true,
  'agent': {'running': true},
  'pcLinks': {
    'connected': true,
    'jobs': [
      if (state != null)
        {
          'id': '1',
          'jobId': 'job-1',
          'state': state,
          if (provider != null) 'provider': provider,
          if (state == 'verified' || keepLink) 'url': form,
          'hops': 2,
        },
    ],
  },
  'events': [
    {
      'id': '1',
      'state': 'open',
      'saved': true,
      'title': '봄 행사',
      'source': '프리티켓',
      'end': '2099-01-01',
      'memo': '개인 기록',
      'url': 'https://freeticket.co.kr/deal/abc/',
      if (state == 'verified' || keepLink) ...{
        'directUrl': form,
        'directKind': 'pc',
      },
    },
  ],
};

/// Account actions live in the sheet behind the "name님" button.
Future<void> openAccountFor(WidgetTester t, Finder target) async {
  final account = find.byKey(const Key('account'));
  if (target.evaluate().isEmpty && account.evaluate().isNotEmpty) {
    await t.tap(account);
    await t.pumpAndSettle();
  }
}

Future<void> tap(WidgetTester t, String label) async {
  final target = find.text(label);
  // Event cards sit below the dashboard header; account items are in a sheet.
  if (label == 'PC 연결') {
    await openAccountFor(t, target);
  } else {
    await reveal(t, target);
  }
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
    'only verified PC jobs disclose their known tool, unknown strings stay hidden',
    () {
      for (final entry in const {
        'duck': 'DuckDuckGo 검색 도구',
        'naver': '네이버 검색 도구',
        'ollama': 'Ollama 웹 검색 도구',
        'source': '공지 원문에서 확인',
        'directory': '공개 이벤트 목록과 대조',
      }.entries) {
        final result = pcJobDetail({
          'state': 'verified',
          'provider': entry.key,
          'hops': 2,
        });
        expect(result, contains(entry.value));
        expect(result, contains('2단계 경유'));
        expect(
          result!.contains('Ollama 에이전트'),
          !['source', 'directory'].contains(entry.key),
        );
        for (final state in [
          'queued',
          'running',
          'error',
          'offline',
          'review',
          'missing',
          'expired',
        ]) {
          expect(pcJobDetail({'state': state, 'provider': entry.key}), isNull);
        }
      }
      for (final entry in const {
        'model_timeout': '응답 시간이 초과',
        'search_blocked': '검색 서비스에 접근할 수 없습니다',
        'model_error': '모델 오류',
      }.entries) {
        expect(
          pcJobDetail({'state': 'error', 'provider': entry.key}),
          contains(entry.value),
        );
        expect(
          pcJobDetail({'state': 'verified', 'provider': entry.key}),
          isNull,
        );
      }
      for (final state in ['error', 'verified']) {
        expect(
          pcJobDetail({'state': state, 'provider': 'privateToken'}),
          isNull,
        );
      }
      expect(
        pcJobDetail({
          'state': 'verified',
          'provider': 'source',
          'hops': 'privateToken',
        }),
        '공지 원문에서 확인',
      );
    },
  );

  testWidgets(
    'PC status and analysis distinguish verified work from a failed retry',
    (t) async {
      t.view.physicalSize = const Size(320, 740);
      t.view.devicePixelRatio = 1;
      addTearDown(t.view.reset);
      bool retry = false;
      await login(t, (op, body, key) async {
        if (op == 'sign-in') return {};
        return retry
            ? data(state: 'error', provider: 'model_timeout', keepLink: true)
            : data(state: 'verified', provider: 'naver');
      });
      await tap(t, 'PC 연결');
      const label = 'Ollama 에이전트 · 네이버 검색 도구 · 2단계 경유';
      expect(find.text('링크 확인 완료'), findsOneWidget);
      expect(find.text(label), findsOneWidget);
      await tap(t, '봄 행사');
      expect(find.text(label), findsOneWidget);
      expect(find.text('form.naver.com'), findsOneWidget);
      retry = true;
      await tap(t, '내 PC · 응모 링크 찾기');
      await tap(t, '결과 새로고침');
      expect(find.text('form.naver.com'), findsOneWidget);
      expect(find.textContaining('응답 시간이 초과'), findsOneWidget);
      expect(find.text(label), findsNothing);
      expect(find.textContaining('model_timeout'), findsNothing);
      await t.pageBack();
      await t.pumpAndSettle();
      expect(find.textContaining('응답 시간이 초과'), findsOneWidget);
      expect(find.text(label), findsNothing);
    },
  );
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
      // Close the keyboard, as a person would before scrolling up.
      FocusManager.instance.primaryFocus?.unfocus();
      await t.pumpAndSettle();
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
