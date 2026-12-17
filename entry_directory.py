"""Cross-check missing participation destinations against published event pages.
Only fetch the public directory. No visiting forms, accounts or participation redirects.
"""
from collections import defaultdict
from datetime import date
from html import unescape
import json
import re
import time
from urllib.parse import urlsplit

import collect
import destinations

ROOT = "https://ddalkak.work/"
INDEX = ROOT + "events.json"
PAGE = re.compile(r"https://ddalkak\.work/events/[a-z0-9-]{1,120}")
FORMS = {
    "naver_form": re.compile(r"https://form\.naver\.com/response/[A-Za-z0-9_-]{6,100}/?"),
    "google_form": re.compile(r"https://docs\.google\.com/forms/d/(?:e/)?[A-Za-z0-9_-]{12,160}/viewform/?"),
    "homepage": re.compile(r"https://mvoting\.seoul\.go\.kr/mvoting/voting/policyvote/"
                           r"selectPolicyvote\.do\?vote_no=[0-9]{1,12}"),
    # The index groups government surveys under "other". Only accept a specific survey.
    "other": re.compile(r"https://(?:www\.epeople\.go\.kr/nep/thk/qstnr/selectQstnrThinkBoxDetailPage\.npaid"
                        r"\?ideaRegNo=1AE-\d{4}-\d{7}|"
                        r"modu\.go\.kr/front/qustnrNew/qustnrNewFrontView\.do\?menu_id=421&qustnr_id=[a-f0-9]{32}"
                        r"(?:&(?:searchQustnrSttusCode|search_sj_cn|search_orgNm|search_code|search_txt|"
                        r"qustnr_bgnde|qustnr_endde|date_range|orderBy|miv_pageNo)(?:=[\w-]*)?)*)"),
}
NOTICE = re.compile(r"https://(?:(?:m\.)?blog\.naver\.com/[\w.-]+/\d+|"
                    r"(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:p|reel)/[\w-]+|"
                    r"(?:www\.)?youtube\.com/watch\?v=[A-Za-z0-9_-]{11}|"
                    r"(?:www\.)?facebook\.com/[\w.]+/posts/[\w-]+)/?")
POST_HOSTS = {"인스타그램": ("www.instagram.com", "instagram.com"),
              "페이스북": ("www.facebook.com", "facebook.com"),
              "블로그": ("blog.naver.com", "m.blog.naver.com"),
              "유튜브": ("www.youtube.com", "youtube.com")}
LIMIT = 10


def compact(value):
    return re.sub(r"[^a-z0-9가-힣]", "", value.lower())


def owner(name):
    # Normalize office suffixes without merging a municipality and its district.
    name = compact(name).replace("광역시", "")
    return re.sub(r"([시군구])청$", r"\1", name)


def key(host, end, count):
    return owner(host), end, count


def prize_key(text):
    """Compare the reward itself, including the denomination of a gift card."""
    def won(match):
        ten_thousands, thousands, units = (int(n or 0) for n in match.groups())
        return f"{ten_thousands*10000 + thousands*1000 + units}원"

    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = re.sub(r"(?<![\d.])(?=\d)(?:(\d{1,5})\s*만\s*)?(?:(\d)\s*천\s*)?(\d{0,9})\s*원(?:\s*권)?", won, text)
    text = re.sub(r"(?:총|추첨)?\s*\d+\s*명|\(\d+등\)", "", text)
    name = compact(text).replace("모바일", "").replace("기프티콘", "쿠폰")
    name = name.replace("투썸플레이스", "투썸").replace("메가mgc커피", "메가커피").replace("케익", "케이크")
    if re.search(r"\d원", name):
        name = re.sub(r"교환권|금액권|포인트|쿠폰", "", name)
        if re.search(r"[가-힣a-z]{2,}", re.sub(r"상품권|\d+원", "", name)):
            name = name.replace("상품권", "")
    elif len(name) >= 6:
        name = name.removesuffix("쿠폰")
    return name


def same_prize(event, prizes):
    # A shared add-on (e.g. a drink) does not establish that two bundles match.
    # Compare bundles as a whole, or compare an individually priced reward.
    def keys(text):
        for bundle in re.split(r"·|—|,(?!\d)", text):
            name = prize_key(bundle)
            if len(name) < 4 or re.fullmatch(r"\d+원|기프트카드", name):
                continue
            yield name
            if "원" in name:
                for part in re.split(r"\s+및\s+|[+&]", bundle):
                    priced = prize_key(part)
                    if re.search(r"[가-힣a-z]{2,}\d+원", priced):
                        yield priced

    def amounts(names):
        return set(re.findall(r"\d+원", " ".join(names)))

    offered = set(keys(event.get("prize") or event["title"]))
    listed = {k for p in prizes if isinstance(p, dict) and isinstance(p.get("name"), str)
              for k in keys(p["name"])}
    left, right = amounts(offered), amounts(listed)
    if left and right and left.isdisjoint(right):
        return False
    return bool(offered & listed)


def index_rows(text, today):
    payload = json.loads(text)
    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list) or not payload["events"]:
        raise ValueError("이벤트 목록 형식 변경")
    entries = defaultdict(list)
    for row in payload["events"]:
        if not isinstance(row, dict):
            continue
        host = row.get("host")
        if not isinstance(host, dict) or host.get("verified") is not True or not isinstance(host.get("name"), str):
            continue
        end, count = row.get("endsAt"), row.get("totalWinners")
        if not isinstance(end, str) or end < today or type(count) is not int or count <= 0:
            continue
        if owner(host["name"]):
            entries[key(host["name"], end, count)].append(row)
    return entries


def candidate(event, entries):
    # Require a single compatible channel and rule out private instructions.
    platform = event["platform"]
    if platform not in ("웹사이트", "SNS", *POST_HOSTS) or not event["winners"]:
        return None
    steps = event["steps"]
    how = steps + event.get("details", "")
    if re.search(r"채널마다|채널별|DM|메시지|쪽지", how, re.I):
        return None
    if "댓글" in how and platform not in POST_HOSTS:
        return None
    if any(name in how and name != platform for name in ("인스타그램", "페이스북")):
        return None
    options = entries.get(key(event["host"], event["end"], event["winners"]), [])
    if len(options) != 1:
        return None
    row = options[0]
    if (not isinstance(row.get("page"), str) or not PAGE.fullmatch(row["page"])
            or not isinstance(row.get("id"), str) or row["page"] != ROOT + "events/" + row["id"]
            or not isinstance(row.get("channel"), str) or row["channel"] not in FORMS
            or not isinstance(row.get("prizes"), list)):
        return None
    form = {"naver_form": "네이버폼", "google_form": "구글폼"}.get(row["channel"])
    if not destinations.matches_form(steps, form):
        return None
    if row["channel"] == "homepage" and (event["host"] != "서울특별시" or "엠보팅" not in how):
        return None
    quiz = re.search(r"퀴즈|정답|퍼즐", how)
    survey = re.search(r"설문|만족도|조사|투표", how)
    if row["channel"] == "other" and (row.get("entryType") != "survey" or not survey):
        return None
    if (row.get("entryType") == "quiz" and survey and not quiz
            or row.get("entryType") == "survey" and quiz and not survey):
        return None
    return row if same_prize(event, row["prizes"]) else None


def extract(row, html):
    # Both the page identity and the dated details must agree with the public index.
    if not re.search(r'<link\b[^>]*rel="canonical"[^>]*href="' + re.escape(row["page"]) + r'"', html):
        return None
    fields = {}
    for k, v in re.findall(r"<dt\b[^>]*>(.*?)</dt>\s*<dd\b[^>]*>(.*?)</dd>", html, re.S):
        label = collect.clean(k)
        if label in fields and label in ("응모 주소", "주최자 공지", "기간", "발표"):
            return None
        fields[label] = v
    last = collect.clean(fields.get("기간", "")).split("~")[-1].strip()
    if collect.near_date(last, date.fromisoformat(row["endsAt"])) != row["endsAt"]:
        return None
    def address(label, pattern):
        urls = [unescape(url) for url in re.findall(r'<a\b[^>]*\shref="([^"]+)"', fields.get(label, ""))]
        if len(urls) != 1:
            return ""
        try:
            url = destinations.normalize(urls[0])
        except ValueError:
            return ""
        return url if pattern.fullmatch(url) else ""
    url = address("응모 주소", FORMS[row["channel"]])
    if not url:
        return None
    announcement = collect.near_date(collect.clean(fields.get("발표", "")), date.fromisoformat(row["endsAt"]))
    result = dict(url=url, notice=address("주최자 공지", NOTICE), announcement=announcement,
                  page=row["page"], verified=row.get("lastVerifiedAt"))
    # Some organizers publish the instructions on a blog, but collect proof
    # of a comment on a different channel. Never infer that channel from the blog.
    sections = re.findall(r"<h2\b[^>]*>\s*응모 순서\s*</h2>\s*<ol\b[^>]*>(.*?)</ol>", html, re.S)
    if len(sections) == 1 and row["channel"] in ("naver_form", "google_form"):
        steps = collect.clean(sections[0])
        channels = [name for name in POST_HOSTS if name in steps]
        if len(channels) == 1 and re.search(r"댓글.*(?:캡처|캡쳐|인증샷).*(?:첨부|제출)", steps):
            result["proofChannel"] = channels[0]
    return result


def target(event, result):
    if not result or (result["announcement"] and event["announcement"]
                      and event["announcement"] != result["announcement"]):
        return None
    hosts = POST_HOSTS.get(event["platform"])
    if not hosts:
        return result
    # For a submission step, lead with the response form. Keep the matching
    # post available for actions that must be taken before submitting.
    same_channel = urlsplit(result["notice"]).hostname in hosts
    steps = event["steps"]
    if destinations.requires_form(event):
        proof = (result.get("proofChannel") == event["platform"]
                 and re.search(r"댓글.*(?:캡처|캡쳐|인증샷).*폼", steps))
        if destinations.POST_ACTION.search(steps) and not (same_channel or proof):
            return None
        return result if same_channel else dict(result, notice="")
    if not same_channel:
        return None
    return dict(result, url=result["notice"], form=result["url"], notice="")


class Directory:
    """One public index and a bounded page cache per refresh or analysis run."""
    def __init__(self):
        self.entries = None
        self.cache = {}
        self.failed = False

    def read(self, url):
        if not self.policy.can_fetch(collect.AGENT, url):
            raise ValueError("공개 링크 확인 제한")
        return collect.fetch(url, detail=True)

    def find(self, event):
        if self.failed or not event.get("winners"):
            return None
        try:
            return self._find(event)
        except (OSError, ValueError, TypeError, collect.HTTPException):
            self.failed = True
            raise

    def _find(self, event):
        if self.entries is None:
            self.policy = collect.robots(INDEX, detail=True)
            self.entries = index_rows(self.read(INDEX), collect.now().date().isoformat())
        row = candidate(event, self.entries)
        if not row:
            return None
        page = row["page"]
        old = event.get("directory", {})
        if old.get("page") == page and old.get("verified") and old["verified"] == row.get("lastVerifiedAt"):
            return old
        if page not in self.cache:
            if len(self.cache) >= LIMIT:
                return old if old.get("page") == page else None
            time.sleep(0.7)
            self.cache[page] = extract(row, self.read(page))
        return target(event, self.cache[page])


def fill(items, previous):
    """Only a successful public refresh performs lookups. Reuse unchanged verified pages."""
    today = collect.now().date().isoformat()
    todo = []
    for event in items:
        old = previous.get(event["url"], {})
        if (not event.get("end") or event["end"] < today or destinations.listing_target(event)
                or event.get("until") and event["until"] <= collect.now().isoformat()):
            continue
        identity = ("host", "title", "end", "until", "steps", "platform", "winners", "prize", "announcement", "details")
        if all(old.get(k) == event.get(k) for k in identity):
            if old.get("directory"):
                event["directory"] = old["directory"]
            if old.get("directKind") in ("checked", "detail", "agent", "saved"):
                continue
        todo.append(event)
    directory = Directory()
    until = time.monotonic() + 25
    # Look at actionable surveys first. Do not spend the page budget on comments.
    todo.sort(key=lambda e: bool(re.search(r"댓글|게시물|공유|좋아요|태그", e["steps"])))
    for event in todo:
        if time.monotonic() >= until:
            break
        result = directory.find(event)
        if result:
            event["directory"] = result
        else:
            old = event.pop("directory", None)
            if old and isinstance(items, collect.Listings):
                items.rejected_links[event["key"]] = old["page"]
