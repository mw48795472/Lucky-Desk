import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/cloud.dart';
import 'package:luck_bunny/comment_settings.dart';
import 'package:luck_bunny/profile.dart';

const _blank = {
  'instagram': '',
  'facebook': '',
  'friends': <String>[],
  'tone': '자연스럽게',
  'emoji': false,
  'interests': '',
};

class _Service {
  final requests = <Json>[];
  final actors = <String?>[];
  Json prefs = _blank;
  int rev = 2;
  int? error;

  Future<Json> send(String op, Json fields, String? account) async {
    if (op == 'profile')
      return {'name': '홍길동', 'phone': '01012345678', 'rev': 1};
    if (op != 'comment') fail('Unexpected endpoint $op');
    requests.add(fields);
    actors.add(account);
    if (error != null) throw CloudError('unavailable', error!);
    if (fields['action'] == 'savePrefs') {
      prefs = fields['preferences'];
      rev++;
    }
    return {'rev': rev, 'preferences': prefs};
  }
}

Finder _field(String label) => find.byWidgetPredicate(
  (w) => w is TextField && w.decoration?.labelText == label,
);
Future<void> _tap(WidgetTester t, String label) async {
  final target = find.text(label);
  await t.ensureVisible(target);
  await t.pumpAndSettle();
  await t.tap(target);
  await t.pumpAndSettle();
}

Future<void> _type(WidgetTester t, String label, String text) async {
  final target = _field(label);
  await t.ensureVisible(target);
  await t.enterText(target, text);
  await t.pumpAndSettle();
}

Future<void> _open(
  WidgetTester t,
  _Service api, {
  ValueChanged<bool?>? result,
}) async {
  t.view.physicalSize = const Size(340, 724);
  t.view.devicePixelRatio = 1;
  addTearDown(t.view.reset);
  await t.pumpWidget(
    MaterialApp(
      home: Scaffold(
        body: Builder(
          builder: (ctx) => TextButton(
            onPressed: () async {
              final expired = await Navigator.push<bool>(
                ctx,
                MaterialPageRoute(
                  builder: (_) => ProfilePage(
                    account: Snapshot({
                      'account': 'demo',
                      'status': {'version': 1},
                      'events': <Json>[],
                    }),
                    cloud: Cloud(api.send),
                    onSaved: () {},
                  ),
                ),
              );
              result?.call(expired);
            },
            child: const Text('프로필 열기'),
          ),
        ),
      ),
    ),
  );
  await _tap(t, '프로필 열기');
  expect(api.requests, isEmpty);
  await _tap(t, '댓글 설정');
}

void main() {
  testWidgets(
    'my info opens separate preferences and saves normalized choices only',
    (t) async {
      final api = _Service();
      await _open(t, api);
      expect(api.requests, [
        {'action': 'prefs'},
      ]);
      for (final tone in commentTones) {
        expect(find.text(tone), findsOneWidget);
      }
      await _tap(t, '다정하게');
      await _tap(t, '이모지 사용');
      await _type(t, '관심사', ' 산책과 사진 ');
      await _type(t, '인스타그램 아이디', '@Bunny');
      await _type(t, '자주 태그하는 친구', '@joy, @jay_2 JOY');
      await _type(
        t,
        '페이스북 프로필 주소',
        'https://www.facebook.com/profile.php?id=123',
      );
      expect(api.requests.length, 1);
      await _tap(t, '설정 저장');
      expect(api.requests.last, {
        'action': 'savePrefs',
        'rev': 2,
        'preferences': {
          'instagram': 'bunny',
          'facebook': 'https://www.facebook.com/profile.php?id=123',
          'friends': ['joy', 'jay_2'],
          'tone': '다정하게',
          'emoji': true,
          'interests': '산책과 사진',
        },
      });
      expect(api.actors, ['demo', 'demo']);
      expect(find.text('댓글 설정을 저장했습니다.'), findsOneWidget);
      await t.pageBack();
      await t.pumpAndSettle();
      expect(find.byType(ProfilePage), findsOneWidget);
      await _tap(t, '댓글 설정');
      expect(
        t.widget<TextField>(_field('자주 태그하는 친구')).controller!.text,
        '@joy, @jay_2',
      );
      expect(
        t.widget<ChoiceChip>(find.widgetWithText(ChoiceChip, '다정하게')).selected,
        isTrue,
      );
    },
  );

  testWidgets(
    'invalid links, user names, excessive friends or personal interests never leave the phone',
    (t) async {
      final api = _Service();
      await _open(t, api);
      for (final (label, value) in [
        ('인스타그램 아이디', 'bad@handle'),
        ('인스타그램 아이디', 'bad..handle'),
        ('페이스북 프로필 주소', 'https://www.facebook.com.example.org/test'),
        ('자주 태그하는 친구', List.generate(11, (i) => 'user$i').join(' ')),
        ('관심사', '@private_user'),
        ('관심사', '010-1234-5678'),
      ]) {
        await _type(t, label, value);
        await _tap(t, '설정 저장');
        expect(api.requests, [
          {'action': 'prefs'},
        ]);
        await _type(t, label, '');
      }
    },
  );

  testWidgets(
    '409 keeps local edits and requires a reload before saving again',
    (t) async {
      final api = _Service();
      await _open(t, api);
      await _type(t, '관심사', '여행');
      api.error = 409;
      await _tap(t, '설정 저장');
      expect(api.requests.length, 2);
      expect(t.widget<TextField>(_field('관심사')).controller!.text, '여행');
      expect(find.text('설정 저장'), findsNothing);
      api
        ..error = null
        ..rev = 4
        ..prefs = {..._blank, 'interests': '기차 여행'};
      await _tap(t, '최신 설정 불러오기');
      expect(api.requests.last, {'action': 'prefs'});
      expect(t.widget<TextField>(_field('관심사')).controller!.text, '기차 여행');
      await _tap(t, '간결하게');
      await _tap(t, '설정 저장');
      expect(api.requests.last['rev'], 4);
      expect(api.prefs['interests'], '기차 여행');
    },
  );

  testWidgets(
    '401 while saving exits both account routes with an expired session',
    (t) async {
      final api = _Service();
      bool? expired;
      await _open(t, api, result: (v) => expired = v);
      await _tap(t, '유쾌하게');
      api.error = 401;
      await _tap(t, '설정 저장');
      expect(expired, isTrue);
      expect(find.byType(CommentSettings), findsNothing);
      expect(find.byType(ProfilePage), findsNothing);
    },
  );
}
