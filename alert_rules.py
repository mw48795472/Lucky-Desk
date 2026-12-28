"""When and what the owner's KakaoTalk alerts send, and settings changed by a sentence.

Pure rules without network, keys or storage. The web app's Kakao module uses them,
and the phone and web screens show the same descriptions. A sentence only ever
produces a proposal: nothing changes until the person confirms it.
"""
from datetime import datetime, timedelta
import re

LABELS = {"new": "신규 이벤트", "watch": "관심 키워드", "tomorrow": "내일 마감할 미응모", "deadline": "오늘 마감할 미응모",
          "result": "오늘 발표", "check": "결과 확인할 응모"}
OPTIONS = tuple(LABELS)
HOURLY = list(range(9, 22))     # collection runs every hour at five past
PLANS = {1: [9], 2: [9, 18], 3: [9, 13, 19]}
CHECK_DAYS = 30                 # an announcement older than this is no longer reminded
LATE = 2                        # hours a missed run may be made up for, in the daytime only


def hours_of(c):
    value = c.get("hours")
    return value if valid_hours(value) else HOURLY


def valid_hours(value):
    return (isinstance(value, list) and 0 < len(value) <= 24 and len(set(map(str, value))) == len(value)
            and all(type(h) is int and 0 <= h <= 23 for h in value))


def view(c):
    """The settings every screen shows."""
    return dict(hours=hours_of(c), weekend=c.get("weekend") is not False)


def chosen(fields):
    """Validated schedule fields of a request. Fields left out stay as they are."""
    found = {}
    if "hours" in fields:
        if not valid_hours(fields["hours"]):
            raise ValueError("알림 시각을 한 개 이상 선택하세요.")
        found["hours"] = sorted(fields["hours"])
    if "weekend" in fields:
        if type(fields["weekend"]) is not bool:
            raise ValueError("주말 알림 설정을 확인하세요.")
        found["weekend"] = fields["weekend"]
    return found


def due(c, at):
    """Is this hourly run one the person asked for, and not handled yet?"""
    if not view(c)["weekend"] and at.weekday() >= 5:
        return False
    past = [h for h in hours_of(c) if h <= at.hour]
    if not past:
        return False
    late = at.hour - max(past)
    if late and (late > LATE or not 9 <= at.hour <= 20):
        return False
    return (c.get("slot") or "") < f"{at:%Y-%m-%d}T{max(past):02}"


def digest(c, rows, at):
    """Counts only. Titles, memos and personal links never leave the app."""
    day, choices = at.date().isoformat(), c["choices"]
    tomorrow = (at.date() + timedelta(days=1)).isoformat()
    oldest = (at.date() - timedelta(days=CHECK_DAYS)).isoformat()
    todo = [r for r in rows if r["state"] == "open" and (not r["end"] or r["end"] >= day)
            and (not r["until"] or datetime.fromisoformat(r["until"]) > at)]
    fresh = [r for r in todo if r["seq"] > c["cursor"]]
    counts = [("new", "새 이벤트 {}건", len(fresh)),
              ("watch", "관심 키워드 일치 {}건", sum(bool(r["watch"]) for r in fresh))]
    if c.get("day") != day:
        entered = [r["announcement"] or "" for r in rows if r["state"] == "entered"]
        counts += [("deadline", "오늘 마감 · 미응모 {}건", sum(r["end"] == day for r in todo)),
                   ("tomorrow", "내일 마감 · 미응모 {}건", sum(r["end"] == tomorrow for r in todo)),
                   ("result", "오늘 발표 예정 {}건", entered.count(day)),
                   ("check", "발표 지남 · 결과 확인 {}건", sum(oldest <= a < day for a in entered))]
    parts = [text.format(n) for name, text, n in counts if name in choices and n]
    return "\n".join(["🍀 Lucky Desk", *parts]) if parts else ""


# --- a sentence instead of a form -------------------------------------------------

OFF = re.compile(r"꺼|끄|끌|빼|제외|그만|중지|멈|말고|안\s*(?:받|보내|와)|필요\s*없|지\s*(?:마|말)|싫")
ON = re.compile(r"켜|추가|받|보내|알려|다시|시작|포함|바꿔|변경|설정해")
KINDS = (("tomorrow", r"내일\s*마감|하루\s*전|전날"), ("deadline", r"(?:오늘\s*)?마감|당일"), ("check", r"결과|미확인"),
         ("result", r"발표"), ("watch", r"관심|키워드"), ("new", r"새로?운?\s*이벤트|신규|새\s*(?:공지|소식)"))
TIME = re.compile(r"(오전|오후|아침|점심|낮|저녁|밤|새벽)?\s*(\d{1,2})\s*시(?!간)")
RANGE = re.compile(r"(오전|오후|아침|점심|낮|저녁|밤|새벽)?\s*(\d{1,2})\s*시?\s*(?:부터|에서|~|-)\s*"
                   r"(오전|오후|아침|점심|낮|저녁|밤|새벽)?\s*(\d{1,2})\s*시(?!간)")
TIMES = {"한": 1, "1": 1, "두": 2, "2": 2, "세": 3, "3": 3}


def is_alert(text):
    """A settings sentence, not a search for events. "알림톡" is the name of a product."""
    text = str(text)
    return bool(re.search(r"알림(?!\s*톡|장)|알람|카톡\s*(?:으로)?\s*(?:보내|받)", text) and (
        OFF.search(text) or ON.search(text) or TIME.search(text)
        or re.search(r"설정|상태|테스트|매시간|주말|평일|하루|언제|몇\s*시|아침|점심|저녁|번만|만\s*$|도움말", text)))


def clock(mark, hour, before=""):
    """A spoken hour as 0-23. Without a mark, one to six means the afternoon."""
    hour, mark = int(hour), mark or before
    if hour > 23 or hour == 0:
        return 0 if hour in (0, 24) else None
    if hour > 12:
        return hour
    if mark in ("오후", "저녁", "점심", "낮"):
        return hour if hour == 12 or (mark in ("점심", "낮") and hour >= 10) else hour + 12
    if mark == "밤":
        return 0 if hour == 12 else hour + 12 if hour >= 6 else hour
    if mark in ("오전", "아침", "새벽"):
        return 0 if hour == 12 else hour
    return hour + 12 if hour <= 6 else hour


def spoken(text):
    found, mark = [], ""
    for match in TIME.finditer(text):
        mark = match[1] or mark
        hour = clock(match[1], match[2], mark)
        if hour is not None and hour not in found:
            found.append(hour)
    return found


def new_hours(text, hours):
    """The schedule a sentence asks for, or None when it names no time."""
    off = bool(OFF.search(text))
    if limit := re.search(TIME.pattern + r"\s*(이후|넘|부터|이전|전)", text):
        hour = clock(limit[1], limit[2])
        if off and hour is not None:
            early = limit[3] in ("이전", "전")
            return [h for h in hours if (h >= hour if early else h < hour)]
    if span := RANGE.search(text):
        first, last = clock(span[1], span[2]), clock(span[3], span[4], span[1] or "")
        # "9시부터 6시까지" ends in the evening.
        if first is not None and last is not None:
            if last < first and last + 12 <= 23:
                last += 12
            wanted = [h for h in range(24) if (first <= h <= last if first <= last else h >= first or h <= last)]
            return [h for h in hours if h not in wanted] if off else wanted
    named = spoken(text)
    if named:
        if off:
            return [h for h in hours if h not in named]
        if re.search(r"시\s*에?\s*도|추가", text):
            return sorted({*hours, *named})
        return sorted(named)
    if off and re.search(r"밤|야간|새벽", text):
        return [h for h in hours if 8 <= h <= 20]
    if re.search(r"매\s*시간|한\s*시간\s*(?:마다|에)|시간마다", text):
        return [h for h in hours if h not in HOURLY] if off else HOURLY
    if times := re.search(r"하루\s*(?:에\s*)?([한두세123])\s*번", text):
        return PLANS[TIMES[times[1]]]
    if off:
        return None
    parts = [hour for word, hour in (("아침", 9), ("점심", 12), ("저녁", 19)) if word in text]
    return parts or None


def kinds_in(text):
    """Alert kinds named in a sentence. "내일 마감" is not also today's deadline."""
    found = []
    for name, words in KINDS:
        if re.search(words, text):
            found.append(name)
            text = re.sub(words, " ", text)
    return found


def new_choices(text, choices):
    """Kinds after the sentence, or None when it names none."""
    changed, result = False, list(choices)
    # "신규는 끄고 마감은 켜줘" holds two requests.
    for clause in re.split(r"[,.]|그리고|(?<=[끄빼켜하받])고\s", text):
        named = kinds_in(clause)
        if not named:
            continue
        changed = True
        if re.search(r"빼고\s*(?:다|전부|모두)|말고\s*(?:다|전부|모두)", text) and not OFF.search(clause):
            continue
        if OFF.search(clause) or re.search(r"[끄빼]$", clause.strip()):
            result = [c for c in result if c not in named]
        elif re.search(r"(?:알림|마감|발표|결과|관심|키워드|신규|이벤트|공지|소식)\s*만", clause):
            result = named
        else:
            result = [c for c in OPTIONS if c in result or c in named]
    return result if changed else None


def understand(text, c, connected=True):
    """What a sentence asks for. Returns dict(kind, reply, change) and changes nothing.

    kind is "status", "test", "pause", "resume", "options" or "unknown".
    """
    text = " ".join(str(text).split())[:300]
    now = dict(view(c), choices=[k for k in c.get("choices", OPTIONS) if k in OPTIONS])
    if not connected:
        return dict(kind="unknown", reply="먼저 웹의 카카오톡 알림 설정에서 카카오 계정을 연결해 주세요.", change={})
    if "테스트" in text:
        return dict(kind="test", reply="테스트 메시지 1건을 카카오톡으로 보낼까요?", change={})
    change = {}
    hours = new_hours(text, now["hours"])
    if hours is not None:
        change["hours"] = hours
    if "평일만" in text.replace(" ", "") or "주말" in text and OFF.search(text):
        change["weekend"] = False
    elif "주말" in text and re.search(r"주말\s*(?:에)?\s*도|포함|켜|받", text):
        change["weekend"] = True
    # A weekend or night request must not also switch a named kind off.
    kinds = new_choices(text, now["choices"])
    if kinds is not None and re.search(r"주말|평일", text) and "weekend" not in change:
        return dict(kind="unknown", reply="요일마다 다른 알림을 받는 설정은 아직 없어요. 주말 알림 전체를 켜고 끌 수는 있어요.",
                    change={})
    if kinds is not None and not (OFF.search(text) and change and set(kinds) < set(now["choices"])):
        change["choices"] = kinds
    if change.get("hours") == [] or change.get("choices") == []:
        return dict(kind="pause", reply="그러면 보낼 알림이 남지 않아요. 자동 알림을 모두 끌까요?", change={})
    change = {k: v for k, v in change.items() if v != now[k]}
    if change:
        note = "\n시각은 모든 알림에 함께 적용돼요." if "hours" in change and kinds is not None else ""
        off = "" if c.get("enabled") else "\n지금은 꺼져 있어요. 적용하면 함께 켜져요."
        return dict(kind="options", reply="이렇게 바꿀까요?\n" + describe({**now, **change}) + note + off, change=change)
    if hours is None and kinds is None and "주말" not in text and "평일" not in text:
        if OFF.search(text):
            return dict(kind="pause", reply="자동 알림을 모두 끌까요? 설정은 그대로 남아요.", change={})
        if re.search(r"켜|다시|시작", text) and not c.get("enabled"):
            return dict(kind="resume", reply="자동 알림을 켤까요?\n" + describe(now), change={})
        if not re.search(r"설정|상태|언제|몇\s*시|켜|뭐|무엇", text):
            return dict(kind="unknown", reply="잘 이해하지 못했어요. “아침 9시와 저녁 6시에만 알림 보내줘”, “주말 알림 꺼줘”, "
                                              "“신규 알림 꺼줘”처럼 적어 주세요.", change={})
    state = "켜져 있어요" if c.get("enabled") else "꺼져 있어요"
    asked = hours is not None or kinds is not None or "주말" in text or "평일" in text
    start = "이미 그렇게 설정돼 있어요. " if asked else ""
    return dict(kind="status", reply=f"{start}지금 자동 알림은 {state}.\n" + describe(now), change={})


def say_hour(hour):
    if hour in (0, 12):
        return "자정" if hour == 0 else "낮 12시"
    return f"오전 {hour}시" if hour < 12 else f"오후 {hour - 12}시"


def say_hours(hours):
    hours = sorted(hours)
    if len(hours) == 24:
        return "하루 종일 매시간"
    if len(hours) > 2 and hours == list(range(hours[0], hours[-1] + 1)):
        return f"{say_hour(hours[0])}~{say_hour(hours[-1])} 매시간"
    return ", ".join(map(say_hour, hours))


def describe(settings):
    kinds = ", ".join(LABELS[c] for c in OPTIONS if c in settings["choices"])
    return f"· 받을 알림: {kinds}\n· 시각: {say_hours(settings['hours'])}\n· 주말: {'받기' if settings['weekend'] else '받지 않기'}"
