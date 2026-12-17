"""Participation URLs are independent of the directory listing and user records."""
import re
from urllib.parse import parse_qsl, unquote, urlsplit

from collect import DANAWA, FORM_FEED, HOUSE, TICKET, public_link
from entry_forms import canonical_form
from social import PLATFORMS, link_info


# A handle, organizer or prize alone cannot identify a post. Bind each checked
# destination to one listing and deadline, even for multi-channel campaigns.
PAGES = [
    ["b5781e8b198b8f95db7f8431","2026-12-20","경기도 온라인 여론조사","신규 패널 가입 안내","https://survey.gg.go.kr/app/cscenter/view.do?bbsSn=12&bbscttSn=82116"],
    ["daf59155fe10f1d2a2c0a754","2026-12-21","수원시 새빛톡톡","설문투표 안내","https://www.suwon.go.kr/web/board/BD_board.view.do?bbsCd=1042&seq=20261207134909678"],
    ["b5fd74426c893b95b2050c5a","2026-12-22","문화포털","취향 등록 이벤트","https://www.culture.go.kr/portal/event/eventDec2026/list.do?menuNo=200182"],
    ["cb2971ea25d868b9b8ec5356","2026-12-31","에어코리아","고객만족도 조사","https://airkorea.or.kr/web/eventPopup"],
]
CHECKED = {
    **{(item[0], item[1]): item[4] for item in PAGES if not item[3].endswith("안내")},
    ("bf0efef209a1befa10c36ba6", "2026-12-16"): "https://www.instagram.com/p/Dg47KRZk0lF",
    ("9ccf54e69e9abeaacfc916bf", "2026-12-16"): "https://www.instagram.com/hamyang_korea/p/Dgt7PTHEyCp/",
    ("906d228f73c483d53ff3157e", "2026-12-16"): "https://www.instagram.com/eventworld_official/p/DguuZ7eT_Cv/",
    ("ce18d0a1c92183315882cd46", "2026-12-16"): "https://www.instagram.com/gumc_official/p/Dgy68mzRggh/",
    ("cab379392ca7762a576f04bb", "2026-12-16"): "https://www.instagram.com/hi_eugene_/p/Dgwd9l6uESk/",
    ("4731a53b0d48e6df5ec172bc", "2026-12-17"): "https://www.instagram.com/kt.corp/p/Dgwk4U8k5iY/",
    ("cde7bb19662d48b5a4536a2b", "2026-12-16"): "https://www.instagram.com/samcheokeu/p/Dgbd541IkkE/",
    ("919a00ad66a2113850225a37", "2026-12-20"): "https://docs.google.com/forms/d/e/"
        "1FAIpQLSfNtWBB9RGEKd4HG-scDu-awIzF4eTYD3gbS4E_3q1vt_x0Iw/viewform?usp=dialog",
    # Same post only for independently matched announcements on both directories.
    ("df667aa286fc4ebbd32a14db", "2026-12-16"): "https://form.naver.com/response/I9wrveCUrHM",
    ("ee5aff4977c452110dbdb065", "2026-12-16"): "https://form.naver.com/response/I9wrveCUrHM",
    ("51f004597bea9278b9f37d6b", "2026-12-16"): "https://form.naver.com/response/DetnESDTG2X",
    ("77bc6d0a092aedc4acd2a352", "2026-12-16"): "https://www.instagram.com/p/Dg6JxV_JAqK/",
    ("e57fff9631b11f8e5b22be16", "2026-12-16"): "https://www.instagram.com/p/Dg6JxV_JAqK/",
    # KORAD's notice 1332752 links to this form via naver.me/58qKhGaL.
    ("1bfd57927f4f297fb0157dff", "2026-12-18"): "https://form.naver.com/response/F4WAPuqiNFq",
    # EDU KOCCA's official participation button, event 76113.
    ("856210bb40cced9a37d40478", "2026-12-24"): "https://s.kric.com/enbioydh",
    ("aeaabb420bb37311596f83ab", "2026-12-24"): "https://s.kric.com/enbioydh",
    ("025e4bc2b288aba72c713010", "2026-12-20"): "https://www.mogef.go.kr/cp/ocp/cp_ocp_s001d.do?evtKey=evt943",
    ("b978cba0243eb9634b55a68e", "2026-12-17"): "https://bizformplus.kakao.com?formId=MA-5408",
    ("027b65c70cc405cceb4b9279", "2026-12-16"): "https://modu.go.kr/front/qustnrNew/qustnrNewFrontView.do?date_range=&menu_id=421&miv_pageNo=&orderBy=&qustnr_bgnde=&qustnr_endde=&qustnr_id=bfe46b282e464ab59b8ae54d4034227c&searchQustnrSttusCode=&search_code=&search_orgNm=&search_sj_cn=&search_txt=",
    # Two notices for the same city ballot, linked by news.seoul.go.kr/gov/archives/582305.
    ("42c2a7ccd1a844420fce8766", "2026-12-18"): "https://campaign.daum-kg.net/2026seoulnews/",
    ("0ff51d274102b44d57a43c6d", "2026-12-18"): "https://campaign.daum-kg.net/2026seoulnews/",
}

# A channel is a navigation aid, not a verified campaign permalink.
CHANNEL_PAGES = {
    **{(i, end): (label, url) for i, end, _, label, url in PAGES if label.endswith("안내")},
    ("68518ed9d170cac50e8e0663", "2026-12-16"): ("꿈마루 참여 안내 · 인스타그램", "https://www.instagram.com/p/Dgez8_pjwGY/"),
    ("55791177c9eb3f9371389cba", "2026-12-20"): ("EPIS LAB 설문 안내 · 인스타그램", "https://www.instagram.com/p/Dg69oFRPXDU/"),
    ("d90517cd4e54e73401477af1", "2026-12-20"): ("EPIS LAB 설문 안내 · 인스타그램", "https://www.instagram.com/p/Dg69oFRPXDU/"),
    ("d41397f4bff714178368903d", "2026-12-21"): ("국가생명윤리정책원 설문 안내", "https://www.instagram.com/p/Dg64veaBz6m/"),
    ("8792cb37d66c068cefa27679", "2026-12-20"): ("서울AI재단 앱 참여 안내", "https://mediahub.seoul.go.kr/missions/2000320"),
    ("c233610202960737b26446e9", "2026-12-18"): ("충청남도 공식 페이스북", "https://www.facebook.com/echungnam/"),
    ("b5a45255a5b6bf735391b18a", "2026-12-18"): ("충청남도 공식 X", "https://x.com/echungnam"),
    ("971d69271646ff6b9cf39b5f", "2026-12-18"): ("충청남도 공식 카카오스토리", "https://story.kakao.com/ch/chungnam/"),
}

RELATED = {
    ("1bfd57927f4f297fb0157dff", "2026-12-18"): [
        ("조사 안내", "https://www.korad.or.kr/korad/board/view.do?board_idx=1332752&manage_idx=22&menu_idx=54"),
    ],
    ("856210bb40cced9a37d40478", "2026-12-24"): [
        ("설문 안내", "https://edu.kocca.kr/edu/bbs/B0000048/view.do?delCode=0&menuNo=500203&nttId=76113&opt=&pageIndex=1"),
    ],
    ("ee5aff4977c452110dbdb065", "2026-12-16"): [("퀴즈 힌트 · 인스타그램", "https://www.instagram.com/p/DgwEpC1jPlY/")],
    ("df667aa286fc4ebbd32a14db", "2026-12-16"): [("퀴즈 힌트 · 인스타그램", "https://www.instagram.com/p/DgwEpC1jPlY/")],
    ("51f004597bea9278b9f37d6b", "2026-12-16"): [
        ("댓글 작성 · 인스타그램", "https://www.instagram.com/p/DguDnOpPial/"),
    ],
    ("40ccbf2889eab5a9756ca7b4", "2026-12-23"): [
        ("퀴즈 영상 · 유튜브", "https://www.youtube.com/watch?v=8pUQNJdSMa0"),
    ],
    ("68518ed9d170cac50e8e0663", "2026-12-16"): [
        ("꿈마루 이벤트 안내", "https://www.dreammaru.or.kr/home/kor/M013641646/board/notice/view.do?"
         "idx=cb00d1a0008a85e71a41b8741facbffed3ad6101fda8e4089592a20de5d113b3"),
    ],
    ("919a00ad66a2113850225a37", "2026-12-20"): [
        ("페이스북 채널", "https://www.facebook.com/gneducation"),
        ("이벤트 안내 · 인스타그램", "https://www.instagram.com/p/DgggmbaHwRc/"),
        ("교육청 안내", "https://blog.naver.com/gne_education/224501468199"),
    ],
}


# Only decode destinations present in public share links. Do not request the
# redirect, shortener or form, and never treat a random ?url= as evidence.
WRAPPERS = {
    ("l.instagram.com", "/"): {"u"},
    ("l.facebook.com", "/l.php"): {"u"},
    ("lm.facebook.com", "/l.php"): {"u"},
    ("www.youtube.com", "/redirect"): {"q"},
    ("youtube.com", "/redirect"): {"q"},
    **{(host, "/url"): {"q", "url"} for host in
       ("www.google.com", "google.com", "www.google.co.kr", "google.co.kr")},
}
INTERMEDIARIES = (
    "freeticket.co.kr", "eventhouse.kr", "suto.co.kr", "ddalkak.work",
    "linkareer.com", "wevity.com", "all-con.co.kr", "contestkorea.com",
    "linktr.ee", "linktree.com", "litt.ly", "link.inpock.co.kr", "inpf.link",
    "linkmix.co.kr", "linkin.bio", "bio.site", "beacons.ai", "linkbio.co.kr",
    "naver.me", "me2.do", "bit.ly", "bitly.com", "t.co", "tinyurl.com", "goo.gl",
    "vo.la", "han.gl", "url.kr", "shorturl.at", "buly.kr", "m.site.naver.com",
    "fb.me", "fb.watch", "kakao.link", "forms.gle", "l.instagram.com", "l.facebook.com",
    "lm.facebook.com", "search.naver.com", "calendar.google.com", "bing.com", "search.daum.net",
)


class Intermediary(ValueError):
    """A navigational link, so another independent source may still supply the entry."""


def _unwrap(value):
    for _ in range(3):
        if not isinstance(value, str) or not 1 <= len(value) <= 2048 or not public_link(value):
            raise ValueError("공개 응모 페이지의 https 주소를 입력하세요.")
        parts = urlsplit(value)
        keys = WRAPPERS.get((parts.hostname, parts.path or "/"))
        if not keys:
            return value
        if parts.scheme != "https" or parts.netloc.lower() != parts.hostname or parts.fragment:
            break
        targets = [v for k, v in parse_qsl(parts.query, keep_blank_values=True) if k in keys]
        if len(targets) != 1 or not targets[0].startswith("https://"):
            break
        value = targets[0]
    raise ValueError("이동 주소의 최종 응모 링크를 확인해 주세요.")


def normalize(value):
    value = _unwrap(value)
    form = canonical_form(value)
    if form:
        return form
    parts = urlsplit(value)
    host = parts.hostname
    if any(host == name or host.endswith("." + name) for name in INTERMEDIARIES):
        raise Intermediary("경유 사이트나 단축 주소를 열어 최종 응모 페이지의 주소를 입력하세요.")
    path = unquote(parts.path)
    params = parse_qsl(parts.query, keep_blank_values=True)
    if (parts.scheme != "https" or parts.netloc.lower() != host
            or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
            or host.split(".")[-1] in ("localhost", "local", "internal", "lan")
            or any(host.startswith(name + ".") for name in FORM_DOMAINS)
            or not path.strip("/") or parts.fragment.startswith(":~:text=")
            or re.search(r"(?i)/(?:share|sharer|redirect(?:or)?|out(?:link)?|f?go|l\.php|intent|search)(?:[./]|$)", path)
            or (not parts.query and re.fullmatch(r"(?i)/(?:index|main|home)(?:\.\w+)?/?", path))
            or re.search(r"[\x00-\x1f\x7f\\]|(?:^|/)\.{1,2}(?:/|$)", path)
            or any(re.fullmatch(r"(?i)(?:redirect|return|target|dest|next|continue|link|goto|out)(?:_?url|_?uri)?|url", k)
                   and v for k, v in params)):
        raise ValueError("수집처나 검색 결과 대신 실제 응모할 게시물 또는 폼의 https 주소를 입력하세요.")
    if host in ("google.com", "www.google.com", "google.co.kr", "www.google.co.kr", "www.naver.com", "naver.com"):
        raise Intermediary("검색 결과 대신 주최사의 게시물 주소를 입력하세요.")
    if (re.search(r"(?i)/(?:login|signin|oauth|accounts|authorize)(?:[./]|$)", path)
            or any(re.search(r"token|password|secret|session|^auth", k, re.I)
                   for k, _ in parse_qsl(parts.query + "&" + parts.fragment, keep_blank_values=True))):
        raise ValueError("로그인·인증 주소는 저장할 수 없습니다.")
    if host == "youtu.be":
        if not re.fullmatch(r"/[A-Za-z0-9_-]{11}/?", path):
            raise ValueError("유튜브 영상 주소를 확인하세요.")
        return "https://www.youtube.com/watch?v=" + path.strip("/")
    if host in ("www.youtube.com", "youtube.com", "m.youtube.com") and not (
            (parts.path == "/watch" and any(k == "v" and v for k, v in parse_qsl(parts.query)))
            or re.match(r"/(?:shorts|post|live)/[\w-]+", parts.path)):
        raise Intermediary("유튜브 영상 또는 게시물 주소를 입력하세요.")
    if host == "form.naver.com" and not re.fullmatch(r"/response/[\w-]+/?", parts.path):
        raise ValueError("네이버폼 응답 페이지를 입력하세요.")
    if host == "bizformplus.kakao.com":
        raise ValueError("카카오폼의 개별 응답 주소를 입력하세요.")
    if host == "docs.google.com":
        if not re.fullmatch(r"/forms/(?:u/\d+/)?d/(?:e/)?[\w-]+/viewform/?", parts.path):
            raise ValueError("구글폼 응답 페이지를 입력하세요.")
        # Keep prefilled answers intact, but don't force the sharer's account slot.
        path = re.sub(r"^/forms/u/\d+/", "/forms/", parts.path)
        return parts._replace(path=path).geturl()
    if host in ("blog.naver.com", "m.blog.naver.com"):
        if path == "/PostView.naver":
            owners = [v for k, v in params if k == "blogId"]
            posts = [v for k, v in params if k == "logNo"]
            if len(owners) == len(posts) == 1 and re.fullmatch(r"[\w.-]+", owners[0]) and posts[0].isdigit():
                return normalize(f"https://blog.naver.com/{owners[0]}/{posts[0]}")
        if not re.fullmatch(r"/[\w.-]+/\d+/?", parts.path):
            raise Intermediary("블로그 홈 대신 개별 게시물 주소를 입력하세요.")
    if host in ("threads.net", "www.threads.net", "threads.com", "www.threads.com") and not re.fullmatch(
            r"/@[\w.]+/post/[\w-]+/?", parts.path):
        raise Intermediary("스레드의 개별 게시물 주소를 입력하세요.")
    if host == "pf.kakao.com" and not re.fullmatch(r"/[\w-]+/\d+/?", parts.path):
        raise Intermediary("카카오톡 채널 홈 대신 개별 게시물 주소를 입력하세요.")
    if any(host == d or host.endswith("." + d) for _, domains in PLATFORMS.values() for d in domains):
        provider, url = link_info(value)
        if provider == "instagram" and not re.fullmatch(
                r"/(?:[\w.]+/)?(?:p|reel|tv)/[\w-]+/?", parts.path):
            raise Intermediary("인스타그램 게시물이나 릴스 주소를 입력하세요.")
        if provider == "facebook" and not (
                re.search(r"/(?:posts|videos|reel|events|permalink)/[^/]+", parts.path)
                or (parts.path in ("/permalink.php", "/story.php", "/photo.php")
                    and any(k in ("story_fbid", "fbid") for k, _ in parse_qsl(parts.query)))):
            raise Intermediary("페이스북 이벤트 게시물 주소를 입력하세요.")
        if provider == "x" and not re.fullmatch(r"/[\w]+/status/\d+/?", parts.path):
            raise Intermediary("X 게시물 주소를 입력하세요.")
        return url
    return value


POST_DOMAINS = {"인스타그램": ("instagram.com",), "페이스북": ("facebook.com", "fb.watch", "fb.me"),
                "블로그": ("blog.naver.com",), "유튜브": ("youtube.com", "youtu.be"),
                "스레드": ("threads.com", "threads.net"), "X": ("x.com", "twitter.com")}
FORM_DOMAINS = {"form.naver.com": "네이버폼", "docs.google.com": "구글폼", "bizformplus.kakao.com": "카카오폼"}
POST_ACTION = re.compile(r"댓글|덧글|태그|공유|좋아요|게시물|게시글|멘션|리그램")


def requires_form(event):
    steps = re.sub(r"\s+", "", event.get("steps", ""))
    return bool(re.search(r"(?<!플랫)폼|설문(?:에|을)?(?:지|조사|참여|응답|작성|링크|제출|접속|투표|\d*문항)"
                          r"|만족도조사|조사링크", steps))


def matches_form(steps, form):
    """An explicit form provider must match the response site."""
    required = {name + "폼" for name in re.findall(r"(네이버|구글|카카오)(?:폼|설문)", re.sub(r"\s+", "", steps))}
    return not required or required == {form}


def post_channel(url):
    host = urlsplit(url).hostname or ""
    return next((name for name, domains in POST_DOMAINS.items()
                 if any(host == d or host.endswith("." + d) for d in domains)), None)


def compatible(event, url):
    """Reject known channel conflicts in automatic links. A user may still override them."""
    host = urlsplit(url).hostname
    steps = re.sub(r"\s+", "", event.get("steps", ""))
    form = FORM_DOMAINS.get(host)
    if not matches_form(steps, form):
        return False
    channel = post_channel(url)
    if requires_form(event) and channel:
        return False
    platform = event.get("platform")
    if platform in POST_DOMAINS and POST_ACTION.search(steps):
        if form:
            return requires_form(event)
        if channel:
            return platform == channel
    return True


def choose_entry(event, links):
    """Choose among explicit participation controls, never arbitrary page links."""
    targets = set()
    has_notice = False
    for value in links:
        try:
            url = normalize(value)
        except Intermediary:
            continue
        except ValueError:
            return "invalid", ""
        if requires_form(event) and post_channel(url):
            # An announcement may explain participation, but cannot submit a form.
            has_notice = True
            continue
        targets.add(url)
    if not targets:
        return "intermediate", ""
    if len(targets) > 1:
        return "multiple", ""
    url = targets.pop()
    if has_notice and urlsplit(url).hostname not in FORM_DOMAINS:
        return "multiple", ""
    return ("found", url) if compatible(event, url) else ("mismatch", "")


def listing_target(event):
    if event.get("entryUrls"):
        return choose_entry(event, event["entryUrls"])[1]
    return choose_entry(event, [event["entryUrl"]])[1] if event.get("entryUrl") else ""


def attach(event, saved):
    if event["closed"]:
        return
    if event["source"] == DANAWA and re.fullmatch(r"https://event\.danawa\.com/[\w-]+/?", event["url"]):
        event.update(directUrl=event["url"], directKind="official")
    if event["source"] not in (TICKET, HOUSE, FORM_FEED):
        return
    key = (event["id"], event["end"])
    if key in CHANNEL_PAGES:
        event["channelPage"] = CHANNEL_PAGES[key]
    if key in RELATED:
        event["relatedLinks"] = RELATED[key]
    directory = event.get("directory", {})
    if directory.get("announcement") and event.get("announcement") and directory["announcement"] != event["announcement"]:
        directory = {}
    # Older batches stored the post as primary and the response form separately.
    if directory.get("form") and requires_form(event):
        directory = dict(directory, url=directory["form"], notice=directory.get("url"), form="")
    listing = canonical_form(event.get("entryUrl")) if event["source"] == FORM_FEED else listing_target(event)
    for kind, value in (("saved", saved), ("catalog" if event["source"] == FORM_FEED else "listing", listing),
                        ("checked", CHECKED.get(key)), ("directory", directory.get("url"))):
        if not value:
            continue
        try:
            url = normalize(value)
        except ValueError:
            continue
        if kind == "directory" and not compatible(event, url):
            continue
        event.update(directUrl=url, directKind=kind)
        if kind == "directory":
            for field, label in (("notice", "주최자 공지"), ("form", "응모 폼")):
                if directory.get(field):
                    try:
                        related = normalize(directory[field])
                    except ValueError:
                        continue
                    event["relatedLinks"] = [*event.get("relatedLinks", []), (label, related)]
        return
