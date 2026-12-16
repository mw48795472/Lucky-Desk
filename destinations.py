"""Participation URLs are independent of the directory listing and user records."""
import re
from urllib.parse import parse_qsl, urlsplit

from collect import TICKET, public_link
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
    **{(item[0], item[1]): item[4] for item in PAGES},
    ("bf0efef209a1befa10c36ba6", "2026-12-16"): "https://www.instagram.com/p/Dg47KRZk0lF",
    ("9ccf54e69e9abeaacfc916bf", "2026-12-16"): "https://www.instagram.com/hamyang_korea/p/Dgt7PTHEyCp/",
    ("906d228f73c483d53ff3157e", "2026-12-16"): "https://www.instagram.com/eventworld_official/p/DguuZ7eT_Cv/",
    ("ce18d0a1c92183315882cd46", "2026-12-16"): "https://www.instagram.com/gumc_official/p/Dgy68mzRggh/",
    ("cab379392ca7762a576f04bb", "2026-12-16"): "https://www.instagram.com/hi_eugene_/p/Dgwd9l6uESk/",
    ("4731a53b0d48e6df5ec172bc", "2026-12-17"): "https://www.instagram.com/kt.corp/p/Dgwk4U8k5iY/",
    ("cde7bb19662d48b5a4536a2b", "2026-12-16"): "https://www.instagram.com/samcheokeu/p/Dgbd541IkkE/",
    ("919a00ad66a2113850225a37", "2026-12-20"): "https://www.instagram.com/p/DgggmbaHwRc/",
    # Two notices for the same city ballot, linked by news.seoul.go.kr/gov/archives/582305.
    ("42c2a7ccd1a844420fce8766", "2026-12-18"): "https://campaign.daum-kg.net/2026seoulnews/",
    ("0ff51d274102b44d57a43c6d", "2026-12-18"): "https://campaign.daum-kg.net/2026seoulnews/",
}

RELATED = {
    ("919a00ad66a2113850225a37", "2026-12-20"): [
        ("페이스북 채널", "https://www.facebook.com/gneducation"),
        ("인증샷 제출", "https://docs.google.com/forms/d/e/"
         "1FAIpQLSfNtWBB9RGEKd4HG-scDu-awIzF4eTYD3gbS4E_3q1vt_x0Iw/viewform?usp=dialog"),
        ("교육청 안내", "https://blog.naver.com/gne_education/224501468199"),
    ],
}


def normalize(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 2048 or not public_link(value):
        raise ValueError("공개 응모 페이지의 https 주소를 입력하세요.")
    parts = urlsplit(value)
    host = parts.hostname
    if (parts.scheme != "https" or parts.netloc.lower() != host
            or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
            or host.split(".")[-1] in ("localhost", "local", "internal", "lan")
            or host == "freeticket.co.kr" or host.endswith(".freeticket.co.kr")
            or re.search(r"[\x00-\x20\x7f\\]", value)):
        raise ValueError("프리티켓을 거치지 않는 외부 https 주소를 입력하세요.")
    if (host in ("google.com", "www.google.com", "google.co.kr", "www.google.co.kr")
            and parts.path.rstrip("/") in ("/search", "/url")):
        raise ValueError("검색 결과 대신 주최사의 게시물 주소를 입력하세요.")
    if any(host == d or host.endswith("." + d) for _, domains in PLATFORMS.values() for d in domains):
        provider, url = link_info(value)
        if provider == "instagram" and not re.fullmatch(
                r"/(?:[\w.]+/)?(?:p|reel|tv)/[\w-]+/?", parts.path):
            raise ValueError("인스타그램 게시물이나 릴스 주소를 입력하세요.")
        if host in ("l.facebook.com", "lm.facebook.com"):
            raise ValueError("페이스북 게시물의 원본 주소를 입력하세요.")
        return url
    if (re.search(r"(?i)/(?:login|signin|oauth|accounts|authorize)(?:[./]|$)", parts.path)
            or any(re.search(r"token|password|secret|session|^auth", k, re.I)
                   for k, _ in parse_qsl(parts.query + "&" + parts.fragment))):
        raise ValueError("로그인·인증 주소는 저장할 수 없습니다.")
    return value


def attach(event, saved):
    if event["source"] != TICKET or event["closed"]:
        return
    key = (event["id"], event["end"])
    if key in RELATED:
        event["relatedLinks"] = RELATED[key]
    for kind, value in (("saved", saved), ("checked", CHECKED.get(key)),
                        ("listing", event.get("entryUrl"))):
        if not value:
            continue
        try:
            url = normalize(value)
        except ValueError:
            continue
        event.update(directUrl=url, directKind=kind)
        return
