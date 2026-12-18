import 'package:flutter_test/flutter_test.dart';
import 'package:luck_bunny/comment_links.dart';

void main() {
  const ig = 'https://www.instagram.com';
  const fb = 'https://www.facebook.com';

  test(
    'canonical post URLs discard tracking, fragments and vanity handles',
    () {
      expect(
        postAddress(' https://m.instagram.com/kt.corp/p/Ab_-1/?igsh=x#foo '),
        '$ig/p/Ab_-1',
      );
      expect(postAddress('https://instagram.com/reel/ABC/'), '$ig/reel/ABC');
      expect(postAddress('$ig/tv/ABC'), '$ig/tv/ABC');
      for (final path in [
        'my.page/posts/pfbid1',
        'page/videos/21',
        'reel/21',
        'groups/group-name/posts/45',
        'groups/34/permalink/45',
        'share/45',
        'share/p/45',
        'share/r/45',
        'share/v/45',
      ]) {
        expect(
          postAddress('https://web.facebook.com/$path/?ref=foo'),
          '$fb/$path',
        );
      }
      for (final page in ['story.php', 'permalink.php']) {
        expect(
          postAddress(
            'https://m.facebook.com/$page?id=23&story_fbid=abc&ref=a',
          ),
          '$fb/$page?story_fbid=abc&id=23',
        );
      }
      expect(
        postAddress('$fb/photo.php?fbid=42&set=x'),
        '$fb/photo.php?fbid=42',
      );
      expect(postAddress('$fb/photo/?fbid=42'), '$fb/photo?fbid=42');
      expect(postAddress('$fb/watch/?v=123#foo'), '$fb/watch?v=123');
    },
  );

  test('rejects non-post, malformed, ambiguous and redirect targets', () {
    for (final value in [
      '',
      'http://instagram.com/p/abc',
      '$ig/profile/',
      '$fb/profile.php?id=42',
      'https://web.instagram.com/p/abc',
      'https://instagram.com:443/p/abc',
      'https://instagram.com.evil.org/p/abc',
      'https://evil@example.com/p/abc',
      'https://evil@facebook.com/reel/abc',
      'https://l.facebook.com/l.php?u=$ig/p/abc',
      '$ig/../p/abc',
      '$ig/p/%2fabc',
      '$ig/p/abc\n',
      '$ig\\@evil.org/p/abc',
      '$ig/p/abc//',
      '$ig/p/${'x' * 101}',
      '$fb/reel/a b',
      '$fb/permalink.php?story_fbid=103',
      '$fb/story.php?story_fbid=a&id=xx',
      '$fb/watch?v=a&v=b',
      '$fb/photo?fbid=%FF',
      '$fb/photo?fbid=%2F',
    ]) {
      expect(postAddress(value), isNull, reason: value);
    }
  });

  test('prefers a post over forms, including mixed-platform notices', () {
    final event = {
      'directUrl': 'https://forms.gle/abc123',
      'url': 'https://event.example.org/detail',
      'steps': '구글폼도 제출하세요.',
      'relatedLinks': [
        ['게시물', '$ig/p/abc/'],
      ],
      'memo': '$fb/reel/111',
    };
    expect(eventPost(event), '$ig/p/abc');
    expect(isCommentEvent(event), isTrue);
    expect(
      eventPost({...event, 'details': '인증하기 ($fb/reel/456).'}),
      '$fb/reel/456',
    );
    expect(eventPost({...event, 'directUrl': '$fb/reel/789'}), '$fb/reel/789');
    expect(isCommentEvent({'platform': '인스타그램'}), isTrue);
    expect(isCommentEvent({'steps': '페북에서 친구 태그'}), isTrue);
    expect(isCommentEvent({'title': 'FB 댓글'}), isTrue);
    expect(isCommentEvent({'method': '기대평을 적어 주세요'}), isTrue);
    expect(isCommentEvent({'title': '인스타그램 댓글 없이 참여'}), isFalse);
    expect(isCommentEvent({'title': '팔로우만 하면 참여', 'url': '$ig/p/aa'}), isFalse);
    expect(isCommentEvent({'platform': '틱톡', 'steps': '댓글 남기기'}), isFalse);
    expect(isCommentEvent({'title': '유튜브 댓글', 'memo': '$ig/p/abc'}), isFalse);
  });

  test('public source and AI topic have distinct data boundaries', () {
    expect(
      commentSource({
        'title': '축제',
        'steps': '댓글',
        'details': ' 댓글 ',
        'description': '팔로우',
        'memo': '비공개',
        'name': '나',
      }),
      '축제\n댓글\n팔로우',
    );
    expect(commentSource({'details': '🌷' * 5000}).runes.length, 4000);
    expect(
      commentTopic('봄 축제 #서포터즈 @buddy hello@example.com $ig/p/aaa'),
      '봄 축제',
    );
    expect(commentTopic('이벤트 010-1234-5678'), '');
    expect(commentTopic('이벤트 API_KEY=hidden'), '');
    expect(commentTopic('🌷' * 500).runes.length, 300);
  });
}
