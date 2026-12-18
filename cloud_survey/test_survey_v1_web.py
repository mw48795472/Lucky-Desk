"""Offline browser tests. Run with PYTHONPATH=.. python3 -B test_survey_v1_web.py."""
import os
import json
from pathlib import Path
from shutil import copytree
from subprocess import run
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urlsplit

from playwright.sync_api import sync_playwright, expect
import collect
from desk import Desk
import destinations

SOURCE = Path(os.environ["LUCK_BUNNY_WEB_SOURCE"])
SITE = "https://offline.test"
GOOGLE = "https://docs.google.com/forms/d/e/abcdef1234567890/viewform"
NAVER = "https://form.naver.com/response/mockNaver"
QUESTION = "다음 프로그램에 바라는 점은 무엇인가요?"
ANSWER = "도서관 휴관일을 달력에 함께 표시해 주세요."


def checks(page, public, data, first, second, account):
    saved, calls, errors, held, frames = {}, [], [], [], []
    conflict = delay = malicious = offline = False
    data.update(member=bool(account), account=account)
    csp = json.loads((SOURCE / "vercel.json").read_text())["headers"][0]["headers"][-1]["value"]
    initial = {"rev": 0, "document": {"url": "", "answers": []}}

    def route(r):
        req = r.request
        if req.url in (GOOGLE + "?embedded=true", NAVER):
            assert req.method == "GET" and req.resource_type == "document"
            assert "referer" not in req.headers and not req.post_data
            frames.append(req.url)
            return r.fulfill(content_type="text/html", body=(
                '<!doctype html><html lang="ko"><meta charset="utf-8">'
                '<body style="background:#f5f1fb;color:#272731;font:16px sans-serif;margin:0;padding:24px">'
                '<article style="background:white;padding:24px;border-radius:12px;border-top:10px solid #6843ac">'
                '<h1 style="margin-top:0">도서관 설문</h1>행운 도서관의 새 프로그램에 대한 의견을 들려주세요.</article>'
                '<div style="margin:16px auto;background:white;padding:24px;border-radius:12px">'
                '<label>다음 프로그램에 바라는 점은 무엇인가요?<br><br>'
                '<textarea rows="3" style="width:100%;border:0;border-bottom:1px solid #ccc" placeholder="내 답변"></textarea>'
                '</label></div></body></html>'
            ))
        if not req.url.startswith(SITE + "/"):
            errors.append("unexpected external request")
            return r.abort()
        if req.method == "GET":
            path = public / (urlsplit(req.url).path.lstrip("/") or "index.html")
            assert public in path.resolve().parents and path.is_file(), path.name
            return r.fulfill(path=path, headers={"Content-Security-Policy": csp})
        assert req.method == "POST"
        if req.url == SITE + "/api/cloud?op=data":
            return r.fulfill(json=data)
        if req.url == SITE + "/api/cloud?op=status":
            return r.fulfill(json={"version": 1, "catalog": 1})
        assert req.url == SITE + "/api/cloud?op=survey", req.url
        assert req.headers["x-lucky-account"] == (account or "@email")
        payload = req.post_data_json
        event = payload.pop("id")
        op = payload.pop("action")
        calls.append(op)
        assert event in (first, second)
        current = saved.get(event, initial)

        if op == "load":
            assert not payload
            if offline:
                return r.fulfill(status=503, json={"error": "지금은 서버를 이용할 수 없습니다."})
            if delay:
                held.append(r)
                return
            return r.fulfill(json=current)
        if op == "read":
            assert payload in ({"url": GOOGLE}, {"url": NAVER})
            if payload["url"] == NAVER:
                return r.fulfill(status=403, json={"error": "접근 권한이 필요합니다. 직접 입력하세요."})
            questions = [
                dict(title=title, field=field, kind=kind, required=True, options=[], page=1)
                for title, field, kind in [
                    (QUESTION, "123", "text"),
                    ("어떻게 알게 되셨나요?", "456", "text"),
                    ("선호 장소", "", "choice"),
                    ("이름", "", "manual"),
                    ("연락처", "789", "text"),
                ]
            ]
            return r.fulfill(json={"url": GOOGLE, "title": "도서관 설문", "questions": questions})
        if op == "draft":
            assert payload == dict(question=QUESTION, context="우리 동네 도서관", notes="휴관일 표시", consent=True)
            return r.fulfill(json={"draft": ANSWER})
        if op == "save":
            assert sorted(payload) == ["document", "rev"]
            assert payload["rev"] == current["rev"]
            if conflict:
                return r.fulfill(status=409, json={"error": "다른 기기에서 수정했어요."})
            saved[event] = dict(rev=current["rev"] + 1, document=payload["document"])
            return r.fulfill(json=saved[event])
        assert op == "prepare" and payload == {"rev": current["rev"]}
        answers = current["document"]["answers"]
        if current["document"]["url"] == NAVER:
            return r.fulfill(json=dict(
                url=NAVER, mode="naver", filled=0, unfilled=len(answers),
                matches=[dict(index=0, question="위조" if malicious else QUESTION,
                              page=2, type="LONG_TEXT", qid="9")]))
        if event == second:
            return r.fulfill(json=dict(url="", mode="manual", filled=0, unfilled=len(answers)))
        url = GOOGLE + "?" + urlencode({"usp": "pp_url", "entry.123": answers[0]["answer"]})
        if malicious:
            url = url.replace("docs.google.com", "docs.google.com.evil.test")
        return r.fulfill(json=dict(url=url, mode="prefill", filled=1, unfilled=len(answers) - 1))

    def open_detail(event):
        # Exercise the same detail renderer as the event list without a read receipt.
        page.evaluate("id=>details(eventById(id))", event)
        page.locator(".surveyDraft>summary").click()

    def ui(name):
        return page.locator(".sd-" + name)

    def layout():
        assert page.locator("#modal").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        assert page.locator(".surveyDraft").evaluate("el=>el.scrollWidth<=el.clientWidth+1")

    def accept_dialog():
        page.once("dialog", lambda d: d.accept())

    page.route("**/*", route)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(6000)
    page.goto(SITE)
    page.wait_for_function("()=>data.events.length===2&&!document.body.classList.contains('signedOut')")
    bar = page.locator("#surveyPlatforms")
    expect(bar).to_be_visible()
    bar.locator('button[value="네이버폼"]').click()
    expect(page.locator(".surveyLaunch")).to_have_count(1)
    expect(page.locator(".surveyLaunch")).to_have_attribute("data-id", second)
    bar.locator('button[value="구글폼"]').click()
    expect(page.locator(".surveyLaunch")).to_have_count(1)
    expect(page.locator(".surveyLaunch")).to_have_attribute("data-id", first)
    page.locator(".surveyLaunch").click()
    expect(ui("answer")).to_be_enabled()
    expect(ui("question")).to_have_value(QUESTION)
    expect(ui("picker option")).to_have_count(2)
    expect(ui("list li")).to_have_count(5)
    assert calls == ["load", "read"]
    layout()
    narrow = page.viewport_size["width"] < 880
    expect(ui("editor")).to_be_visible()
    if narrow:
        ui("to-editor").focus()
        page.keyboard.press("ArrowRight")
        expect(ui("editor")).to_be_hidden()
        expect(ui("to-page")).to_be_focused()
    else:
        left, right = ui("editor").bounding_box(), ui("page").bounding_box()
        assert left["x"] + left["width"] < right["x"] and left["y"] == right["y"]
    expect(ui("page")).to_be_visible()
    assert ui("frame iframe").bounding_box()["height"] > page.viewport_size["height"] * 0.6
    assert page.locator("#modal").evaluate("el=>el.scrollHeight<=el.clientHeight+1")
    expect(ui("frame iframe")).to_have_attribute("src", GOOGLE + "?embedded=true")
    expect(ui("open")).to_have_attribute("href", GOOGLE)
    expect(ui("frame iframe")).to_have_attribute("sandbox", "allow-scripts allow-same-origin allow-forms")
    field = page.frame_locator(".sd-frame iframe").locator("textarea")
    expect(field).to_be_visible()
    field.fill("원본에서 직접 입력한 내용")
    expect(ui("total")).to_have_text("총 5문항")
    expect(ui("form-title")).to_have_text("도서관 설문")
    expect(ui("show-page")).to_have_attribute("aria-pressed", "true")
    ui("show-list").click()
    expect(ui("show-list")).to_have_attribute("aria-pressed", "true")
    expect(ui("list")).to_be_visible()
    expect(ui("list")).to_contain_text("선호 장소")
    ui("show-page").click()
    expect(field).to_have_value("원본에서 직접 입력한 내용")
    if narrow:
        ui("to-editor").click()
    expect(ui("answer")).to_have_value("")
    ui("context").fill("우리 동네 도서관")
    ui("notes").fill("휴관일")
    expect(ui("write")).to_be_disabled()
    ui("agree input").check()
    ui("notes").fill("휴관일 표시")
    expect(ui("agree input")).not_to_be_checked()
    ui("agree input").check()
    ui("write").click()
    expect(ui("answer")).to_have_value(ANSWER)
    if narrow:
        ui("to-page").click()
        expect(ui("page")).to_be_visible()
    expect(field).to_have_value("원본에서 직접 입력한 내용")
    if narrow:
        ui("to-editor").click()
    page.locator(".sd-back").click()
    expect(page.locator(".surveyDraft>summary")).to_be_visible()
    page.locator(".surveyDraft>summary").click()
    expect(ui("answer")).to_have_value(ANSWER)
    expect(field).to_have_value("원본에서 직접 입력한 내용")
    assert frames == [GOOGLE + "?embedded=true"]
    expect(ui("agree input")).not_to_be_checked()
    expect(ui("prepare")).to_be_disabled()
    assert calls.count("draft") == 1
    assert not page.evaluate("()=>window.dispatchEvent(new Event('beforeunload',{cancelable:true}))")
    page.once("dialog", lambda d: d.dismiss())
    page.keyboard.press("Escape")
    expect(page.locator("#modal")).to_be_visible()

    ui("add").click()
    ui("question").fill("추천하고 싶은 도서는?")
    ui("answer").fill("달빛 산책")
    ui("picker").select_option("0")
    expect(ui("answer")).to_have_value(ANSWER)
    ui("save").click()
    expect(ui("prepare")).to_be_enabled()
    expected = dict(url=GOOGLE, answers=[
        dict(question=QUESTION, field="123", answer=ANSWER),
        dict(question="추천하고 싶은 도서는?", field="", answer="달빛 산책"),
    ])
    assert saved[first] == {"rev": 1, "document": expected}
    assert page.evaluate("()=>window.dispatchEvent(new Event('beforeunload',{cancelable:true}))")
    ui("prepare").click()
    expect(ui("review")).to_be_visible()
    expect(ui("warning")).to_contain_text("방문 기록")
    expect(ui("original")).to_have_attribute("href", GOOGLE)
    expect(ui("prefill")).to_have_attribute("href", GOOGLE + "?" + urlencode({"usp": "pp_url", "entry.123": ANSWER}))
    expect(ui("prefill")).to_have_attribute("target", "_blank")
    layout()
    ui("edit").click()
    expect(ui("review")).to_be_hidden()
    malicious = True
    ui("prepare").click()
    expect(ui("review")).to_be_visible()
    expect(ui("prefill")).to_be_hidden()
    assert ui("prefill").get_attribute("href") is None
    malicious = False
    ui("answer").fill("다음에는 야간 개방도 부탁해요.")
    expect(ui("review")).to_be_hidden()
    conflict = True
    ui("save").click()
    expect(ui("status")).to_contain_text("다른 기기")
    expect(ui("answer")).to_have_value("다음에는 야간 개방도 부탁해요.")
    conflict = False
    accept_dialog()
    ui("reload").click()
    expect(ui("answer")).to_have_value(ANSWER)
    ui("picker").select_option("1")
    expect(ui("answer")).to_have_value("달빛 산책")
    accept_dialog()
    ui("remove").click()
    ui("save").click()
    expect(ui("prepare")).to_be_enabled()
    assert saved[first]["document"]["answers"] == expected["answers"][:1]
    accept_dialog()
    ui("clear").click()
    accept_dialog()
    ui("save").click()
    expect(ui("status")).to_contain_text("삭제했어요")
    assert saved[first] == dict(rev=3, document=initial["document"])
    # A delayed response from a previous event must never appear in the next dialog.
    delay = True
    with page.expect_request(lambda request: request.method == "POST" and request.post_data_json.get("action") == "load"):
        open_detail(first)
    expect(ui("notice")).to_contain_text("확인하고")
    assert held
    delay = False
    open_detail(second)
    expect(ui("notice")).to_contain_text("접근 권한")
    expect(ui("open")).to_have_attribute("href", NAVER)
    expect(ui("frame iframe")).to_have_count(0)
    held.pop().fulfill(json={"rev": 7, "document": expected})
    expect(ui("question")).to_have_value("")
    ui("link").fill("https://docs.google.com.evil.test/forms/d/e/abcdef1234567890/viewform")
    ui("read").click()
    expect(ui("notice")).to_contain_text("응답 주소")
    expect(ui("frame iframe")).to_have_count(0)
    assert calls.count("read") == 2
    ui("question").fill("내 연락처")
    ui("answer").fill("비공개")
    ui("save").click()
    expect(ui("status")).to_contain_text("개인정보")
    ui("question").fill("즐거웠던 점은?")
    ui("answer").fill("전시가 좋았습니다.")
    ui("save").click()
    expect(ui("prepare")).to_be_enabled()
    assert saved[second]["document"] == dict(url="", answers=[
        dict(question="즐거웠던 점은?", field="", answer="전시가 좋았습니다.")
    ])
    ui("prepare").click()
    expect(ui("review")).to_be_visible()
    expect(ui("original")).to_be_hidden()
    expect(ui("prefill")).to_be_hidden()
    ui("copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == "전시가 좋았습니다."
    layout()
    saved[second] = dict(rev=2, document=dict(url=NAVER, answers=[
        dict(question=QUESTION, answer=ANSWER, field=""),
        dict(question="다른 내용", answer="수동 입력입니다.", field=""),
    ]))
    open_detail(second)
    expect(ui("answer")).to_have_value(ANSWER)
    ui("prepare").click()
    expect(ui("frame iframe")).to_have_attribute("src", NAVER)
    expect(ui("install")).to_be_visible()
    expect(ui("naver-fill")).to_be_hidden()
    expect(ui("summary")).to_contain_text("자동 입력 가능 1개")
    expect(ui("original")).to_have_attribute("href", NAVER)
    expect(ui("install").locator("a")).to_have_attribute("href", "/luck-bunny-naver.zip")
    layout()
    page.evaluate("""() => {
        document.documentElement.dataset.luckBunnyNaver='1';
        window.packets=[];
        document.addEventListener('luck-bunny-naver-fill', e=>{
            window.packets.push(JSON.parse(e.detail));
            document.dispatchEvent(new CustomEvent('luck-bunny-naver-result',{detail:'opened'}));
        });
    }""")
    ui("prepare").click()
    expect(ui("naver-fill")).to_be_visible()
    expect(ui("install")).to_be_hidden()
    ui("naver-fill").evaluate("btn=>btn.click()")
    assert page.evaluate("packets.length") == 0
    ui("naver-fill").click()
    expect(ui("naver-status")).to_contain_text("열린 네이버폼")
    assert page.evaluate("packets") == [dict(url=NAVER, rows=[
        dict(question=QUESTION, answer=ANSWER, page=2, type="LONG_TEXT", qid="9")])]
    malicious = True
    ui("prepare").click()
    expect(ui("naver")).to_be_hidden()
    malicious = False
    expect(ui("prefill")).to_be_hidden()
    # Initial load failures must leave an empty manual editor, never the previous event.
    offline = True
    open_detail(first)
    expect(ui("notice")).to_contain_text("서버를 이용할 수 없습니다")
    expect(ui("answer")).to_have_value("")
    expect(ui("question")).to_be_editable()
    ui("question").fill("관심 분야는 무엇인가요?")
    ui("answer").fill("친환경 건축입니다.")
    expect(ui("save")).to_be_disabled()
    expect(ui("prepare")).to_be_disabled()
    ui("copy").click()
    assert page.evaluate("navigator.clipboard.readText()") == "친환경 건축입니다."
    expect(ui("answer")).to_have_value("친환경 건축입니다.")
    assert calls.count("draft") == 1 and not errors, errors
    accept_dialog()
    page.locator('#modal .dialogTop [data-action="close"]').click()
    expect(page.locator("#modal")).to_be_hidden()
    expect(page.locator("#modal iframe")).to_have_count(0)
    print(page.viewport_size, "설문 초안, 동의, 저장·삭제, 충돌, 응모 준비 검증 통과", flush=True)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        build = Path(tmp) / "build"
        for folder in ["web", "static"]:
            copytree(SOURCE / folder, build / folder)
        # Build the actual HTML and static assets without invoking private server preparation.
        (build / "build.mjs").write_text(
            (SOURCE / "build.mjs").read_text().split("import {execFileSync as preparePython}")[0]
        )
        run(["node", "build.mjs"], cwd=build, check=True)
        db = Desk(Path(tmp) / "local.db")
        for source in collect.SOURCES:
            db.update_feed(source, [])
        first, second = [
            db.write_manual(dict(title="문화 행사 설문 " + str(i), host="행운 도서관", method="설문", winners="10"))
            for i in (1, 2)
        ]
        data = dict(
            **db.dashboard(), feeds=db.feeds(), officialPages=destinations.PAGES,
            watch=db.watchlist(), socialFeeds=list(db.social_feeds), socialError="",
            cloud=True, catalog=1, today=collect.now().date().isoformat(), methods=collect.METHODS,
        )
        for row in data["events"]:
            row.update(memo="개인 메모 미전송", unread=False, closed=False)
            if row["id"] == first:
                row["directUrl"] = GOOGLE.replace("/forms/", "/forms/u/2/") + "?entry.456=ignored"
            else:
                row["details"] = "아래의 공개 설문을 확인하세요. " + NAVER
        data["status"]["version"] = 1
        browser = p.chromium.launch(executable_path="/usr/bin/chromium", headless=True)
        for width, account in ((320, "tester"), (1366, None)):
            page = browser.new_page(viewport=dict(width=width, height=830), locale="ko-KR",
                                    service_workers="block", permissions=["clipboard-read", "clipboard-write"])
            checks(page, build / "public", data, first, second, account)
            page.close()
        browser.close()
