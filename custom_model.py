"""Make a Luck Bunny model on this PC that sorts a notice's participation steps.

Ollama runs models but does not train them. This makes a new local model from
qwen3:4b with worked examples whose answers were checked, then measures it
against qwen3:4b and the plain rules on other checked notices. Notices, answers
and models stay on this PC; only public notice fields are used.

  python -X utf8 custom_model.py            step by step (BUILD_MODEL.cmd)
  python -X utf8 custom_model.py review     runtime/model/review.csv for checking answers
  python -X utf8 custom_model.py build      make luckbunny-steps from checked answers
  python -X utf8 custom_model.py compare    measure the rules, qwen3:4b and luckbunny-steps
  python -X utf8 custom_model.py use NAME   let the AI agent use NAME, or "base" for qwen3:4b
"""
import argparse
import csv
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

import agent_tools as ai
import llm

ROOT = Path(__file__).resolve().parent
DB = ROOT / "runtime" / "desk.sqlite3"
WORK = ROOT / "runtime" / "model"
NAME = "luckbunny-steps"
EXAMPLES = 6
BUDGET = 2000  # Characters of worked examples, inside agent_tools.EXAMPLE_CONTEXT tokens.
REVIEW_ROWS = 40
MIN_CHECKED = 10  # Fewer checked answers than this cannot say which model is better.
COMPARE_LIMIT = 30
COLUMNS = ("번호", "주최사", "제목", "참여 방법", "규칙 단서", "AI 결과", "정답", "확인")
FIELDS = ("host", "title", "winners", "end", "platform", "steps", "description")
ERRORS = (OSError, ValueError, KeyError, TypeError, http.client.HTTPException, sqlite3.Error)


def paths(work=None):
    work = Path(work or WORK)
    return dict(review=work / "review.csv", checked=work / "checked.jsonl", examples=work / "examples.json",
                modelfile=work / "Modelfile", report=work / "report.md")


def order(key):
    return sha256(str(key).encode()).hexdigest()


def notices(db=DB):
    """Public fields and the saved analysis of every notice with steps. Read-only, no migrations."""
    conn = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=4)
    try:
        rows = conn.execute("""
            SELECT e.id, e.info, a.payload FROM events e LEFT JOIN agent_results a ON a.event_id=e.id
            ORDER BY e.rowid DESC""").fetchall()
    finally:
        conn.close()
    result = []
    for key, info, payload in rows:
        try:
            info = json.loads(info)
            found = json.loads(payload) if payload else {}
        except ValueError:
            continue
        # evidence() keeps public fields only and removes links, e-mail and phone numbers.
        event = ai.evidence({k: info[k] for k in FIELDS if isinstance(info.get(k), (str, int))})
        if not event.get("steps"):
            continue
        labels = found.get("labels") if isinstance(found, dict) else None
        result.append(dict(id=key, event=event, status=found.get("status", "") if isinstance(found, dict) else "",
                           labels=labels if isinstance(labels, list) else []))
    return result


def read_checked(path):
    items = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    item = json.loads(line)
                    items[item["id"]] = item
    except FileNotFoundError:
        pass
    return items


def write_checked(path, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    with open(temp, "w", encoding="utf-8") as f:
        for item in items.values():
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    os.replace(temp, path)


def silver(found):
    """Saved analyses where qwen3:4b agreed with the rules. Not checked by a person."""
    return [dict(id=n["id"], event=n["event"], labels=n["labels"], source="agreed") for n in found
            if n["status"] == "matched" and n["labels"]]


def review_rows(found, checked, count=REVIEW_ROWS):
    """Notices worth checking first: the AI and the rules disagree, the rules found nothing, then others."""
    def rank(n):
        cues = ai.source_steps(n["event"]["steps"])
        return (0 if n["status"] == "review" and n["labels"] else 1 if not cues else 2, order(n["id"]))
    rows = []
    for n in sorted((n for n in found if n["id"] not in checked), key=rank)[:count]:
        cues = ai.source_steps(n["event"]["steps"])
        rows.append({"번호": n["id"], "주최사": n["event"].get("host", ""), "제목": n["event"].get("title", ""),
                     "참여 방법": n["event"]["steps"], "규칙 단서": " → ".join(cues),
                     "AI 결과": " → ".join(n["labels"]), "정답": " → ".join(cues or n["labels"]), "확인": ""})
    return rows


def write_review(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Excel opens a UTF-8 file with a BOM as Korean text.
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def parse_labels(text):
    labels = [part.strip() for part in re.split(r"→|->|>|,|/|·|\n", text) if part.strip()]
    wrong = [label for label in labels if label not in ai.STEPS]
    if wrong or not labels:
        raise ValueError(f"'{', '.join(wrong) or '빈칸'}'은 쓸 수 없어요. 쓸 수 있는 값: {', '.join(ai.STEPS)}")
    return list(dict.fromkeys(labels))


def read_review(path):
    for encoding in ("utf-8-sig", "cp949"):  # Excel may save in the Windows Korean encoding.
        try:
            with open(path, encoding=encoding, newline="") as f:
                return list(csv.DictReader(f))
        except UnicodeDecodeError:
            continue
    raise ValueError("review.csv를 읽지 못했어요. 엑셀에서 'CSV UTF-8'로 저장하세요.")


def import_review(work=None, db=DB, found=None):
    """Add the rows marked in 확인 to checked.jsonl. Returns (added, problems)."""
    p = paths(work)
    if not p["review"].exists():
        return 0, []
    by_id = {n["id"]: n for n in (found if found is not None else notices(db))}
    checked, added, problems = read_checked(p["checked"]), 0, []
    for line, row in enumerate(read_review(p["review"]), 2):
        if not (row.get("확인") or "").strip():
            continue
        try:
            labels = parse_labels(row.get("정답") or "")
        except ValueError as exc:
            problems.append(f"{line}번째 줄: {exc}")
            continue
        key = (row.get("번호") or "").strip()
        event = by_id[key]["event"] if key in by_id else ai.evidence(
            {"host": row.get("주최사", ""), "title": row.get("제목", ""), "steps": row.get("참여 방법", "")})
        if not key or not event.get("steps"):
            problems.append(f"{line}번째 줄: 번호나 참여 방법이 비어 있어요.")
            continue
        checked[key] = dict(id=key, event=event, labels=labels, source="checked")
        added += 1
    if added:
        write_checked(p["checked"], checked)
    return added, problems


def unconfirmed(work=None):
    p = paths(work)
    if not p["review"].exists():
        return 0
    return sum(1 for row in read_review(p["review"]) if not (row.get("확인") or "").strip())


def example_prompt(item):
    return ai.prompt(ai.material(item["event"]))


def example_answer(item):
    return json.dumps({"candidate": 0, "steps": item["labels"]}, ensure_ascii=False)


def pick(checked, agreed, count=EXAMPLES, budget=BUDGET):
    """Worked examples: checked answers the rules get wrong teach the most, then other checked
    answers, then analyses that agreed with the rules. Every step label is covered first."""
    def rank(item):
        wrong = ai.source_steps(item["event"]["steps"]) != item["labels"]
        return (item.get("source") != "checked", not wrong, len(example_prompt(item)), order(item["id"]))
    pool = sorted([*checked, *agreed], key=rank)
    chosen, seen, used, ids = [], set(), 0, set()
    for new_only in (True, False):
        for item in pool:
            if len(chosen) == count:
                return chosen
            size = len(example_prompt(item)) + len(example_answer(item))
            if item["id"] in ids or used + size > budget or (new_only and not set(item["labels"]) - seen):
                continue
            chosen.append(item)
            ids.add(item["id"])
            seen.update(item["labels"])
            used += size
    return chosen


def quote(text):
    if '"""' in text:
        raise ValueError("예시에 큰따옴표 세 개가 있어 Modelfile에 넣을 수 없어요.")
    return f'"""{text}"""'


def modelfile(examples, base=llm.MODEL):
    lines = ["# Luck Bunny 참여 조건 분류 모델. custom_model.py가 만들었어요.",
             "# 다시 만들려면 BUILD_MODEL.cmd를 실행하거나: python -X utf8 custom_model.py build",
             f"FROM {base}", "PARAMETER temperature 0",
             f"PARAMETER num_ctx {ai.CONTEXT + ai.EXAMPLE_CONTEXT}", f"SYSTEM {quote(ai.SYSTEM)}"]
    for item in examples:
        lines += [f"MESSAGE user {quote(example_prompt(item))}", f"MESSAGE assistant {quote(example_answer(item))}"]
    return "\n".join(lines) + "\n"


def build(work=None, db=DB, name=NAME, found=None, count=EXAMPLES):
    """Make ``name`` from qwen3:4b with worked examples. Returns the examples used."""
    p = paths(work)
    found = found if found is not None else notices(db)
    examples = pick(list(read_checked(p["checked"]).values()), silver(found), count)
    if not examples:
        raise ValueError("예시로 쓸 정답이 없어요. review.csv에서 정답을 확인하거나 AI 분석을 먼저 돌려 주세요.")
    p["modelfile"].parent.mkdir(parents=True, exist_ok=True)
    p["modelfile"].write_text(modelfile(examples), encoding="utf-8")
    messages = []
    for item in examples:
        messages += [dict(role="user", content=example_prompt(item)),
                     dict(role="assistant", content=example_answer(item))]
    body = dict(model=name, stream=False, system=ai.SYSTEM, messages=messages,
                parameters=dict(temperature=0, num_ctx=ai.CONTEXT + ai.EXAMPLE_CONTEXT), **{"from": llm.MODEL})
    try:
        result = llm.request("/api/create", body, timeout=300)
    except ValueError as exc:
        raise ValueError(f"{exc} Ollama를 최신으로 업데이트하거나 터미널에서 "
                         f"ollama create {name} -f \"{p['modelfile']}\"를 실행하세요.") from None
    if result.get("status") != "success":
        raise ValueError(f"모델을 만들지 못했어요: {result.get('error') or result}")
    p["examples"].write_text(json.dumps(dict(model=name, ids=[e["id"] for e in examples]), ensure_ascii=False),
                             encoding="utf-8")
    return examples


def test_set(work=None, found=None, limit=COMPARE_LIMIT):
    """Checked answers not used as examples, or analyses that agreed with the rules when too few
    answers are checked. Returns (items, checked_only)."""
    p = paths(work)
    try:
        used = set(json.loads(p["examples"].read_text(encoding="utf-8"))["ids"])
    except (OSError, ValueError, KeyError):
        used = set()
    checked = [i for i in read_checked(p["checked"]).values() if i["id"] not in used]
    if len(checked) >= MIN_CHECKED:
        return sorted(checked, key=lambda i: order(i["id"]))[:limit], True
    agreed = [i for i in silver(found or []) if i["id"] not in used]
    return sorted(agreed, key=lambda i: order(i["id"]))[:limit], False


def run(items, model, timeout=180, progress=None):
    """Labels from ``model`` for each item on this PC, or None on an error, with seconds taken."""
    results = []
    for n, item in enumerate(items, 1):
        started = time.monotonic()
        try:
            labels = ai.assess(item["event"], [], model, timeout=timeout, local=True)[1]
        except (*ERRORS, TimeoutError, AttributeError):
            labels = None
        results.append((labels, time.monotonic() - started))
        if progress:
            progress(model, n, len(items))
    return results


def score(items, results):
    """Share of notices whose set of steps is exactly right, and per-label recall and precision."""
    right = sum(1 for item, (labels, _) in zip(items, results) if labels is not None
                and set(labels) == set(item["labels"]))
    timed = [s for labels, s in results if labels is not None and s is not None]
    labels = {}
    for step in ai.STEPS:
        tp = sum(1 for i, (got, _) in zip(items, results) if got and step in got and step in i["labels"])
        fp = sum(1 for i, (got, _) in zip(items, results) if got and step in got and step not in i["labels"])
        fn = sum(1 for i, (got, _) in zip(items, results) if step in i["labels"] and not (got and step in got))
        if tp + fp + fn:
            labels[step] = (tp, fp, fn)
    return dict(right=right, total=len(items), errors=sum(1 for got, _ in results if got is None),
                seconds=sum(timed) / len(timed) if timed else None, labels=labels)


def compare(work=None, db=DB, name=NAME, found=None, limit=COMPARE_LIMIT, progress=None):
    """Score the rules, qwen3:4b and ``name`` on the same notices, one model at a time so each
    loads once. Writes report.md and returns (scores, checked_only)."""
    found = found if found is not None else notices(db)
    items, checked_only = test_set(work, found, limit)
    if not items:
        raise ValueError("비교할 문항이 없어요. review.csv에서 정답을 더 확인해 주세요.")
    scores = {"규칙": score(items, [(ai.source_steps(i["event"]["steps"]), None) for i in items])}
    for model in (llm.MODEL, name):
        scores[model] = score(items, run(items, model, progress=progress))
    report = summary(scores, checked_only)
    p = paths(work)
    p["report"].parent.mkdir(parents=True, exist_ok=True)
    p["report"].write_text(report, encoding="utf-8")
    return scores, checked_only


def percent(part, whole):
    return f"{part * 100 / whole:.0f}%" if whole else "-"


def summary(scores, checked_only):
    lines = ["# 참여 조건 분류 비교", ""]
    if not checked_only:
        lines += [f"> 확인한 정답이 {MIN_CHECKED}개보다 적어서, qwen3:4b와 규칙이 같은 답을 낸 분석으로 비교했어요. "
                  "규칙과 qwen3:4b에 유리한 문항이라 맞춤 모델이 나은지는 알 수 없어요. "
                  "review.csv에서 정답을 확인하면 정확해져요.", ""]
    lines += ["| 방법 | 정확히 맞힘 | 평균 시간 | 오류 |", "|---|---|---|---|"]
    for name, s in scores.items():
        seconds = f"{s['seconds']:.1f}초" if s["seconds"] is not None else "-"
        lines.append(f"| {name} | {s['right']}/{s['total']} ({percent(s['right'], s['total'])}) "
                     f"| {seconds} | {s['errors']} |")
    lines += ["", "행동별로 정답을 찾은 비율(재현율)과 고른 것 중 맞은 비율(정밀도)이에요.", "",
              "| 행동 | " + " | ".join(scores) + " |", "|---|" + "---|" * len(scores)]
    steps = [step for step in ai.STEPS if any(step in s["labels"] for s in scores.values())]
    for step in steps:
        cells = []
        for s in scores.values():
            tp, fp, fn = s["labels"].get(step, (0, 0, 0))
            cells.append(f"{percent(tp, tp + fn)} / {percent(tp, tp + fp)}")
        lines.append(f"| {step} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def better(scores, name=NAME):
    base, custom = scores[llm.MODEL], scores[name]
    return custom["right"] > base["right"] and custom["errors"] <= base["errors"]


def use(name):
    """Let the AI agent classify with ``name``; "base" goes back to qwen3:4b."""
    llm.SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    if name in ("base", llm.MODEL):
        llm.SETTINGS.write_text("{}", encoding="utf-8")
        return llm.MODEL
    if not llm.NAME.fullmatch(name) or not llm.installed(name):
        raise ValueError(f"{name} 모델이 이 PC의 Ollama에 없어요. 먼저 build를 실행하세요.")
    llm.SETTINGS.write_text(json.dumps({"classifier": name}), encoding="utf-8")
    return name


def check_ollama():
    try:
        names = llm.models()
    except ERRORS:
        raise ValueError("Ollama에 연결하지 못했어요. 시작 메뉴에서 Ollama를 실행하세요.") from None
    if llm.MODEL not in names:
        raise ValueError(f"{llm.MODEL} 모델이 없어요. 터미널에서 ollama pull {llm.MODEL}을 실행하세요.")


def show_progress(model, n, total):
    print(f"\r  {model} {n}/{total}", end="" if n < total else "\n", flush=True)


def guide(path, problems=()):
    for problem in problems:
        print("  ! " + problem)
    print(f"  파일: {path}")
    print("  엑셀로 열어 '정답' 칸을 고치고, 확인한 줄의 '확인' 칸에 O를 적은 뒤 저장하세요.")
    print(f"  정답은 → 로 이어 쓰고, 쓸 수 있는 값은 {', '.join(ai.STEPS)}예요.")


def wizard(work=None, db=DB, ask=input):
    p = paths(work)
    print("1/5 Ollama 확인")
    check_ollama()
    found = notices(db)
    print(f"  공지 {len(found)}건, 규칙과 같은 AI 분석 {len(silver(found))}건")
    print("2/5 정답 확인")
    added, problems = import_review(work, db, found)
    checked = read_checked(p["checked"])
    print(f"  review.csv에서 {added}개를 가져왔어요. 확인한 정답은 모두 {len(checked)}개예요.")
    # Keep a file still being checked, or one with answers to fix.
    if not p["review"].exists() or not (unconfirmed(work) or problems):
        write_review(p["review"], review_rows(found, checked))
    if len(checked) < MIN_CHECKED or problems:
        guide(p["review"], problems)
        if ask("  지금 엑셀로 열어 확인할까요? [Y/n] ").strip().lower() in ("", "y", "ㅛ"):
            if hasattr(os, "startfile"):
                os.startfile(p["review"])
            ask("  저장했으면 Enter를 누르세요. ")
            added, problems = import_review(work, db, found)
            for problem in problems:
                print("  ! " + problem)
            print(f"  {added}개를 더 가져왔어요. 확인한 정답은 모두 {len(read_checked(p['checked']))}개예요.")
    print(f"3/5 {NAME} 만들기")
    examples = build(work, db, found=found)
    print(f"  예시 {len(examples)}개로 만들었어요. 내용: {p['modelfile']}")
    items, checked_only = test_set(work, found)
    if not items:
        print("4/5 비교할 문항이 없어요. review.csv에서 정답을 더 확인한 뒤 다시 실행하세요.")
        print(f"  그때까지 AI 에이전트는 지금처럼 {llm.MODEL}를 써요.")
        return 0
    print(f"4/5 비교: {len(items)}문항 × 모델 2개")
    if ask("  비교할까요? 시간이 조금 걸려요. [Y/n] ").strip().lower() not in ("", "y", "ㅛ"):
        print("  나중에 python -X utf8 custom_model.py compare로 비교할 수 있어요.")
        return 0
    scores, checked_only = compare(work, db, found=found, progress=show_progress)
    print(summary(scores, checked_only))
    print(f"  결과 파일: {p['report']}")
    print("5/5 사용할 모델")
    if better(scores):
        question = f"  {NAME}가 더 많이 맞혔어요. AI 에이전트가 {NAME}를 쓸까요? [Y/n] "
        yes = ("", "y", "ㅛ")
    else:
        question = f"  {NAME}가 {llm.MODEL}보다 낫지 않아요. 그래도 쓸까요? [y/N] "
        yes = ("y", "ㅛ")
    if ask(question).strip().lower() in yes:
        use(NAME)
        print(f"  이제 AI 에이전트가 {NAME}로 참여 조건을 분석해요. 저장된 분석은 순서대로 다시 분석돼요.")
        print("  되돌리려면: python -X utf8 custom_model.py use base")
    else:
        print(f"  지금처럼 {llm.MODEL}를 써요.")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Luck Bunny 맞춤 모델 만들기")
    parser.add_argument("command", nargs="?", default="wizard",
                        choices=("wizard", "review", "build", "compare", "use"))
    parser.add_argument("name", nargs="?", default=NAME)
    parser.add_argument("--limit", type=int, default=COMPARE_LIMIT)
    args = parser.parse_args(argv)
    p = paths()
    try:
        if args.command == "wizard":
            return wizard()
        if args.command == "review":
            found = notices()
            added, problems = import_review(found=found)
            write_review(p["review"], review_rows(found, read_checked(p["checked"])))
            print(f"확인한 정답 {added}개를 가져왔고, 새로 확인할 공지를 적었어요.")
            guide(p["review"], problems)
        elif args.command == "build":
            check_ollama()
            examples = build(name=args.name)
            print(f"{args.name}를 예시 {len(examples)}개로 만들었어요. 내용: {p['modelfile']}")
        elif args.command == "compare":
            check_ollama()
            scores, checked_only = compare(name=args.name, limit=args.limit, progress=show_progress)
            print(summary(scores, checked_only))
        else:
            print(f"AI 에이전트가 {use(args.name)}로 참여 조건을 분석해요.")
        return 0
    except KeyboardInterrupt:
        print("\n중단했어요.")
        return 1
    except (*ERRORS, TimeoutError) as exc:
        print(f"오류: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
