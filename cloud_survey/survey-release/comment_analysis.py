"""Extract suggestions from supplied event text only. No SNS access or posting."""
import re
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from survey_forms import Problem

BAD_URL = '인스타그램 또는 페이스북의 개별 게시물 주소를 입력해 주세요.'
IG_HOSTS = {'instagram.com', 'www.instagram.com', 'm.instagram.com'}
FB_HOSTS = {'facebook.com', 'www.facebook.com', 'm.facebook.com', 'web.facebook.com'}
IG_POST = re.compile(r'/(?:[A-Za-z0-9_][A-Za-z0-9_.]{0,29}/)?(p|reel|tv)/([A-Za-z0-9_-]{1,100})')
FB_ID = r'[A-Za-z0-9_-]{1,200}'
FB_USER = r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}'
FB_POST = re.compile(
    rf'/(?:{FB_USER}/(?:posts|videos)|groups/{FB_USER}/(?:posts|permalink)|reel|share(?:/[prv])?)/{FB_ID}'
)
FB_QUERY = {
    '/story.php': ('story_fbid', 'id'),
    '/permalink.php': ('story_fbid', 'id'),
    '/photo.php': ('fbid',),
    '/photo': ('fbid',),
    '/watch': ('v',),
}


def canonical(url):
    """Return a shareable HTTPS permalink with tracking, anchors and extra query removed."""
    if not isinstance(url, str) or len(url) > 2048 or re.search(r'[\x00-\x1f\x7f\\]', url):
        raise Problem(BAD_URL)
    url = url.strip()
    if not url:
        return ''
    if re.search(r'\s', url):
        raise Problem(BAD_URL)
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise Problem(BAD_URL) from None
    # Match the entire authority, not a suffix. No ports, credentials or redirect hosts.
    host = parsed.netloc.lower()
    path = parsed.path.removesuffix('/')
    if parsed.scheme != 'https' or not parsed.netloc.isascii():
        raise Problem(BAD_URL)
    if host in IG_HOSTS:
        post = IG_POST.fullmatch(path)
        if post:
            return f'https://www.instagram.com/{post[1]}/{post[2]}'
    if host in FB_HOSTS:
        base = 'https://www.facebook.com' + path
        if FB_POST.fullmatch(path):
            return base
        if path in FB_QUERY:
            query = parse_qs(parsed.query, keep_blank_values=True)
            selected = {}
            for key in FB_QUERY[path]:
                values = query.get(key, [])
                pattern = r'[0-9]{1,30}' if key == 'id' else FB_ID
                if len(values) != 1 or not re.fullmatch(pattern, values[0]):
                    raise Problem(BAD_URL)
                selected[key] = values[0]
            return base + '?' + urlencode(selected)
    raise Problem(BAD_URL)


TASK_LABELS = {
    'follow': '팔로우·구독 확인',
    'like': '좋아요 누르기',
    'share': '게시물 공유하기',
    'comment': '원문에 댓글 남기기',
    'tag': '친구 태그하기',
    'hashtag': '필수 해시태그 확인',
    'proof': '참여 인증 자료 준비',
    'form': '응모 폼 제출',
}
_LINK = re.compile(r'https?://[^\s<>"\'“”‘’]+', re.I)
_HASHTAG = re.compile(r'#([0-9a-zA-Z_가-힣]{1,50})(?![0-9a-zA-Z_가-힣])')
_FORM_LINK = re.compile(r'https?://(?:form\.naver\.com/response/|docs\.google\.com/forms/|forms\.gle/)', re.I)
# Analyze each instruction separately so "좋아요 필수, 공유는 선택" keeps only the first.
_BREAK = re.compile(r'[\r\n,;!?.|/。•]+|[1-9]\s*(?:\)|️⃣)|그리고|다음으로|(?<=필수)[+·]|(?<=완료)[+·]|(?<=선택)[+·]')
_OPTIONAL = re.compile(
    r'선택(?:사항)?(?!하|해|한|후|된|지)|불필요|필수(?:가|는)?아[님니닙]|필수[×✕❌x]|'
    r'필요(?:가|는)?없|하지않아도|하지마|하지말|안하셔도|안해도|없어도|없음|없이|금지|생략|불가|'
    r'당첨(?:확률|기회)(?:이|가)?(?:쑥|높|up|↑)|[×✕❌]|(?<![a-z])x(?![a-z])'
)
_CONDITIONS = {
    'follow': re.compile(r'팔로우|팔로잉|팔로하기|구독|친구추가|\bfollow\b'),
    'like': re.compile(r'좋아요|하트(?:누르|눌러|꾹|클릭)|\blike\b'),
    'share': re.compile(r'공유|리그램|리포스[팅트]|퍼가기|\b(?:share|repost)\b'),
    'tag': re.compile(r'(?<!해시)(?<!해쉬)태그|멘션|소환|@친구|친구언급'),
    'hashtag': re.compile(r'해[시쉬]태그|필수#|#(?:을|를)?(?:포함|필수|작성|남겨|사용)'),
    'proof': re.compile(r'캡[처쳐]|스크린[샷숏]|인증(?:샷|사진|이미지|화면)|(?:참여|댓글|팔로우|응모)인증'),
    'form': re.compile(r'네이버폼|구글(?:폼|설문)|(?<!플랫)폼(?:에|을|으로|작성|입력|제출|등록)|'
                       r'(?:인증|응모|참여|신청|이벤트|설문)폼|(?:google|naver)forms?'),
}
_KINDS = (
    ('퀴즈', r'퀴즈|정답|초성|빈칸|맞[혀춰]|이름을맞|ox문제'),
    ('기대평', r'기대평|기대되는|기대하는|기대포인트|기대감'),
    ('응원', r'응원|힘내'),
    ('축하', r'축하'),
    ('추천', r'추천|골라|선택해'),
    ('소감', r'감상평|후기|소감|느낀점'),
    ('사연', r'사연|추억|에피소드|경험담'),
    ('의견', r'의견|아이디어|바라는점|제안'),
)
_NUMBERS = {'한': 1, '두': 2, '세': 3, '네': 4, '다섯': 5, '여섯': 6,
            '일곱': 7, '여덟': 8, '아홉': 9, '열': 10}
_COUNT = re.compile(r'([0-9]{1,3}|' + '|'.join(_NUMBERS) + r')(?:[~〜-]\d+)?(?:명|인|분)(?!증)')
_FRIEND = re.compile(r'친구|지인|동료|사람|가족|분을')


def _mention_count(clause):
    # Count near the requested friend/mention, not e.g. the number of prizes.
    for match in _COUNT.finditer(clause):
        left, right = clause[:match.start()], clause[match.end():]
        if re.search(r'(?:당첨자|당첨인원|경품|총|추첨)[:(]?$', left):
            continue
        if (re.search(r'(?:친구|지인|사람|동료|가족|태그|소환|멘션)(?:를|을|할|최소|이상|:|[(]){0,3}$', left)
                or re.match(r'(?:의|을|를|이상|이하|까지|[)]){0,3}(?:친구|사람|지인|태그|멘션|소환)', right)):
            count = match[1]
            return min(10, int(count) if count.isdigit() else _NUMBERS[count])
    return 1


def analyze(source, url=''):
    """Return hints, never evidence that a task was performed or a post is accessible."""
    if not isinstance(source, str) or len(source) > 4000 or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]', source):
        raise Problem('이벤트 제목과 참여 방법은 4,000자 이내로 입력해 주세요.')
    post = canonical(url)
    if not post:
        for match in _LINK.finditer(source):
            try:
                post = canonical(match[0].rstrip(').,;!]}〉】。'))
            except Problem:
                continue
            if post:
                break
    # Remove full URLs before applying any compatibility normalization. Never turn
    # pasted lookalikes into links. Keep direct form links as a checklist hint.
    stripped = _LINK.sub(lambda m: ' 응모폼 ' if _FORM_LINK.match(m[0]) else ' ', source)
    stripped = re.sub(r'[①-⑳]', '\n', stripped)
    caption = unicodedata.normalize('NFKC', stripped)
    text = caption.lower()
    if post:
        platform = 'instagram' if urlsplit(post).netloc in IG_HOSTS else 'facebook'
    else:
        ig = bool(re.search(r'인스타|인별그램|instagram|\b(?:ig|insta)\b', text))
        fb = bool(re.search(r'페이스북|페북|facebook|\bfb\b', text))
        platform = ('instagram' if ig else 'facebook') if ig != fb else ''

    # Candidate tags preserve original case. They are offered for user selection,
    # never treated as mandatory merely because they occur in the post.
    hashtags = []
    seen = set()
    for match in _HASHTAG.finditer(caption):
        tag = match[0]
        if tag.casefold() not in seen and re.search('[a-zA-Z가-힣]', tag) and not re.search(r'\d{8}', tag.replace('_', '')):
            seen.add(tag.casefold())
            hashtags.append(tag)
            if len(hashtags) == 20:
                break

    keys = {'comment'}
    mentions = 0
    # Strip handles and promotional hashtags before looking for instructions.
    # A leading '#좋아요' in the caption alone does not imply a required like.
    redacted = re.sub(r'@[a-z0-9_.]+', '', _HASHTAG.sub('#', text))
    for sentence in _BREAK.split(redacted):
        clean = re.sub(r'\s+', '', sentence)
        if not clean or _OPTIONAL.search(clean):
            continue
        for key, pattern in _CONDITIONS.items():
            if not pattern.search(clean):
                continue
            if key == 'tag':
                # A brand tag does not tell us how many friends to include.
                if _FRIEND.search(clean) or '소환' in clean or _COUNT.search(clean):
                    mentions = max(mentions, _mention_count(clean))
            keys.add(key)
    tasks = []
    for key, label in TASK_LABELS.items():
        if key in keys:
            if key == 'tag':
                label = f'친구 {mentions}명 태그하기' if mentions else '태그할 계정 확인'
            tasks.append(dict(key=key, label=label))
    compact = re.sub(r'\s+', '', text)
    kind = next((name for name, pattern in _KINDS if re.search(pattern, compact)), '자유 댓글')
    return dict(platform=platform, url=post, tasks=tasks, hashtags=hashtags, mentions=mentions, kind=kind)
