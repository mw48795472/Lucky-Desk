"""FreeTicket link discovery. Google URLs are for user clicks only, never fetched."""
import re
from urllib.parse import urlencode, urlsplit

from agent_tools import clean
from collect import HOUSE
from destinations import compatible, normalize

CHANNELS = {
    "인스타그램": "instagram.com", "페이스북": "facebook.com", "X": "x.com",
    "유튜브": "youtube.com", "스레드": "threads.com", "블로그": "blog.naver.com",
    "카카오톡": "pf.kakao.com", "카카오스토리": "story.kakao.com",
}
COMMON = set(("이벤트 참여 응모 참여하기 응모하기 팔로우 좋아요 구독 댓글 남기기 작성 후 제출 입력 등록 접속 "
              "프로필 링크 또는 클릭 네이버폼 구글폼 폼에 채널 계정 공식 게시물 게시물에 게시물의 공유 인증 "
              "완료 확인 번호 정답 선택 개인 개인정보 동의 사진 연락처 이름 경품 추첨 캡처 통해 QR코드 "
              "스캔 SNS 인스타 네이버 당첨 기프티콘 상품권 모바일 쿠폰 상당 그림 진짜 그림속 찾기 "
              "게시글 참여완료 참여자 참가자 팔로잉 표시 아래 설문에 설문을 응답하고 링크에서 구글폼으로 "
              "풀고 공개 접수 제출하기 남기고 응답 문항 모두 링크로 게시물에 인증샷 올리기 입력하고 로그인 "
              "필수 정보 최종 선택하고 활동 게시물에서 해당 남겨 캡쳐 작성하고 설치 댓글로 댓글에 "
              "성실히 구글 받은 모든 온라인 풀기 참고해 실행 추가 화면 상단 또는 관련 첨부 이상 이미지 "
              "버튼 공지 공지사항 링크트리 DM QR 기관 힌트 당첨자 개인정보를 정답을 방문 "
              "받자 챙기자 타자 적고 뽑고 읽고 남기면 싶은 올해 올해의 친구 태그하기 인증사진 폼제출 생략").split()) | set(CHANNELS)
IGNORE = re.compile(r"(?:\d+(?:명|문항|문제|개|분)\w*|(?:구글폼|네이버폼|링크|QR코드|힌트|문항|팔로우|당첨자|DM)\w*)", re.I)


def words(text):
    # No URLs, query operators or free-form model output in outbound searches.
    value = re.sub(r"\S+:\S+|\S+\.\S+/\S*|\d{7,}", " ", clean(text, 500))
    return re.findall(r"[가-힣A-Za-z0-9]+", value)


def options(event):
    owner = {w.lower() for w in words(event["host"])}
    # EventHouse stores the campaign title in details. The display title is often just a prize.
    campaign = event.get("details", "") if event.get("source") == HOUSE else ""
    gifts = set(words(event.get("prize", ""))) if campaign else set()
    for text in (campaign, event["steps"], event["title"]):
        tokens = (w.removesuffix("에서").removesuffix("하고") for w in words(text))
        terms = [w for w in tokens if 2 <= len(w) <= 16 and not w.isdigit()
                 and w.lower() not in owner and w not in COMMON and not IGNORE.fullmatch(w)
                 and (text != campaign or w not in gifts)]
        if terms:
            return list(dict.fromkeys(terms))[:24]
    return []


def lookup(event):
    """Produce useful links even before analysis and when Ollama is offline."""
    host = re.sub(r"\([^)]*@[^)]*\)|^\(사\)", "", event["host"])
    owner = " ".join(words(host or event["host"])[:6])[:55]
    choices = options(event)
    keywords = [w for w in event.get("analysis", {}).get("keywords", []) if w in choices][:3]
    subject = keywords or choices[:3]
    month = event["end"][:7].split("-")
    period = f"{month[0]}년 {int(month[1])}월" if len(month) == 2 else ""
    phrase = " ".join(filter(None, [owner, *subject, period, "이벤트"]))
    platform = event["platform"]
    if platform not in CHANNELS and re.search(r"(?<!\w)X(?!\w)|트위터", event["title"]+" "+event["steps"]):
        platform = "X"
    channels = ["인스타그램", "페이스북"]
    if platform in CHANNELS:
        channels = list(dict.fromkeys([platform, *channels]))
    links = []
    for name in [*channels, "공식 홈페이지"]:
        query = phrase + (" site:" + CHANNELS[name] if name in CHANNELS else " 공식 -site:freeticket.co.kr -site:eventhouse.kr")
        links.append([name, "https://www.google.com/search?" + urlencode({"q": query})])
    return {"phrase": phrase, "ai": bool(keywords), "links": links}


def original(event, details):
    state, links = details.lookup(event)
    if state != "found":
        return state, ""
    targets = set()
    for link in links:
        try:
            url = normalize(link)
        except ValueError:
            return "invalid", ""
        parts = urlsplit(url)
        if (parts.hostname in ("calendar.google.com", "www.google.com", "search.naver.com")
                or re.search(r"(?i)/(?:share|sharer|redirect|out|go|l\.php|intent|login)(?:[./]|$)", parts.path)):
            return "invalid", ""
        targets.add(url)
    if len(targets) != 1:
        return "multiple", ""
    target = targets.pop()
    return ("found", target) if compatible(event, target) else ("mismatch", "")
