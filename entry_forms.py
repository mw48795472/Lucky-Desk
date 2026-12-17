"""Extract public response URLs from one event fragment. No network, app or model required."""
from html.parser import HTMLParser
import re
from urllib.parse import parse_qsl, urlsplit

GOOGLE = "docs.google.com"
NAVER = "form.naver.com"
KAKAO = "bizformplus.kakao.com"
PROVIDERS = {"google_form": GOOGLE, "naver_form": NAVER}
SHORT = re.compile(r"https://(?:forms\.gle|naver\.me)/[A-Za-z0-9_-]{5,80}/?")
PUBLIC_TEXT = re.compile(r"""https://(?:docs\.google\.com|form\.naver\.com|bizformplus\.kakao\.com|forms\.gle|naver\.me)[/?][^\s<>"'가-힣]+""", re.I)
EXCLUDE = re.compile(r"공유하기|친구에게공유|^공유$|광고|예시|샘플|정답확인|결과보기|당첨(?:자)?발표|당첨자정보|수령지|문의하기|수정하기|미리보기")
SKIP = {"script", "template", "noscript", "style", "nav", "aside", "footer", "svg"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def canonical_form(value):
    """Keep only a response form identity, never an edit link, token or prefilled answer."""
    if not isinstance(value, str) or len(value) > 2048 or re.search(r"[\s\\\x00-\x1f]", value):
        return ""
    try:
        p = urlsplit(value)
    except ValueError:
        return ""
    if p.scheme != "https" or p.netloc.lower() != p.hostname or p.fragment:
        return ""
    path = p.path.removesuffix("/")
    if p.hostname == KAKAO and not path and re.fullmatch(r"formId=MA-\d{1,12}", p.query):
        return f"https://{KAKAO}?{p.query}"
    for name, arg in parse_qsl(p.query, keep_blank_values=True):
        if not ((name == "usp" and arg in ("sharing", "sf_link", "dialog", "send_form", "header"))
                or (name == "embedded" and arg == "true") or name.startswith("utm_")):
            return ""
    if p.hostname == GOOGLE:
        path = re.sub(r"^/forms/u/\d+/", "/forms/", path)
        if re.fullmatch(r"/forms/d/(?:e/)?[A-Za-z0-9_-]{12,160}/viewform", path):
            return f"https://{GOOGLE}{path}"
    if p.hostname == NAVER and re.fullmatch(r"/response/[A-Za-z0-9_-]{6,100}", path):
        return f"https://{NAVER}{path}"
    return ""


class FormLinks(HTMLParser):
    """Parse a single card or participation field before reducing HTML to plain text."""
    def __init__(self, unwrap=None):
        super().__init__()
        self.unwrap = unwrap
        self.links = set()
        self.hidden = []
        self.control = None
        self.label = []
        self.urls = set()

    def add(self, value):
        if not value or not value.startswith("https://"):
            return
        if self.unwrap:
            try:
                value = self.unwrap(value)
            except ValueError:
                return
        url = canonical_form(value)
        if url or SHORT.fullmatch(value):
            (self.urls if self.control else self.links).add(url or value)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        skip = (tag in SKIP or any(k in a for k in ("hidden", "disabled", "data-go-for", "data-share"))
                or a.get("aria-hidden") == "true" or re.search(r"display\s*:\s*none", a.get("style") or "", re.I)
                or re.search(r"\b(?:recommend|related|ad|advertisement|share)\b", a.get("class") or "", re.I))
        if self.hidden or skip:
            if tag not in VOID:
                self.hidden.append(tag)
            return
        if tag in ("a", "button"):
            self.control = tag
            self.label = [a.get("title") or "", a.get("aria-label") or ""]
            self.urls = set()
            keys = ("data-official-url", "data-entry-url", "href", "data-url", "data-href", "data-go")
            self.attributes = [a.get(key) for key in keys]
            for value in self.attributes:
                self.add(value)
        elif tag == "iframe":
            self.add(a.get("src"))

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
            return
        if tag == self.control:
            if not EXCLUDE.search(re.sub(r"\s+", "", "".join(self.label))):
                self.finish_control()
            self.control = None

    def finish_control(self):
        self.links.update(self.urls)

    def handle_data(self, data):
        if self.hidden:
            return
        if self.control:
            self.label.append(data)
        if not EXCLUDE.search(re.sub(r"\s+", "", data)):
            for value in PUBLIC_TEXT.findall(data):
                self.add(value.rstrip(".,;:!?)]}›。·"))


def form_links(fragment, unwrap=None):
    parser = FormLinks(unwrap)
    parser.feed(fragment)
    parser.close()
    return parser.links


CATALOG = "https://ddalkak.work/events.json"
EVENT_PAGE = re.compile(r"https://ddalkak\.work/events/[a-z0-9-]{1,120}")


def catalog(rows, today):
    """Only announced, current campaigns from verified organizers, with a stable page ID."""
    selected = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("host"), dict):
            continue
        host, page = row["host"], row.get("page")
        end = row.get("endsAt")
        if (host.get("verified") is not True or not isinstance(host.get("name"), str) or not host["name"].strip()
                or not isinstance(row.get("title"), str) or not row["title"].strip()
                or not isinstance(page, str) or not EVENT_PAGE.fullmatch(page)
                or page.split("/")[-1] != row.get("id") or row.get("channel") not in ("google_form", "naver_form")
                or type(row.get("totalWinners")) is not int or row["totalWinners"] <= 0
                or not isinstance(row.get("prizes"), list) or not isinstance(end, str)
                or not re.fullmatch(r"\d{4}-\d\d-\d\d", end) or end < today
                or str(row.get("startsAt") or "") > today):
            continue
        selected.append(row)
    return sorted(selected, key=lambda r: (r["endsAt"], r["channel"] != "google_form", r["id"]))


def plain(text):
    from html import unescape
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def confirmed_page(row, html):
    """Match the indexed event before trusting the answer field. Never scan the whole page for URLs."""
    canonical = re.findall(r'<link\b[^>]*rel="canonical"[^>]*href="([^"]+)"', html)
    header = re.search(r"<header\b[^>]*>\s*<p\b[^>]*>(.*?)</p>\s*<h1\b[^>]*>(.*?)</h1>", html, re.S)
    if canonical != [row["page"]] or not header or plain(header[1]) != row["host"]["name"]:
        return None
    title = plain(header[2])
    if not title or not row["title"].endswith(title):
        return None
    fields = {}
    for term, value in re.findall(r"<dt\b[^>]*>(.*?)</dt>\s*<dd\b[^>]*>(.*?)</dd>", html, re.S):
        key = plain(term)
        if key in fields:
            return None
        fields[key] = value
    end = plain(fields.get("기간", "")).split("~")[-1].strip()
    date_match = re.match(r"(?:(\d{4})[.년]\s*)?(\d{1,2})[.월]\s*(\d{1,2})(?!\d)", end)
    if not date_match:
        return None
    year, month, day = date_match.groups()
    if f"{year or row['endsAt'][:4]}-{int(month):02}-{int(day):02}" != row["endsAt"]:
        return None
    forms = form_links(fields.get("응모 주소", ""))
    if len(forms) != 1:
        return None
    url = forms.pop()
    if urlsplit(url).hostname != PROVIDERS[row["channel"]]:
        return None
    steps = re.search(r"<h2\b[^>]*>\s*응모 순서\s*</h2>\s*<ol\b[^>]*>(.*?)</ol>", html, re.S)
    return dict(entryUrl=url, steps=plain(steps[1]) if steps else "",
                result=plain(fields.get("발표", "")), details="\n".join(
                    k + " · " + plain(fields[k]) for k in ("대상", "조건", "방식", "입력 정보") if k in fields))
