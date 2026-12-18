"""Offline tests for comment checklists and post-only link normalization."""
import unittest

from comment_analysis import analyze, canonical, TASK_LABELS
from survey_forms import Problem


def keys(analysis):
    return [task['key'] for task in analysis['tasks']]


class Permalinks(unittest.TestCase):
    def test_instagram(self):
        self.assertEqual(canonical('   '), '')
        for host in ('instagram.com', 'www.instagram.com', 'm.instagram.com'):
            for path in ('p', 'reel', 'tv'):
                url = f'https://{host}/city.ig/{path}/D_2-h5/?igsh=secret#comments'
                result = canonical(url)
                self.assertEqual(result, f'https://www.instagram.com/{path}/D_2-h5')
                self.assertEqual(canonical(result), result)

    def test_facebook(self):
        for path in ('city/posts/pfbid0Aa_1', 'park.official/videos/45', 'reel/43',
                     'groups/travel/posts/3', 'groups/4/permalink/5', 'share/abc',
                     'share/p/XYZ', 'share/v/699', 'share/r/ABCD'):
            url = f'https://m.facebook.com/{path}/?mibextid=value'
            self.assertEqual(canonical(url), f'https://www.facebook.com/{path}')
        for path, query in [('photo.php', 'fbid=56'), ('photo', 'fbid=40'), ('watch', 'v=11'),
                            ('story.php', 'story_fbid=pfbidA&id=23'), ('permalink.php', 'story_fbid=90&id=2')]:
            url = f'https://web.facebook.com/{path}/?fbclid=secret&{query}&next=evil#data'
            result = canonical(url)
            self.assertEqual(result, f'https://www.facebook.com/{path}?{query}')
            self.assertEqual(canonical(result), result)

    def test_bad_and_non_post_urls(self):
        for bad in [
            1, {}, None, '/', 'http://facebook.com/reel/a', 'javascript:alert(1)',
            'https://www.instagram.com.evil.invalid/p/abc', 'https://evil@instagram.com/p/abc',
            'https://instagram.com@evil.invalid/p/abc', 'https://www.instagram.com:443/p/abc',
            'https://l.instagram.com/?u=https://instagram.com/p/abc',
            'https://facebook.com/l.php?u=https://www.instagram.com/p/abc',
            'https://instagram.com/p/a\tb', 'https://instagram.com/p/a\\b',
            'https://www.facebook.com/../posts/123', 'https://instagram.com/city',
            'https://facebook.com/brand', 'https://instagram.com/accounts/login/',
            'https://instagram.com/p/', 'https://instagram.com/p/a/comments',
            'https://facebook.com/watch', 'https://facebook.com/photo.php?fbid=3&fbid=4',
            'https://facebook.com/story.php?id=123', 'https://facebook.com/share/p/abc/def',
            'https://www.facebook.com/story.php?id=2&story_fbid=%2F%2Fevil.test%2F',
            'https://instagram.com/p/%2f..', 'https://instagram.com/p/'+'x'*2048,
        ]:
            with self.subTest(bad=bad), self.assertRaises(Problem):
                canonical(bad)

    def test_caption_links_and_priority(self):
        caption = ('인스타그램 원문 https://instagram.com/brand/ \n'
                   '(https://instagram.com/brand/p/Moon123/?igsh=private).\n'
                   '인증 https://form.naver.com/response/abcde')
        self.assertEqual(analyze(caption)['url'], 'https://www.instagram.com/p/Moon123')
        result = analyze(caption, 'https://m.facebook.com/city/posts/123')
        self.assertEqual(result['platform'], 'facebook')
        self.assertEqual(result['url'], 'https://www.facebook.com/city/posts/123')
        self.assertIn('form', keys(result))
        with self.assertRaises(Problem):
            analyze(caption, 'https://fake.example/redirect')
        self.assertEqual(analyze('https://www.facebook.com/l.php?u=https://instagram.com/p/abc')['url'], '')


class Conditions(unittest.TestCase):
    def test_korean_caption(self):
        data = analyze('''인스타그램 팔로우 이벤트
            ① @brand.city 공식 계정 팔로우 후 게시물 좋아요
            ② 댓글에 기대평과 함께 친구 두 명을 태그해주세요.
            ③ 필수 해시태그 #가을축제 #SEOUL_2026 #가을축제 #seoul_2026
            ④ 스토리 공유 후 캡처하여 네이버 폼에 등록''')
        self.assertEqual(data['platform'], 'instagram')
        self.assertEqual(data['kind'], '기대평')
        self.assertEqual(data['mentions'], 2)
        self.assertEqual(data['hashtags'], ['#가을축제', '#SEOUL_2026'])
        self.assertEqual(keys(data), list(TASK_LABELS))
        self.assertTrue(all(task['label'] for task in data['tasks']))

    def test_negated_and_optional_requirements(self):
        data = analyze('페이스북 퀴즈 정답을 댓글로 남겨 주세요. 팔로우 X, 좋아요 필요 없어요.\n'
                       '공유는 선택 사항! 친구 소환은 필수가 아닙니다. 해시태그 없이 작성')
        self.assertEqual(data['platform'], 'facebook')
        self.assertEqual(data['kind'], '퀴즈')
        self.assertEqual(data['mentions'], 0)
        self.assertEqual(keys(data), ['comment'])
        self.assertEqual(keys(analyze('좋아요 필수 / 친구 태그는 선택')), ['like', 'comment'])

    def test_counts(self):
        for phrase, expected in [
            ('친구 태그', 1), ('친구 3명 이상 태그', 3), ('4명의 친구를 소환', 4),
            ('두 명의 지인을 멘션', 2), ('친구 세 분을 태그', 3), ('친구 1~2명을 태그', 1), ('친구 20명 태그', 10),
            ('친구를 태그하면 20명 추첨', 1), ('총 20명 친구 태그하기', 1), ('공식 계정 태그', 0), ('해시태그', 0),
        ]:
            with self.subTest(phrase=phrase):
                self.assertEqual(analyze(phrase)['mentions'], expected)

    def test_candidates_are_not_required(self):
        data = analyze('축하 댓글 남기기 #팔로우 #공유 #좋아요 #01000000000')
        self.assertEqual(keys(data), ['comment'])
        self.assertEqual(data['hashtags'], ['#팔로우', '#공유', '#좋아요'])
        self.assertEqual(data['kind'], '축하')
        self.assertEqual(len(analyze(' '.join(f'#태그{i}' for i in range(50)))['hashtags']), 20)

    def test_platform_name_is_not_a_form(self):
        result = analyze('인별그램 플랫폼에서 응원 댓글을 적어주세요. 공유는 안 하셔도 됩니다.')
        self.assertEqual(result['platform'], 'instagram')
        self.assertEqual(keys(result), ['comment'])

    def test_limits(self):
        for value in (None, [], '문'*4001, '\x00', '\ud800'):
            with self.assertRaises(Problem):
                analyze(value)
        self.assertEqual(keys(analyze('문'*4000)), ['comment'])
        self.assertEqual(analyze('인스타그램과 페이스북')['platform'], '')


if __name__ == '__main__':
    unittest.main()
