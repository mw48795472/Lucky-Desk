import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/proof_links.dart';

void main() {
  const yt = 'https://www.youtube.com';
  const ig = 'https://www.instagram.com';
  const fb = 'https://www.facebook.com';
  const form = 'https://form.naver.com/response/abcDE';
  const google = 'https://docs.google.com/forms/d/e/aBcDEfg123456/viewform';

  test('proof clues come from public participation text only', () {
    for (final text in [
      '구독하고 응모',
      '인증 화면',
      '댓글 캡쳐 제출',
      '팔로우',
      '이웃 추가',
      '참여 인증',
      'Subscribe to the channel',
      'Attach a screenshot',
    ]) {
      expect(isProofEvent({'steps': text}), isTrue, reason: text);
    }
    expect(isProofEvent({'method': '친구 추가'}), isTrue);
    expect(isProofEvent({'title': '구독 없이 댓글만', 'memo': '캡처 인증샷'}), isFalse);
    expect(
      isProofEvent({'details': '휴대폰 본인인증', 'platform': 'YouTube'}),
      isFalse,
    );
  });

  test(
    'explicit capture conditions and validated primary channels take precedence',
    () {
      for (final kind in ['exempt', 'required', 'optional']) {
        expect(
          isProofEvent({
            'conditions': [
              {'key': 'capture', 'kind': kind},
            ],
          }),
          kind != 'exempt',
        );
      }
      expect(
        proofChannels({
          'channelPage': ['카카오톡', 'https://pf.kakao.com/_xabc/friend?ref=ad'],
          'directUrl': '$ig/p/Abc',
        }),
        ['https://pf.kakao.com/_xabc', '$ig/p/Abc'],
      );
      expect(
        proofChannels({
          'channelPage': ['$ig/p/Hidden', '$yt/redirect?url=$ig/p/Abc'],
          'directUrl': '$ig/p/Public',
        }),
        ['$ig/p/Public'],
      );
    },
  );

  test('extract canonical channels, videos and posts with no tracking', () {
    expect(
      proofChannels({
        'directUrl': form,
        'steps':
            '$yt/@봄토끼?sub_confirmation=1 https://youtu.be/8pUQNJdSMa0?si=abc',
        'details': '$yt/watch?v=8pUQNJdSMa0&ref=abc $yt/channel/UCaB_4',
        'relatedLinks': [
          ['카톡', 'https://pf.kakao.com/_xabc?from=qr'],
          ['인스타', '$ig/bunny.kr/'],
          ['이벤트', '$ig/bunny.kr/p/Abcd/'],
          ['페북', '$fb/profile.php?id=123&ref=ad'],
          ['블로그', 'https://m.blog.naver.com/bunny/23?referrer=abc'],
        ],
      }),
      [
        '$yt/@${Uri.encodeComponent('봄토끼')}',
        '$yt/watch?v=8pUQNJdSMa0',
        '$yt/channel/UCaB_4',
        'https://pf.kakao.com/_xabc',
        '$ig/bunny.kr',
        '$ig/p/Abcd',
        '$fb/profile.php?id=123',
        'https://blog.naver.com/bunny/23',
      ],
    );
  });

  test('forms take priority over event fallback and drop prefilled values', () {
    expect(
      proofForms({
        'directUrl': '$ig/p/Abc',
        'entryUrl': '$google?entry.1=private',
        'steps': '$form?foo=ad',
      }),
      unorderedEquals([google, form]),
    );
    expect(
      proofForms({'url': 'https://bizformplus.kakao.com/?formId=MA-123'}),
      ['https://bizformplus.kakao.com?formId=MA-123'],
    );
    expect(proofForms({'directUrl': '$ig/p/Abc?igshid=foo'}), ['$ig/p/Abc']);
    expect(
      proofForms({'url': 'https://mediahub.seoul.go.kr/missions/123?source=x'}),
      ['https://mediahub.seoul.go.kr/missions/123'],
    );
  });

  test(
    'never suggest arbitrary sites, personal memo or redirect and login links',
    () {
      for (final value in [
        'http://www.youtube.com/@test',
        'https://evil.org/submit',
        'https://evil@www.youtube.com/@test',
        '$yt:8443/@test',
        '$ig.example.com/p/Abc',
        '$yt/redirect?q=$form',
        'https://www.facebook.com/l.php?u=$form',
        '$ig/accounts/login',
        'https://naver.me/abcDE',
        'https://blog.naver.com/redirect?url=$ig/p/Abc',
        '$yt/watch?v=8pUQNJdSMa0&v=8pUQNJdSMa1',
        '$yt/@%FF',
      ]) {
        final event = {'directUrl': value, 'memo': '$form $ig/p/Abc'};
        expect(proofChannels(event), isEmpty, reason: value);
        expect(proofForms(event), isEmpty, reason: value);
      }
    },
  );
}
