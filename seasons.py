"""Seasonal Instagram hashtags: which ones to query this week.

Each occasion has a peak day and the days around it when its events run.
Lunar holidays come from a table of solar dates (Korea Astronomy and Space
Science Institute calendar); a year missing from the table skips them.
Occasions whose words show up in collected notices rank higher, and a tag
that found nothing in its last full week ranks lower.
"""
from datetime import date, timedelta
import re

# Solar dates of 설날 and 추석. Extend the table before 2034.
SEOLLAL = {2026: "02-17", 2027: "02-07", 2028: "01-27", 2029: "02-13", 2030: "02-03",
           2031: "01-23", 2032: "02-11", 2033: "01-31"}
CHUSEOK = {2026: "09-25", 2027: "09-15", 2028: "10-03", 2029: "09-22", 2030: "09-12",
           2031: "10-01", 2032: "09-19", 2033: "09-08"}

# tag, words notices use for it, peak (month, day) or a lunar table, days before, days after,
# and whether it is a whole season rather than a day.
OCCASIONS = (
    ("새해이벤트", r"새해|신년|해맞이", (1, 1), 12, 14, False),
    ("크리스마스이벤트", r"크리스마스|성탄|christmas|xmas", (12, 25), 24, 0, False),
    ("연말이벤트", r"연말|송년", (12, 31), 21, 0, False),
    ("설날이벤트", r"설날|설\s*명절|설맞이|구정", SEOLLAL, 21, 1, False),
    ("발렌타인이벤트", r"발렌타인|밸런타인|valentine", (2, 14), 13, 0, False),
    ("졸업이벤트", r"졸업", (2, 20), 20, 5, False),
    ("삼일절이벤트", r"삼일절|3[.·]1\s*절", (3, 1), 9, 0, False),
    ("새학기이벤트", r"새학기|개강|입학", (3, 4), 18, 10, False),
    ("화이트데이이벤트", r"화이트\s*데이", (3, 14), 13, 0, False),
    ("벚꽃이벤트", r"벚꽃|꽃놀이", (4, 5), 14, 7, False),
    ("어린이날이벤트", r"어린이날", (5, 5), 14, 0, False),
    ("어버이날이벤트", r"어버이날", (5, 8), 12, 0, False),
    ("가정의달이벤트", r"가정의\s*달", (5, 15), 18, 16, False),
    ("휴가이벤트", r"휴가|바캉스", (8, 1), 21, 14, False),
    ("광복절이벤트", r"광복절|광복\s*\d+\s*주년", (8, 15), 14, 0, False),
    ("추석이벤트", r"추석|한가위", CHUSEOK, 21, 1, False),
    ("한글날이벤트", r"한글날", (10, 9), 10, 0, False),
    ("할로윈이벤트", r"할로윈|핼러윈|halloween", (10, 31), 20, 0, False),
    ("빼빼로데이이벤트", r"빼빼로", (11, 11), 14, 0, False),
    ("수능이벤트", r"수능|수험생", (11, 19), 18, 6, False),
    ("봄이벤트", r"봄맞이|봄\s*이벤트|봄날|spring", (4, 10), 40, 40, True),
    ("여름이벤트", r"여름|썸머|summer", (7, 25), 35, 30, True),
    ("가을이벤트", r"가을|fall", (10, 10), 40, 35, True),
    ("겨울이벤트", r"겨울|윈터|winter", (1, 10), 40, 40, True),
)
# Year-round tags tried when fewer occasions are on.
CANDIDATES = ("기대평이벤트", "응원이벤트", "사진이벤트", "투표이벤트", "릴스이벤트", "행시이벤트")


def peaks(rule, around):
    """Peak days of one occasion in the years around a date."""
    for year in (around.year - 1, around.year, around.year + 1):
        if isinstance(rule, dict):
            if year in rule:
                yield date.fromisoformat(f"{year}-{rule[year]}")
        else:
            yield date(year, *rule)


def active(today):
    """Occasions running today: (tag, words, peak, season)."""
    for tag, words, rule, before, after, season in OCCASIONS:
        for peak in peaks(rule, today):
            if peak - timedelta(days=before) <= today <= peak + timedelta(days=after):
                yield tag, words, peak, season
                break


def hits(words, notices):
    """Open notices that mention the occasion."""
    pattern = re.compile(words, re.I)
    count = 0
    for e in notices:
        if e.get("closed"):
            continue
        text = " ".join(str(e.get(k) or "") for k in ("title", "prize", "steps", "details"))
        count += bool(pattern.search(text))
    return count


def pick(today, notices=(), weak=frozenset(), skip=(), count=5):
    """This week's seasonal tags, best first: dict(tag, peak, hits).

    Nearer peaks rank first; a whole season ranks below a day. Each notice that
    mentions an occasion adds to it. ``weak`` tags found no event last week.
    """
    rows = []
    skip = set(skip)
    for tag, words, peak, season in active(today):
        if tag in skip:
            continue
        found = hits(words, notices)
        score = (8 if season else max(10, 40 - abs((peak - today).days))) + 3 * min(found, 10)
        if tag in weak:
            score -= 25
        rows.append((-score, abs((peak - today).days), tag, dict(tag=tag, peak=peak.isoformat(), hits=found)))
    chosen = [row[-1] for row in sorted(rows)][:count]
    for tag in CANDIDATES:
        if len(chosen) >= count:
            break
        if tag not in skip and tag not in weak:
            chosen.append(dict(tag=tag, peak="", hits=0))
    return chosen


def monday(day):
    return day - timedelta(days=day.weekday())
