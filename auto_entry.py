"""Entry assistant for events the user picks one by one.

Public Google Forms open prefilled so the user checks them and presses submit;
direct submission is an opt-in setting. Public Naver Forms are handed to the
Luck Bunny browser helper (naver_assist), which fills blank text boxes in a new
tab. Choices, consent and submission on Naver stay with the user.
Login, CAPTCHA, several candidate forms, unsupported required questions and
sites that forbid automation are held with a reason. Personal details stay in
runtime/ on this PC and are never written to the event log.
"""
import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener

import entry_forms
import survey

RUNTIME = Path(__file__).resolve().parent / "runtime"
PROFILE = RUNTIME / "entry_profile.json"
LOG = RUNTIME / "auto_entry.jsonl"
FIELDS = {"name": 40, "phone": 20, "email": 120, "birth": 10, "address": 200, "instagram": 40, "nickname": 40}
LABELS = {"name": "이름", "phone": "연락처", "email": "이메일", "birth": "생년월일",
          "address": "주소", "instagram": "인스타그램 아이디", "nickname": "닉네임"}
# Sites whose terms restrict automated use. Their forms are never filled.
BLOCKED = ("suto.co.kr",)
GAP = 20  # seconds between two direct submissions
_lock = threading.Lock()
_last = [float("-inf")]

PROFILE_RULES = (
    ("email", r"이메일|메일주소|e-?mail"),
    ("instagram", r"인스타|instagram|insta"),
    ("nickname", r"닉네임|nickname"),
    ("birth", r"생년월일|생년|생일|birth"),
    ("address", r"배송지|주소|address"),
    ("phone", r"연락처|전화|휴대폰|핸드폰|휴대전화|phone"),
    ("name", r"성함|성명|이름|^name$|수령인"),
)
CONSENT = re.compile(r"동의|consent", re.I)
REFUSE = re.compile(r"미동의|비동의|동의\s*(?:하지|안|않)|거부|disagree", re.I)
CAPTCHA = re.compile(r"recaptcha|captcha|hcaptcha|로봇이 아닙니다", re.I)


class Hold(Exception):
    """A reason the entry was not filled or submitted automatically."""


def _clean(value, size):
    if not isinstance(value, str) or len(value) > size or re.search(r"[\x00-\x08\x0b-\x1f\x7f]", value):
        raise ValueError("입력 항목의 형식이나 길이를 확인하세요.")
    return value.strip()


def load_profile():
    try:
        data = json.loads(PROFILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    profile = {k: data.get(k, "") if isinstance(data.get(k), str) else "" for k in FIELDS}
    profile["autoSubmit"] = data.get("autoSubmit") is True
    return profile


def save_profile(fields):
    profile = {k: _clean(fields.get(k, ""), size) for k, size in FIELDS.items()}
    if profile["phone"] and not re.fullmatch(r"[\d+\- ]{8,20}", profile["phone"]):
        raise ValueError("연락처는 숫자와 - 만 입력하세요.")
    if profile["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", profile["email"]):
        raise ValueError("이메일 형식을 확인하세요.")
    if profile["birth"] and not re.fullmatch(r"\d{4}-?\d{2}-?\d{2}", profile["birth"]):
        raise ValueError("생년월일은 1990-01-31 형식으로 입력하세요.")
    profile["autoSubmit"] = fields.get("autoSubmit") is True
    RUNTIME.mkdir(exist_ok=True)
    PROFILE.write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")
    return profile


def profile_key(title):
    text = re.sub(r"\s+", "", title or "")
    for key, pattern in PROFILE_RULES:
        if re.search(pattern, text, re.I):
            return key
    return ""


def form_url(event):
    """Return the single response form for the event, or explain why not."""
    if event.get("closed"):
        raise Hold("마감된 이벤트입니다.")
    if event.get("state") != "open":
        raise Hold("이미 응모 기록이 있는 이벤트입니다.")
    for value in (event.get("directUrl"), event.get("url")):
        host = (urlsplit(value or "").hostname or "").lower()
        if any(host == b or host.endswith("." + b) for b in BLOCKED):
            raise Hold("이 사이트는 이용규칙상 자동 응모를 하지 않아요. 직접 응모해 주세요.")
    direct = entry_forms.canonical_form(event.get("directUrl") or "")
    if direct:
        return direct
    found = set()
    for text in (event.get("url"), event.get("steps"), event.get("details")):
        for raw in entry_forms.PUBLIC_TEXT.findall(text or ""):
            url = entry_forms.canonical_form(raw.rstrip(".,)]"))
            if url:
                found.add(url)
    if len(found) > 1:
        raise Hold("응모 폼이 여러 개라 고르지 않았어요. 바로가기에 하나를 저장해 주세요.")
    if not found:
        raise Hold("구글폼 응모 주소를 찾지 못했어요. 응모 페이지에서 직접 응모해 주세요.")
    return found.pop()


def _fetch(url, data=None, timeout=10):
    headers = {"User-Agent": "LuckBunny/1.0", "Accept": "text/html"}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = Request(url, data=data, headers=headers)
    with build_opener().open(req, timeout=timeout) as response:
        final = response.geturl()
        body = response.read(3000001)
    if len(body) > 3000000:
        raise Hold("응답이 너무 커서 읽지 못했어요.")
    return final, body.decode("utf-8", "replace")


def parse_google(html):
    """Read entry ids, question kinds and options from a public Google Form."""
    marker = re.search(r"\bFB_PUBLIC_LOAD_DATA_\s*=\s*", html)
    if not marker:
        raise Hold("로그인이 필요하거나 공개되지 않은 폼이에요." if "accounts.google.com" in html
                   else "폼 문항을 읽지 못했어요.")
    root = json.JSONDecoder().raw_decode(html[marker.end():])[0]
    data = root[1]
    settings = data[10] if len(data) > 10 and isinstance(data[10], list) else []
    email = settings[6] if len(settings) > 6 and isinstance(settings[6], int) else 1
    questions, page = [], 0
    for q in data[1] or []:
        code = q[3]
        if code == 8:
            page += 1
            continue
        if code in (6, 11, 12):
            continue
        title = " ".join(str(q[1] or "").split())[:600]
        fields = q[4] if len(q) > 4 and q[4] else []
        if len(fields) != 1 or code not in (0, 1, 2, 3, 4):
            questions.append(dict(id=str(q[0]), entry="", title=title, kind="unsupported",
                                  required=any(len(f) > 2 and f[2] for f in fields), options=[], page=page))
            continue
        row = fields[0]
        options = [str(v[0]) for v in (row[1] or []) if v and v[0]] if code in (2, 3, 4) and len(row) > 1 else []
        kind = "text" if code in (0, 1) else "multi" if code == 4 else "choice"
        if kind != "text" and CONSENT.search(title + " ".join(options)) and any(
                CONSENT.search(o) and not REFUSE.search(o) for o in options):
            kind = "consent"
        questions.append(dict(id=str(q[0]), entry=str(row[0]), title=title, kind=kind,
                              required=bool(len(row) > 2 and row[2]), options=options[:60], page=page))
    fbzx = re.search(r'name="fbzx"\s+value="(-?\d+)"', html)
    return dict(title=str(data[8] or "설문")[:160], questions=questions, pages=page + 1,
                email=email, fbzx=fbzx.group(1) if fbzx else "", captcha=bool(CAPTCHA.search(html)))


def parse_naver(obj):
    """Naver's public form JSON. Only text boxes are filled by the helper."""
    if obj.get("restricted") or (obj.get("options") or {}).get("allowAnonymous") is False:
        raise Hold("로그인이 필요한 네이버폼이에요. 직접 응모해 주세요.")
    if obj.get("status") != "IN_PROGRESS":
        raise Hold("응답을 받고 있지 않은 네이버폼이에요.")
    questions = []
    for page, group in enumerate(obj.get("pages") or [], 1):
        for q in group.get("questions") or []:
            qid, kind = q.get("id"), q.get("type")
            text = kind in ("SHORT_TEXT", "LONG_TEXT") and type(qid) is int and qid > 0
            questions.append(dict(id=str(qid) if text else "", entry="", type=kind if text else "",
                                  title=" ".join(str(q.get("title") or "").split())[:600],
                                  kind="text" if text else "unsupported", page=page, options=[],
                                  required=(q.get("options") or {}).get("required") is True))
    return dict(title=str(obj.get("title") or "네이버폼")[:160], questions=questions)


def plan(event, fetch=None):
    """Describe what will be filled where, without sending anything."""
    url = form_url(event)
    fetch = fetch or _fetch
    if urlsplit(url).hostname == entry_forms.NAVER:
        api = "https://survey-api.naver.com/api/form/surveys/" + url.rsplit("/", 1)[1] + "/access"
        try:
            form = parse_naver(json.loads(fetch(api)[1]))
        except HTTPError as exc:
            raise Hold("로그인이 필요한 네이버폼이에요." if exc.code in (401, 403) else "네이버폼을 열지 못했어요.") from None
        except (URLError, OSError):
            raise Hold("네이버폼을 열지 못했어요. 인터넷 연결을 확인해 주세요.") from None
        except (ValueError, TypeError, AttributeError):
            raise Hold("네이버폼 문항을 읽지 못했어요.") from None
        return _with_profile(event, url, dict(form, email=1, captcha=False), naver=True)
    if urlsplit(url).hostname != entry_forms.GOOGLE:
        raise Hold("구글폼·네이버폼만 자동으로 채워요. 직접 응모해 주세요.")
    try:
        final, html = fetch(url)
    except HTTPError as exc:
        raise Hold("로그인이 필요한 폼이에요." if exc.code in (401, 403) else "폼을 열지 못했어요.") from None
    except (URLError, OSError):
        raise Hold("폼을 열지 못했어요. 인터넷 연결을 확인해 주세요.") from None
    if (urlsplit(final).hostname or "") == "accounts.google.com":
        raise Hold("로그인이 필요한 폼이에요. 직접 응모해 주세요.")
    form = parse_google(html)
    if form["email"] == 2:
        raise Hold("구글 로그인으로 이메일을 확인하는 폼이에요. 직접 응모해 주세요.")
    return _with_profile(event, url, form)


def _with_profile(event, url, form, naver=False):
    profile = load_profile()
    for q in form["questions"]:
        key = profile_key(q["title"]) if q["kind"] == "text" else ""
        q["profile"] = key
        q["value"] = profile.get(key, "") if key else ""
        q["label"] = LABELS.get(key, "")
    return dict(id=event["id"], event=event.get("title", ""), url=url, form=form["title"],
                questions=form["questions"], emailField=form["email"] == 3,
                autoSubmit=profile["autoSubmit"] and not naver, captcha=form["captcha"], naver=naver)


def naver_payload(plan_obj, answers):
    """Rows for the browser helper: reviewed text answers only, at most 12."""
    if not plan_obj.get("naver") or not isinstance(answers, dict):
        raise ValueError("잘못된 요청입니다.")
    rows, seen = [], set()
    for q in plan_obj["questions"]:
        value = answers.get(q["id"])
        if q["kind"] != "text" or not isinstance(value, str) or not value.strip():
            continue
        value = value.strip()
        if len(value) > 1000:
            raise ValueError("답변은 1,000자까지 입력할 수 있어요.")
        if not q["title"] or q["title"] in seen or (q["type"] == "SHORT_TEXT" and re.search(r"[\r\n]", value)):
            continue
        seen.add(q["title"])
        rows.append(dict(question=q["title"], answer=value, page=q["page"], type=q["type"], qid=q["id"]))
    if not rows:
        raise Hold("채울 답변이 없어요. 폼에서 직접 입력해 주세요.")
    return dict(url=plan_obj["url"], rows=rows[:12], personal=True)


def _answers(plan_obj, answers, consent):
    """Validate user answers against the plan and return entry pairs."""
    if not isinstance(answers, dict):
        raise ValueError("답변 형식이 올바르지 않습니다.")
    pairs, missing = [], []
    for q in plan_obj["questions"]:
        value = answers.get(q["id"], "")
        if q["kind"] == "consent":
            # Agree only when the user ticked consent for this form.
            yes = [o for o in q["options"] if CONSENT.search(o) and not REFUSE.search(o)]
            value = yes[0] if consent and yes else ""
        if q["kind"] == "unsupported":
            if q["required"]:
                missing.append(q["title"] or "지원하지 않는 문항")
            continue
        values = value if isinstance(value, list) else [value]
        values = [v.strip() for v in values if isinstance(v, str) and v.strip()]
        if any(len(v) > 1000 for v in values) or (q["kind"] != "multi" and len(values) > 1):
            raise ValueError("답변 길이나 형식을 확인하세요.")
        if q["kind"] in ("choice", "multi", "consent") and any(v not in q["options"] for v in values):
            raise ValueError("선택지에 없는 답변이 있어요: " + q["title"][:40])
        if not values:
            if q["required"]:
                missing.append(q["title"])
            continue
        pairs += [("entry." + q["entry"], v) for v in values]
    return pairs, missing


def prefill(plan_obj, answers, consent=False):
    pairs, missing = _answers(plan_obj, answers, consent)
    return dict(url=plan_obj["url"] + "?" + urlencode([("usp", "pp_url")] + pairs), missing=missing)


def submit(plan_obj, answers, consent=False, email="", fetch=None, sleep=time.sleep):
    """Post the answers directly. Only used when the user turned it on."""
    if not load_profile()["autoSubmit"]:
        raise Hold("설정에서 '바로 제출'을 켠 경우에만 자동 제출해요.")
    if plan_obj.get("captcha"):
        raise Hold("사람 확인(CAPTCHA)이 있는 폼이라 직접 제출해 주세요.")
    if not re.fullmatch(r"https://docs\.google\.com/forms/d/e/[\w-]+/viewform", plan_obj["url"]):
        raise Hold("이 형식의 구글폼 주소는 직접 제출만 지원해요.")
    fetch = fetch or _fetch
    pairs, missing = _answers(plan_obj, answers, consent)
    if missing:
        raise Hold("필수 문항이 비어 있어요: " + ", ".join(m[:30] for m in missing[:3]))
    if plan_obj.get("emailField"):
        if not email:
            raise Hold("이메일을 수집하는 폼이에요. 내 정보에 이메일을 입력해 주세요.")
        pairs.append(("emailAddress", email))
    pages = max([q["page"] for q in plan_obj["questions"]] + [0])
    pairs.append(("pageHistory", ",".join(str(i) for i in range(pages + 1))))
    with _lock:
        wait = GAP - (time.monotonic() - _last[0])
        if wait > 0:
            sleep(wait)
        try:
            _, html = fetch(plan_obj["url"].rsplit("/", 1)[0] + "/formResponse", urlencode(pairs).encode())
        except HTTPError as exc:
            raise Hold(f"폼이 제출을 받지 않았어요({exc.code}). 직접 확인해 주세요.") from None
        except (URLError, OSError):
            raise Hold("제출 중 연결이 끊겼어요. 폼에서 응답 여부를 확인해 주세요.") from None
        finally:
            _last[0] = time.monotonic()
    if CAPTCHA.search(html) or "FB_PUBLIC_LOAD_DATA_" in html:
        raise Hold("제출이 완료되지 않았어요. 폼을 열어 직접 확인해 주세요.")
    return True


def record(event_id, title, url, mode, result, reason=""):
    """Append one outcome. Never store answers or personal details."""
    RUNTIME.mkdir(exist_ok=True)
    row = dict(at=datetime.now().isoformat(timespec="seconds"), id=event_id, title=title[:160],
               url=url, mode=mode, result=result, reason=reason[:200])
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def history(limit=50):
    try:
        lines = LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows = []
    for line in reversed(lines[-limit:]):
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def handle(db, body):
    """Server entry point. Actions: profile, saveProfile, plan, prefill, naver, submit, done, history."""
    action = body.get("action")
    if action == "profile":
        return load_profile()
    if action == "saveProfile":
        return save_profile(body.get("profile") or {})
    if action == "history":
        return dict(rows=history())
    event = next((e for e in db.events() if e["id"] == body.get("id")), None)
    if event is None:
        raise ValueError("이벤트를 찾지 못했습니다.")
    title = event.get("title", "")
    try:
        if action == "plan":
            return plan(event)
        if action == "done":
            db.mark(dict(id=event["id"], state="entered"))
            record(event["id"], title, body.get("url", "")[:300], "confirm", "submitted", "사용자가 직접 제출")
            return dict(ok=True)
        current = plan(event)
        consent = body.get("consent") is True
        if action == "naver":
            result = naver_payload(current, body.get("answers"))
            record(event["id"], title, current["url"], "confirm", "opened", "네이버폼 도우미")
            return result
        if current.get("naver"):
            raise Hold("네이버폼은 도우미로 채운 뒤 직접 제출해 주세요.")
        if action == "prefill":
            result = prefill(current, body.get("answers"), consent)
            record(event["id"], title, current["url"], "confirm", "opened",
                   "필수 미입력 " + str(len(result["missing"])) if result["missing"] else "")
            return result
        if action == "submit":
            submit(current, body.get("answers"), consent, load_profile()["email"])
            db.mark(dict(id=event["id"], state="entered"))
            record(event["id"], title, current["url"], "auto", "submitted")
            return dict(ok=True)
    except Hold as exc:
        record(event["id"], title, event.get("directUrl") or event.get("url", ""), action, "held", str(exc))
        raise
    raise ValueError("잘못된 요청입니다.")
