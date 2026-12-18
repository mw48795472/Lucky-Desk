"""Read-only HTTPS transport and bounded, non-scripted entry-link navigation."""
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPSConnection, HTTPException
import ipaddress
import re
import socket
import ssl
import time
from urllib.parse import parse_qsl, quote, unquote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import collect
import destinations
import entry_forms

HOUSE = "www.eventhouse.kr"
SEARCH = "html.duckduckgo.com"
MAX_HOPS = 5
NETWORK_ERRORS = (ValueError, OSError, HTTPException, UnicodeError)
ACTION = re.compile(r"(?:참가|참여|응모|신청|인증|설문|투표|이벤트|구글폼|네이버폼|제출|바로가기)")
EXCLUDE = re.compile(r"발표|결과|공유|로그인|개인정보|약관|구독|팔로우|힌트|다운로드|예시|가이드")
BLOCKED = re.compile(r"(?i)(?:^|/)(?:login|logout|oauth|auth|signin|signup|account[s]?|password|"
                     r"delete|submit|unsubscribe|payment|checkout|callback|api|admin|formResponse)(?:[./]|$)")
SECRET = re.compile(r"(?i)token|password|secret|session|^auth|^(code|state|key|email|phone|signature|sig|"
                    r"access|confirm|delete|submit|unsubscribe|callback)$")
HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
# Exact decoded Korean missing-file page, pinned so changes (including a
# robots policy or challenge page) fail closed until reviewed.
HOUSE_MISSING_SHA256 = "af318cf5b26357c7d9b6a983dc7978b76800948448411ef08ce4486d99a8c0ab"


def checked(url):
    if not isinstance(url, str) or len(url) > 2048 or not collect.public_link(url):
        raise ValueError("url")
    p = urlsplit(url)
    host = p.hostname
    path = unquote(p.path)
    if (p.scheme != "https" or p.netloc.lower() != host or not HOST.fullmatch(host)
            or host.endswith((".local", ".localhost", ".internal", ".lan", ".onion"))
            or re.search(r"[\x00-\x1f\x7f\\]|(?:^|/)\.{1,2}(?:/|$)|%[0-9a-fA-F]{2}", path)
            or BLOCKED.search(path) or host.startswith(("accounts.", "login.", "auth.", "mail."))
            or host in ("freeticket.co.kr", "suto.co.kr") or host.endswith((".freeticket.co.kr", ".suto.co.kr"))
            or any(SECRET.search(k) for k, _ in parse_qsl(p.query + "&" + p.fragment, keep_blank_values=True))):
        raise ValueError("restricted")
    if host == "eventhouse.kr" or host.endswith(".eventhouse.kr"):
        if host != HOUSE or not re.fullmatch(r"/sites/fgo\.php\?fnum=\d+-[a-zA-Z0-9]+&go=2", p.path+"?"+p.query):
            raise ValueError("house")
    return p


def addresses(host):
    # Resolve once. Connect to a checked numeric address, with the original TLS name.
    ips = [ipaddress.ip_address(a[4][0]) for a in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
    if not ips or any(not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or
                      ip.is_link_local or ip.is_unspecified or
                      (ip.version == 6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo or
                       ip in ipaddress.ip_network("64:ff9b::/96"))) for ip in ips):
        raise ValueError("private")
    return sorted(ips, key=lambda ip: ip.version)


class PublicConnection(HTTPSConnection):
    def connect(self):
        ip = addresses(self.host)[0]
        with socket.create_connection((str(ip), 443), self.timeout) as sock:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def request(host, target, limit):
    conn = PublicConnection(host, timeout=5, context=ssl.create_default_context())
    try:
        conn.request("GET", quote(target, safe="/:?&=%+~;,@!$'()*-._"),
                     headers={"User-Agent": collect.AGENT, "Accept": "text/html, text/plain"})
        res = conn.getresponse()
        if res.status != 200:
            return res.status, res.getheader("Location", ""), ""
        if res.headers.get_content_type() not in ("text/html", "text/plain", "application/xhtml+xml"):
            raise ValueError("type")
        data = res.read(limit+1)
        if len(data) > limit:
            raise ValueError("size")
        charset = res.headers.get_content_charset() or "utf-8"
        return 200, "", data.decode("cp949" if charset in ("euc-kr", "cp949") else "utf-8", "replace")
    finally:
        conn.close()


class Reader:
    """One event. Fail closed on crawl restrictions, challenges or unknown response types."""
    def __init__(self):
        self.rules = {}
        self.remaining = 65

    def get(self, url):
        # Count network work across all hops, without charging model inference.
        if self.remaining <= 0:
            raise TimeoutError
        start = time.monotonic()
        try:
            return self._get(url)
        finally:
            self.remaining -= time.monotonic() - start

    def _get(self, url):
        p = checked(url)
        host = p.hostname
        if host not in self.rules:
            code, location, rules = request(host, "/robots.txt", 128_000)
            # EventHouse redirects missing robots to a fixed HTTP 404. Verify over TLS.
            if host == HOUSE and code == 302 and location == "http://www.eventhouse.kr/404.html":
                code, target, rules = request(host, "/404.html", 4096)
                if code == 200:
                    if (target or len(rules) != 595
                            or sha256(rules.encode("utf-8")).hexdigest() != HOUSE_MISSING_SHA256):
                        raise ValueError("robots")
                    code = 404
            if code not in (200, 404, 410) or (code == 200 and "<html" in rules.lower()):
                raise ValueError("robots")
            policy = RobotFileParser()
            policy.parse(rules.splitlines() if code == 200 else [])
            self.rules[host] = policy
        if not self.rules[host].can_fetch(collect.AGENT, url):
            raise ValueError("robots")
        return request(host, (p.path or "/") + ("?"+p.query if p.query else ""), 1_000_000)


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.html = html
        self.links, self.refresh, self.text = [], [], []
        self.anchor = None
        self.skip = 0
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "template", "noscript"):
            self.skip += 1
        if self.skip:
            return
        if tag == "meta" and (a.get("http-equiv") or "").lower() == "refresh":
            m = re.fullmatch(r"(?i)\s*[01]\s*;\s*url\s*=\s*(.+)", a.get("content") or "")
            if m:
                self.refresh.append(m[1].strip("'\" "))
        if tag == "a":
            self.anchor = None
            if a.get("href") and not any(k in a for k in ("hidden", "download", "data-share")):
                self.anchor = [a["href"], a.get("class") or "", a.get("aria-label") or ""]

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template", "noscript"):
            self.skip = max(0, self.skip-1)
        if tag == "a" and self.anchor and not self.skip:
            self.links.append(tuple(self.anchor))
            self.anchor = None

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)
            if self.anchor:
                self.anchor[2] += data

    def next_link(self, base, event=None):
        if self.refresh:
            return urljoin(base, self.refresh[0]) if len(self.refresh) == 1 else ""
        # Reuse the collector's visible-text, iframe and labelled button rules.
        # A single response form takes precedence over links to generic notices.
        if event and destinations.requires_form(event):
            forms = entry_forms.form_links(self.html, destinations._unwrap)
            if forms:
                return forms.pop() if len(forms) == 1 else ""
        targets = set()
        for href, _, label in self.links:
            if href.startswith("#") or EXCLUDE.search(label):
                continue
            link = urljoin(base, href)
            try:
                p = checked(link)
            except ValueError:
                continue
            if p.hostname in destinations.FORM_DOMAINS:
                # Never recover a hidden, prefilled or editing link via the
                # less specific navigation parser.
                if event and destinations.requires_form(event):
                    continue
                link = entry_forms.canonical_form(link)
                if not link:
                    continue
            if ACTION.search(label) or p.hostname in destinations.FORM_DOMAINS:
                targets.add(link)
        return targets.pop() if len(targets) == 1 else ""


def walk(event, start, reader, *, source_only=False):
    """Stop at an individual form/post before fetching it. Return no hubs or arbitrary articles."""
    seen = set()
    url = start
    redirects_only = True
    for hop in range(MAX_HOPS+1):
        p = checked(url)
        if url in seen:
            break
        seen.add(url)
        if (p.hostname, p.path or "/") in destinations.WRAPPERS:
            url = destinations._unwrap(url)
            continue
        try:
            final = destinations.normalize(url)
        except ValueError:
            final = ""
        if p.hostname in destinations.FORM_DOMAINS:
            final = entry_forms.canonical_form(url)
            if not final:
                break
        if source_only and p.hostname not in destinations.FORM_DOMAINS:
            # Deterministic cloud fallback: no search results or arbitrary
            # links. Only a checked EventHouse control and known short forms.
            if not ((hop == 0 and p.hostname == HOUSE) or entry_forms.SHORT.fullmatch(url)):
                break
        if final and (p.hostname in destinations.FORM_DOMAINS or destinations.post_channel(final)):
            if destinations.compatible(event, final):
                return final, hop, redirects_only
            if not (destinations.requires_form(event) and destinations.post_channel(final) == "블로그"):
                break
        if hop == MAX_HOPS:
            break
        status, location, html = reader.get(url)
        if status in (301, 302, 303, 307, 308) and location:
            url = urljoin(url, location)
            continue
        if status != 200 or source_only:
            break
        page = Page(html)
        redirects_only = False
        link = page.next_link(url, event)
        if link:
            url = link
            continue
        # A host-owned application page can be reviewed but not auto-approved.
        if (final and not page.refresh and destinations.compatible(event, final)
                and re.search(r"<form\b", html, re.I) and ACTION.search(" ".join(page.text))):
            return final, hop, False
        break
    return "", len(seen)-1, False
