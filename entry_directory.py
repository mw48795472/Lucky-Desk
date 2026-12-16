"""Cross-check missing participation destinations against published event pages.
Only fetch the public directory. No visiting forms, accounts or participation redirects.
"""
from collections import defaultdict
from datetime import date
import json
import re
import time

import collect
import destinations

ROOT = "https://ddalkak.work/"
INDEX = ROOT + "events.json"
PAGE = re.compile(r"https://ddalkak\.work/events/[a-z0-9-]{1,120}")
FORMS = {
    "naver_form": re.compile(r"https://form\.naver\.com/response/[A-Za-z0-9_-]{6,100}/?"),
    "google_form": re.compile(r"https://docs\.google\.com/forms/d/(?:e/)?[A-Za-z0-9_-]{12,160}/viewform/?"),
}
NOTICE = re.compile(r"https://(?:(?:m\.)?blog\.naver\.com/[\w.-]+/\d+|"
                    r"(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:p|reel)/[\w-]+|"
                    r"(?:www\.)?facebook\.com/[\w.]+/posts/[\w-]+)/?")
POST_HOSTS = {"인스타그램": "instagram.com/", "페이스북": "facebook.com/"}
LIMIT = 10


def compact(value):
    return re.sub(r"[^a-z0-9가-힣]", "", value.lower())


def owner(name):
    # Normalize office suffixes without merging a municipality and its district.
    name = compact(name).replace("광역시", "")
    return re.sub(r"([시군구])청$", r"\1", name)


def key(host, end, count):
    return owner(host), end, count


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
    # Never substitute a shared form for channel-specific posts, comments or DM instructions.
    platform = event["platform"]
    if platform not in ("웹사이트", "SNS", *POST_HOSTS) or not event["winners"]:
        return None
    steps = event["steps"]
    how = steps + event.get("details", "")
    if re.search(r"채널마다|채널별|DM|메시지|쪽지", how, re.I):
        return None
    if "댓글" in how and platform not in POST_HOSTS:
        return None
    if any(name in how and name != platform for name in POST_HOSTS):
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
    if ("네이버폼" in compact(steps) and row["channel"] != "naver_form"
            or "구글폼" in compact(steps) and row["channel"] != "google_form"):
        return None
    # A matching organizer, date and number of winners still need a prize in common.
    prize = compact(event["title"] + event["prize"])
    names = [compact(p["name"]) for p in row.get("prizes", []) if isinstance(p, dict) and isinstance(p.get("name"), str)]
    if any(len(name) >= 4 and name in prize for name in names):
        return row
    brands = ("네이버페이", "디지털온누리", "에어팟", "맥북", "투썸", "다이소", "올리브영", "메가커피", "스타벅스")
    if any(brand in prize and any(brand in name for name in names) for brand in brands):
        return row
    if event.get("announcement") and any(prize.startswith(name.removeprefix("모바일")) for name in names
                                         if len(name.removeprefix("모바일")) >= 4):
        return row
    return None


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
        urls = re.findall(r'<a\b[^>]*href="([^"]+)"', fields.get(label, ""))
        if len(urls) == 1 and pattern.fullmatch(urls[0]):
            return destinations.normalize(urls[0])
        return ""
    url = address("응모 주소", FORMS[row["channel"]])
    if not url:
        return None
    announce = re.match(r"(\d{4})\.(\d{1,2})\.(\d{1,2})", collect.clean(fields.get("발표", "")))
    announcement = "%04d-%02d-%02d" % tuple(map(int, announce.groups())) if announce else ""
    return dict(url=url, notice=address("주최자 공지", NOTICE), announcement=announcement,
                page=row["page"], verified=row.get("lastVerifiedAt"))


def target(event, result):
    if not result or (result["announcement"] and event["announcement"]
                      and event["announcement"] != result["announcement"]):
        return None
    host = POST_HOSTS.get(event["platform"])
    if not host:
        return result
    # The form may be for proof of participation. Lead with the matching post.
    same_channel = result["notice"].startswith(("https://" + host, "https://www." + host))
    # The announcement platform may differ from the response site.
    steps = event["steps"]
    if (event.get("source") == collect.HOUSE and re.search(r"폼|설문", steps)
            and not re.search(r"댓글|태그|공유|좋아요|게시물|게시글|멘션|리그램", steps)):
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
        if (not event.get("end") or event["end"] < today or event.get("entryUrl")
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
            event.pop("directory", None)
