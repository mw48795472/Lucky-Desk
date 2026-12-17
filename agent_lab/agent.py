"""Luck Bunny teaching agent. Real data is preview-only. Only a local fake can accept an entry."""
import argparse
from datetime import date, datetime, timedelta, timezone
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
sys.path.insert(0, str(ROOT))
from agent_tools import MATCH_FIELDS, MODEL, clean, decide, naver_items, source_steps, validate

DEMO_ID = "training-01"
DEMO_URL = "https://organizer.invalid/events/training-01"


def fixture():
    event = dict(id=DEMO_ID, host="연습도서관", title="독서 주간 책갈피 추첨", winners=30,
                 end="2099-12-31", platform="웹사이트", steps="간편응모 버튼 한 번으로 참여")
    candidates = [
        dict(host="연습도서관", title="지난해 독서 주간 책갈피 추첨", end="2098-12-31",
             winners=30, platform="웹사이트", url="https://organizer.invalid/old"),
        dict(host="연습도서관", title="독서 주간 책갈피 추첨", end="2099-12-31",
             winners=30, platform="웹사이트", url=DEMO_URL),
    ]
    return event, candidates




def naver_candidates(event):
    """Optional, explicit search. Only a keyword query goes to the fixed Naver host."""
    app_id = os.environ.get("LUCKY_NAVER_ID")
    secret = os.environ.get("LUCKY_NAVER_SECRET")
    if not app_id or not secret:
        raise ValueError("네이버 검색용 LUCKY_NAVER_ID / LUCKY_NAVER_SECRET 설정을 확인하세요.")
    q = clean(event["host"], 60) + " " + clean(event["title"], 70) + " 이벤트"
    items = naver_items(q, app_id, secret, "blog")
    result = []
    for item in items[:5]:
        link = item.get("link", "")
        if not isinstance(link, str) or re.search(r"[\s\\\x00-\x1f]", link):
            continue
        parsed = urlsplit(link)
        if parsed.scheme != "https" or parsed.netloc not in ("blog.naver.com", "m.blog.naver.com"):
            continue
        result.append(dict(title=clean(item.get("title", "")), description=clean(item.get("description", "")),
                           host=clean(item.get("bloggername", "")), platform="네이버 블로그", url=link))
    return result


def read_local():
    """Read only public fields from open FreeTicket records. No SQLite migrations."""
    import collect
    import destinations
    path = ROOT / "runtime" / "desk.sqlite3"
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=4)
    try:
        rows = db.execute("""
            SELECT e.id,e.info,l.url FROM events e LEFT JOIN entry_links l
            ON l.event_id=e.id AND l.deadline=json_extract(e.info,'$.end')
            WHERE e.state='open' AND json_extract(e.info,'$.source')=?
            ORDER BY json_extract(e.info,'$.end'),e.id
        """, (collect.TICKET,)).fetchall()
    finally:
        db.close()
    result = []
    for key, raw, saved in rows:
        event = dict(json.loads(raw), id=key, closed=False)
        if active(event):
            destinations.attach(event, saved)
            result.append(event)
    return result


def active(event):
    now = datetime.now(KST)
    if event.get("until"):
        return datetime.fromisoformat(event["until"]) > now
    return bool(event.get("end")) and date.fromisoformat(event["end"]) >= now.date()


def preview(event, args):
    candidates = []
    direct = event.get("directUrl")
    if not direct and args.naver:
        candidates = naver_candidates(event)
    index, steps = decide(event, candidates, args.model)
    print(f"\n{clean(event['host'])} | {clean(event['title'])} | {event.get('end')}")
    print("원문 절차  ", clean(event.get("steps", "")))
    literal = source_steps(event.get("steps", ""))
    print("원문 단서  ", " → ".join(literal) or "직접 확인 필요")
    if literal != steps:
        print("AI 추정    ", " → ".join(steps))
        print("대조 필요  ", "AI 추정과 원문 단서가 다릅니다. 원문에서 필수·선택 조건을 확인하세요.")
    else:
        print("AI 대조    ", "원문 단서와 일치 · 실제 참여 조건은 직접 확인")
    if direct:
        print("기존 연결  ", direct)
    elif index:
        print("검토 후보  ", candidates[index - 1]["url"])
    else:
        print("주소 미확정", event.get("url", "원문 확인 필요"))
    print("결과       ", "REVIEW · 제출하지 않음")


class PracticeDesk:
    """An in-memory organizer and ledger. There is deliberately no HTTP submit function."""
    def __init__(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.execute("CREATE TABLE jobs (key TEXT PRIMARY KEY, state TEXT, receipt TEXT)")
        self.calls = 0

    def submit(self, event, candidates, index, steps, *, timeout=False):
        expected, _ = fixture()
        if (event != expected or type(index) is not int or not 1 <= index <= len(candidates)
                or steps != ["간편응모"] or steps != source_steps(event["steps"]) or not active(event)):
            return "REVIEW"
        matching = [i for i, row in enumerate(candidates, 1)
                    if all(row.get(k) == event[k] for k in MATCH_FIELDS)]
        if matching != [index] or candidates[index-1].get("url") != DEMO_URL:
            return "REVIEW"
        key = "practice-account/" + DEMO_ID
        claim = self.db.execute("INSERT OR IGNORE INTO jobs VALUES (?, 'SUBMITTING', '')", (key,))
        if not claim.rowcount:
            return "DUPLICATE"
        self.calls += 1
        # Local fake receipt, never a real submission or a Luck Bunny entry record.
        receipt = "" if timeout else "LAB-0001"
        state = "SIMULATED" if receipt == "LAB-0001" else "UNKNOWN"
        self.db.execute("UPDATE jobs SET state=?, receipt=? WHERE key=?", (state, receipt, key))
        return state


def main():
    parser = argparse.ArgumentParser(description="Luck Bunny 실습 · 실제 공지는 읽기 전용")
    parser.add_argument("mode", choices=("demo", "list", "preview", "fresh"))
    parser.add_argument("--host", default="", help="주최사에 포함된 단어")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--limit", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--naver", action="store_true", help="링크 미확정 1건만 네이버 검색 API 사용")
    parser.add_argument("--timeout-demo", action="store_true")
    parser.add_argument("--offline", action="store_true", help="demo 전용 · 모델 없이 고정 예제 응답 사용")
    args = parser.parse_args()
    if args.naver and (args.mode not in ("preview", "fresh") or args.limit != 1 or not args.host.strip()):
        parser.error("네이버 검색은 preview 또는 fresh에서 --host를 지정한 한 건만 지원합니다.")
    if (args.timeout_demo or args.offline) and args.mode != "demo":
        parser.error("--timeout-demo와 --offline은 demo에서만 사용합니다.")
    if args.mode == "demo":
        event, candidates = fixture()
        if args.offline:
            index, steps = validate({"candidate": 2, "steps": ["간편응모"]}, len(candidates))
        else:
            index, steps = decide(event, candidates, args.model)
        print("가상 행사  ", event["title"], "|", "고정 예제" if args.offline else args.model, index, "| 할 일", steps)
        desk = PracticeDesk()
        print("모의 처리  ", desk.submit(event, candidates, index, steps, timeout=args.timeout_demo))
        print("같은 건 재시도", desk.submit(event, candidates, index, steps))
        for state, receipt in desk.db.execute("SELECT state, receipt FROM jobs"):
            print("기록 상태  ", state, "| 모의 접수번호", receipt or "미확인")
        print("모의 호출 수", desk.calls, "| 실제 제출 0")
        desk.db.close()
        return
    if args.mode == "fresh":
        import collect
        events = [e for e in collect.download(collect.TICKET) if active(e)]
        import destinations
        for event in events:
            if event.get("entryUrl"):
                try:
                    event["directUrl"] = destinations.normalize(event["entryUrl"])
                except ValueError:
                    pass
    else:
        events = read_local()
    selected = [e for e in events if args.host.casefold() in e["host"].casefold()]
    print("진행 중인 대상", len(selected), "건")
    if args.mode == "list":
        for event in selected:
            print(event["end"], clean(event["host"]), "|", clean(event["title"]))
    else:
        for event in selected[:args.limit]:
            preview(event, args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, TypeError, KeyError, ImportError, sqlite3.Error,
            http.client.HTTPException, AttributeError) as exc:
        print("처리 중단 · 실제 응모 없음", type(exc).__name__, file=sys.stderr)
        if isinstance(exc, ValueError) and type(exc) is ValueError:
            print(str(exc)[:160], file=sys.stderr)
        sys.exit(1)
