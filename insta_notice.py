"""Read an SNS event's conditions from its caption.

Rules read the closing and announcement dates, the number of winners, the
prize and what to do. When the rules find no closing date, the PC's own Ollama
model may read the caption, and an answer is kept only where the caption itself
shows it. Only these fields are stored, never the caption.
"""
from datetime import date, timedelta
from hashlib import sha256
import json
import re

from collect import classify, near_date

EVENT = re.compile(r"이벤트|경품|응모|추첨|증정|당첨|giveaway", re.I)
DRAW = re.compile(r"추첨|당첨|응모|giveaway", re.I)
SALE = re.compile(r"공구|공동\s*구매|구매\s*링크|할인\s*코드|최저가|특가|주문\s*(?:하기|링크|마감)|판매\s*(?:시작|오픈)")
AD = re.compile(r"#광고(?![가-힣])|#ad\b|#sponsored|유료\s*광고|광고\s*포함", re.I)
# A post that names winners or says the event is over.
OVER = re.compile(r"당첨(?:을|되신|된)?\s*(?:분|분들|여러분|것을)?[^\n]{0,8}축하|당첨자\s*(?:명단|를\s*발표합니다|발표합니다)"
                  r"|(?:이벤트|응모)(?:가|는|이)?\s*(?:종료|마감)\s*(?:되었|됐|했)|종료된\s*이벤트|마감되었습니다|종료되었습니다")
# "당첨자 발표" heads a winners post unless a date or a later notice follows.
HEADING = re.compile(r"당첨자\s*발표(?![^\n]{0,15}(?:\d|DM|디엠|개별|추후|예정|공지|댓글|게시물|스토리|프로필|연락))")
DATE = re.compile(r"(?<![\d.])(?:(20\d\d)\s*[.년/-]\s*)?(\d{1,2})\s*[.월/-]\s*(\d{1,2})(?![\d,])"
                  r"(?!\s*(?:만|천|원|%|kg|g\b|ml|개|명|등|위|배|주))\s*일?")
UNTIL = re.compile(r"기간|마감|까지|~|∼|～|부터|일정|until|d-?day", re.I)
ANNOUNCE = re.compile(r"발표|당첨자\s*(?:안내|공지|선정)")
WHO = re.compile(r"추첨|당첨|증정|선정|드립니다|드려요|드릴게요|\d\s*등|경품|선물|선착순")
COUNT = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{1,6})\s*명")
PRIZE = re.compile(r"(?:경품|선물|상품|혜택|리워드)\s*(?:은|는)?\s*[:：\]】\-–]\s*([^\n]{2,60})|🎁\s*([^\n]{2,60})")
ACTIONS = (
    ("팔로우", r"팔로우|팔로잉|follow"),
    ("좋아요", r"좋아요|하트\s*(?:를\s*)?(?:눌|꾹|클릭)"),
    ("댓글", r"댓글|comment"),
    ("친구 태그", r"(?:친구|지인)[^\n]{0,8}(?:태그|소환)|태그\s*(?:해|하고|후)"),
    ("리그램", r"리그램|리포스트|regram|repost"),
    ("스토리 공유", r"스토리[^\n]{0,6}(?:공유|업로드|게시|올려)"),
    ("게시물 저장", r"게시물\s*저장|저장\s*(?:하고|후|해\s*주)"),
    ("설문", r"설문|구글\s*폼|네이버\s*폼|폼\s*작성"),
)
POST = re.compile(r"instagram\.com/(?:[A-Za-z0-9_.]{1,30}/)?(?:p|reels?|tv)/([A-Za-z0-9_-]{5,})", re.I)
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]")
MODEL_FIELDS = ("end", "announcement", "winners", "prize")


def digest(caption):
    """A short fingerprint, so an unchanged caption is not read again."""
    return sha256((caption or "").encode()).hexdigest()[:16]


def post_key(url):
    """The Instagram post code in a link, or ''."""
    m = POST.search(url or "") if isinstance(url, str) else None
    return m[1] if m else ""


def post_keys(event):
    """Instagram posts an event points at: its own link and the organizer's post."""
    links = [event.get("url"), event.get("directUrl")]
    links += [pair[1] for pair in event.get("relatedLinks") or [] if isinstance(pair, (list, tuple)) and len(pair) > 1]
    return {key for key in map(post_key, links) if key}


def closed(text):
    return bool(OVER.search(text) or HEADING.search(text))


def sale(text):
    """A group buy or an advertisement with no draw."""
    return bool(SALE.search(text) or AD.search(text)) and not DRAW.search(text)


def _dates(text, base):
    return [d for d in (near_date(m[0], base) for m in DATE.finditer(text)) if d]


def _when(lines, posted):
    end = announcement = ""
    for line in lines:
        split = ANNOUNCE.search(line)
        before, after = (line[:split.start()], line[split.start():]) if split else (line, "")
        found = _dates(before, posted)
        # A keyword line, or a bare range such as "12/1 - 12/15".
        if not end and found and (UNTIL.search(before) or len(found) > 1):
            end = found[-1]
        if after and not announcement:
            found = _dates(after, posted)
            announcement = found[0] if found else ""
    low, high = (posted - timedelta(days=3)).isoformat(), (posted + timedelta(days=180)).isoformat()
    end = end if low <= end <= high else ""
    if announcement and not (low <= announcement <= high and (not end or announcement >= end)):
        announcement = ""
    return end, announcement


def _winners(lines):
    found = []
    for line in lines:
        if not WHO.search(line):
            continue
        for m in COUNT.finditer(line):
            # "친구 2명 태그" asks for friends; it is not the number of winners.
            if (re.search(r"(?:친구|지인|팔로워|가족)\s*\S{0,3}\s*$", line[:m.start()])
                    or re.match(r"\s*(?:을|를)?\s*(?:태그|소환|언급|초대)", line[m.end():])):
                continue
            n = int(m[1].replace(",", ""))
            if 0 < n <= 100000:
                found.append((line, n))
    ranks = [n for line, n in found if re.search(r"\d\s*등", line)]
    if ranks:
        return sum(ranks)
    total = next((n for line, n in found if re.search(r"총\s*" + str(n), line.replace(",", ""))), 0)
    return total or (found[0][1] if found else 0)


def _clean(text):
    return " ".join(EMOJI.sub(" ", text).split()).strip(" -–:·|")


def _prize(text):
    for m in PRIZE.finditer(text):
        value = re.sub(r"^(?:경품|선물|상품|혜택|리워드)\s*(?:은|는)?\s*[:：\]】\-–]?\s*", "", _clean(m[1] or m[2]))
        if value and not re.search(r"발표|기간|마감|방법|참여|응모", value):
            return value[:40].rstrip()
    return ""


def _actions(text):
    actions = [name for name, words in ACTIONS if re.search(words, text, re.I)]
    friends = re.search(r"(?:친구|지인)\s*(\d)\s*명", text)
    if friends and "친구 태그" in actions:
        actions[actions.index("친구 태그")] = f"친구 태그 {friends[1]}명"
    return actions


def _method(text, actions):
    if "설문" in actions:
        return "설문"
    if re.search(r"퀴즈|정답", text):
        return "퀴즈"
    if "댓글" in actions:
        return "댓글"
    if re.search(r"인증|구매\s*후|리뷰", text):
        return "인증"
    if {"팔로우", "좋아요"} & set(actions):
        return "팔로우"
    return classify("", text)


def read(caption, posted):
    """('event', fields) for an open event, else ('none' | 'closed' | 'sale', {})."""
    text = caption or ""
    if not EVENT.search(text):
        return "none", {}
    if closed(text):
        return "closed", {}
    if sale(text):
        return "sale", {}
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    end, announcement = _when(lines, posted)
    actions = _actions(text)
    return "event", dict(end=end, announcement=announcement, winners=_winners(lines), prize=_prize(text),
                         actions=actions, method=_method(text, actions), filled="")


def steps(fields):
    actions = fields.get("actions") or []
    lines = ["참여 방법: " + " · ".join(actions)] if actions else []
    if fields.get("filled"):
        lines.append("마감일 등은 이 PC의 AI가 본문에서 읽었어요.")
    lines.append("원문에서 응모 기간과 참여 조건을 확인하세요.")
    return "\n".join(lines)


def _shown(day, caption):
    """The caption writes this month and day, so the model did not invent it."""
    d = date.fromisoformat(day)
    return bool(re.search(rf"(?<!\d)0?{d.month}\s*[.월/-]\s*0?{d.day}(?!\d)", caption))


def checked(reply, caption, posted):
    """Keep only model answers the caption shows."""
    out = {}
    low, high = posted - timedelta(days=3), posted + timedelta(days=180)
    for key in ("end", "announcement"):
        value = reply.get(key)
        try:
            day = date.fromisoformat(value) if isinstance(value, str) and value else None
        except ValueError:
            day = None
        if day and low <= day <= high and _shown(value, caption):
            out[key] = value
    if out.get("announcement") and out.get("end") and out["announcement"] < out["end"]:
        del out["announcement"]
    winners = reply.get("winners")
    if type(winners) is int and 0 < winners <= 100000 and re.search(rf"(?<!\d){winners:,}\s*명|(?<!\d){winners}\s*명", caption):
        out["winners"] = winners
    prize = reply.get("prize")
    if isinstance(prize, str) and 2 <= len(prize.strip()) <= 40 and \
            re.sub(r"\s", "", prize) in re.sub(r"\s", "", caption):
        out["prize"] = prize.strip()
    return out


PROMPT = ("인스타그램 이벤트 게시글에서 응모 마감일(end), 당첨자 발표일(announcement), 당첨 인원 합계(winners), "
          "경품(prize)을 JSON으로 뽑으세요. 날짜는 YYYY-MM-DD로 쓰고 연도는 게시일을 기준으로 정하세요. "
          "본문에 없는 값은 빈 문자열이나 0으로 두고 추측하지 마세요.")
SCHEMA = {"type": "object", "required": list(MODEL_FIELDS), "properties": {
    "end": {"type": "string"}, "announcement": {"type": "string"},
    "winners": {"type": "integer"}, "prize": {"type": "string"}}}


class Asker:
    """Ask the PC's Ollama model about a few captions per collection run."""

    def __init__(self, limit=2, timeout=45, chat=None, ready=None):
        self.left, self.timeout = limit, timeout
        self._chat, self._ready = chat, ready

    def __call__(self, caption, posted):
        if self.left <= 0:
            return {}
        import llm
        if self._ready is None:
            self._ready = llm.installed(llm.MODEL)
        if not self._ready:
            return {}
        self.left -= 1
        body = dict(model=llm.MODEL, stream=False, think=False, format=SCHEMA, keep_alive="2m",
                    options=dict(temperature=0, seed=42, num_ctx=2048, num_predict=120),
                    messages=[{"role": "system", "content": PROMPT},
                              {"role": "user", "content": f"게시일: {posted.isoformat()}\n본문:\n{caption[:1500]}"}])
        try:
            reply = json.loads((self._chat or llm.chat)(body, self.timeout, local=True)["message"]["content"])
        except (*llm.ERRORS, json.JSONDecodeError):
            return {}
        return checked(reply, caption, posted) if isinstance(reply, dict) else {}


def fill(fields, caption, posted, ask):
    """Add what the model found where the rules found nothing."""
    if not ask or fields.get("end"):
        return fields
    found = {k: v for k, v in ask(caption, posted).items() if not fields.get(k)}
    return {**fields, **found, "filled": "AI" if found else fields.get("filled", "")}
