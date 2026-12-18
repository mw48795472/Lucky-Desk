"""Offline Chromium tests for comment preparation and private settings."""
import json
import os
from pathlib import Path
from shutil import copytree
from subprocess import run
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
import collect
from desk import Desk
import destinations

SOURCE = Path(os.environ["LUCK_BUNNY_WEB_SOURCE"])
SITE = "https://offline.test"
IG = "https://www.instagram.com/p/Post123"
FB = "https://www.facebook.com/eventsample/posts/321"
TITLE = "봄 축제에서 기대되는 점은?"
CAPTION = "인스타그램 팔로우, 좋아요를 누르고 #봄축제 와 친구 1명을 태그한 기대평을 댓글로 남겨 주세요."
ANSWER = "밤에도 즐길 수 있는 별빛 산책길이 가장 기다려져요!"


def checks(page, public, data, first, second, account):
    width = page.viewport_size["width"]
    data.update(account=account, member=bool(account))
    csp = json.loads((SOURCE / "vercel.json").read_text())["headers"][0]["headers"][-1]["value"]
    errors, saved, calls, held = [], {}, [], []
    preferences = dict(rev=0, preferences=dict(instagram="", facebook="", friends=[],
                                               interests="", emoji=False, tone="자연스럽게"))
    conflict = delay = False

    def route(r):
        req = r.request
        assert req.url.startswith(SITE + "/"), req.url
        if req.method == "GET":
            path = public / (urlsplit(req.url).path.lstrip("/") or "index.html")
            assert public in path.resolve().parents and path.is_file(), path.name
            return r.fulfill(path=path, headers={"Content-Security-Policy": csp})
        assert req.method == "POST"
        if req.url == SITE + "/api/cloud?op=data":
            return r.fulfill(json=data)
        if req.url == SITE + "/api/cloud?op=status":
            return r.fulfill(json={"version": 1, "catalog": 1})
        assert req.headers["x-lucky-account"] == (account or "@email")
        body = req.post_data_json
        if req.url == SITE + "/api/cloud?op=profile":
            assert body == {"action": "load"}
            return r.fulfill(json={"name": "김토끼", "phone": "01000000000", "rev": 1})
        assert req.url == SITE + "/api/cloud?op=comment", req.url
        assert all(value not in req.post_data for value in ("개인 메모", "김토끼", "01000000000"))
        op = body.pop("action")
        calls.append(op)
        if op == "prefs":
            assert not body
            return r.fulfill(json=preferences)
        if op == "savePrefs":
            assert sorted(body) == ["preferences", "rev"] and body["rev"] == preferences["rev"]
            assert body["preferences"] == dict(instagram="ourbunny", facebook="https://www.facebook.com/exampleuser",
                                               friends=["testbunny"], tone="다정하게", interests="산책", emoji=True)
            if conflict:
                return r.fulfill(status=409, json={"error": "저장본 변경"})
            preferences.update(preferences=body["preferences"], rev=body["rev"] + 1)
            return r.fulfill(json=preferences)
        event = body.pop("id")
        assert event in (first, second)
        record = saved.get(event, dict(rev=0, document=dict(text="", url="", checked=[])))
        if op == "load":
            assert not body
            if delay:
                held.append(r)
                return
            return r.fulfill(json=record)
        if op == "analyze":
            assert sorted(body) == ["source", "url"]
            assert body["url"] in ("", IG, FB)
            if event == first:
                assert CAPTION in body["source"]
            tasks = [dict(key=k, label=v) for k, v in [
                ("follow", "팔로우하기"), ("like", "좋아요 누르기"), ("comment", "댓글 남기기"),
                ("tag", "친구 1명 태그하기"), ("hashtag", "해시태그 확인하기")]]
            return r.fulfill(json=dict(platform="facebook" if body["url"] == FB else "instagram",
                                       url=body["url"], tasks=tasks, hashtags=["#봄축제"], mentions=1, kind="기대평"))
        if op == "draft":
            assert body == dict(topic=TITLE, notes="야간 행사", consent=True,
                                tone="다정하게", interests="산책", emoji=True)
            return r.fulfill(json={"drafts": [ANSWER, "밤 산책이 기대돼요.", "별빛 아래 걷고 싶어요."]})
        assert op == "save"
        assert sorted(body) == ["document", "rev"] and body["rev"] == record["rev"]
        if conflict:
            return r.fulfill(status=409, json={"error": "저장본 변경"})
        saved[event] = dict(rev=record["rev"] + 1, document=body["document"])
        return r.fulfill(json=saved[event])

    def ui(key):
        return page.locator("#" + key)

    def shot(target):
        path = os.environ.get("COMMENT_SCREENSHOTS")
        if path:
            page.screenshot(path=Path(path) / f"{target}-{width}.png", timeout=30000)

    def side(index):
        if width < 760:
            page.locator("#cmTabs button").nth(index).click()

    def assert_layout(selector):
        assert page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth+1"), selector

    page.route("**/*", route)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(15000)
    page.goto(SITE)
    counts = page.evaluate("""()=>[
        '인스타그램 팔로우 이벤트', '페이스북 댓글 참여', 'IG 이벤트', 'FB 댓글', '기대평 한 줄',
        '유튜브 댓글 이벤트', '댓글 없이 인스타그램 참여', '페북 댓글 금지',
        '인스타 댓글 불필요', '댓글 없는 페이스북 행사', '인스타 팔로우만 해도 참여'
    ].map(title=>CommentDraft.eligible({title}))""")
    assert counts == [True] * 5 + [False] * 6
    page.locator('#surveyPlatforms button[value="댓글형"]').click()
    expect(page.locator(".row")).to_have_count(1)
    expect(page.locator(".row .surveyLaunch")).to_have_count(1)
    assert_layout(".row")
    shot("comments")
    ui("profileOpen").click()
    expect(ui("profileNameValue")).to_have_text("김••")
    page.locator("#profileDialog [data-comment-prefs]").click()
    ui("cpEdit").click()
    ui("cpIg").fill("@OurBunny")
    ui("cpFb").fill("https://www.facebook.com/exampleuser")
    ui("cpFriends").fill("testbunny, @TestBunny")
    ui("cpInterests").fill("산책")
    ui("cpTone").select_option("다정하게")
    ui("cpEmoji").check()
    ui("cpSave").click()
    expect(ui("cpMask")).to_contain_text("1명")
    assert "testbunny" not in ui("commentPrefs").inner_text()
    assert_layout("#commentPrefs")
    shot("prefs")
    ui("cpClose").click()
    expect(ui("commentPrefs")).to_be_empty()
    ui("profileClose").click()
    page.locator(".row .commentLaunch").click()
    expect(ui("cmAnalyze")).to_be_enabled()
    assert calls == ["prefs", "savePrefs", "load", "prefs", "analyze"]
    expect(ui("cmOpen")).to_have_attribute("href", IG)
    expect(ui("cmOpen")).to_have_attribute("rel", "noopener noreferrer")
    expect(ui("cmDraft")).to_be_disabled()
    expect(ui("cmCopy")).to_be_disabled()
    expect(ui("cmSave")).to_be_disabled()
    expect(ui("cmTopic")).to_have_value(TITLE)
    assert_layout("#commentDialog")
    assert_layout("#cmEditor")
    shot("editor")
    ui("cmNotes").fill("@testbunny")
    ui("cmConsent").check()
    ui("cmDraft").click()
    expect(ui("cmNote")).to_contain_text("개인정보")
    ui("cmNotes").fill("야간 행사")
    ui("cmUse").check()
    expect(ui("cmConsent")).not_to_be_checked()
    ui("cmConsent").check()
    ui("cmDraft").click()
    expect(page.locator("#cmOptions button")).to_have_count(3)
    expect(ui("cmConsent")).not_to_be_checked()
    page.locator("#cmOptions button").first.click()
    expect(ui("cmWarning")).to_contain_text("친구")
    page.locator("#cmHashtags input").check()
    page.locator("#cmFriends input").check()
    ui("cmAppend").click()
    ui("cmAppend").click()
    comment = ANSWER + "\n#봄축제 @testbunny"
    expect(ui("cmText")).to_have_value(comment)
    shot("draft")
    side(1)
    assert_layout("#cmOriginal")
    page.locator('#cmTasks input[value="like"]').check()
    ui("cmUrl").fill("https://www.instagram.com.evil.test/p/abc")
    expect(ui("cmOpen")).not_to_have_attribute("href", IG)
    assert not ui("cmOpen").get_attribute("href")
    expect(ui("cmSave")).to_be_disabled()
    ui("cmUrl").fill(IG + "/?tracking=never")
    ui("cmAnalyze").click()
    expect(ui("cmAnalyze")).to_be_enabled()
    shot("checklist")
    ui("cmSave").click()
    expect(ui("cmNote")).to_contain_text("저장했어요")
    assert saved[first] == dict(rev=1, document=dict(url=IG, text=comment, checked=["like"]))
    ui("cmCopy").click()
    expect(ui("cmNote")).to_contain_text("복사했어요")
    assert page.evaluate("navigator.clipboard.readText()") == comment
    ui("cmClose").click()
    expect(ui("commentDialog")).to_be_empty()
    page.locator(".row .commentLaunch").click()
    expect(ui("cmText")).to_have_value(comment)
    expect(ui("cmAnalyze")).to_be_enabled()
    conflict = True
    ui("cmText").fill("기기 충돌 시 보존")
    ui("cmSave").click()
    expect(ui("cmReload")).to_be_visible()
    expect(ui("cmSave")).to_be_disabled()
    expect(ui("cmText")).to_have_value("기기 충돌 시 보존")
    conflict = False
    page.once("dialog", lambda d: d.accept())
    ui("cmReload").click()
    expect(ui("cmText")).to_have_value(comment)
    page.once("dialog", lambda d: d.accept())
    ui("cmClear").click()
    expect(ui("cmText")).to_have_value("")
    assert saved[first] == dict(rev=2, document=dict(url="", text="", checked=[]))
    ui("cmDetail").click()
    expect(ui("record")).to_be_visible()
    page.keyboard.press("Escape")
    page.evaluate("id=>details(eventById(id))", second)
    page.locator(".detail .commentLaunch").click()
    expect(ui("cmAnalyze")).to_be_enabled()
    side(1)
    ui("cmUrl").fill("https://m.facebook.com/eventsample/posts/321/?test=value")
    ui("cmSource").fill("페이스북 친구를 태그해 주세요.")
    ui("cmAnalyze").click()
    expect(ui("cmAnalyze")).to_be_enabled()
    expect(ui("cmOpen")).to_have_attribute("href", FB)
    side(0)
    expect(ui("cmWarning")).to_contain_text("페이스북")
    expect(page.locator("#cmFriends input")).to_have_count(0)
    page.locator("#commentDialog [data-comment-prefs]").click()
    expect(ui("cpMask")).to_contain_text("1명")
    conflict = True
    ui("cpEdit").click()
    ui("cpFriends").fill("testbunny, testbunny")
    ui("cpSave").click()
    expect(ui("cpReload")).to_be_visible()
    expect(ui("cpSave")).to_be_disabled()
    expect(ui("cpFriends")).to_have_value("testbunny, testbunny")
    conflict = False
    page.once("dialog", lambda d: d.accept())
    ui("cpReload").click()
    expect(ui("cpMask")).to_contain_text("1명")
    ui("cpClose").click()
    page.once("dialog", lambda d: d.accept())
    ui("cmClose").click()
    expect(ui("commentDialog")).to_be_empty()
    delay = True
    with page.expect_request("**/api/cloud?op=comment"):
        page.locator(".detail .commentLaunch").click()
    data["account"] = "another"
    page.evaluate("load()")
    expect(ui("commentDialog")).to_be_empty()
    held[0].fulfill(json=saved[first])
    expect(ui("commentDialog")).to_be_empty()
    assert "testbunny" not in page.evaluate("JSON.stringify([localStorage,sessionStorage,data])")
    assert not errors, errors
    print(width, "comment workspace verified", flush=True)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        build = Path(tmp) / "build"
        for folder in ["web", "static"]:
            copytree(SOURCE / folder, build / folder)
        (build / "build.mjs").write_text(
            (SOURCE / "build.mjs").read_text().split("import {execFileSync as preparePython}")[0]
        )
        run(["node", "build.mjs"], cwd=build, check=True)
        db = Desk(Path(tmp) / "local.db")
        for source in collect.SOURCES:
            db.update_feed(source, [])
        first, second = [
            db.write_manual(dict(title=title, host="행운 도서관", method="설문", winners="10"))
            for title in (TITLE, "문화 행사 설문")
        ]
        data = dict(
            **db.dashboard(), feeds=db.feeds(), officialPages=destinations.PAGES,
            watch=db.watchlist(), socialFeeds=list(db.social_feeds), socialError="",
            cloud=True, catalog=1, today=collect.now().date().isoformat(), methods=collect.METHODS,
        )
        for row in data["events"]:
            row.update(memo="개인 메모", unread=False, closed=False)
            if row["id"] == first:
                row.update(details=CAPTION, directUrl=IG + "/?tracking=never")
        data["status"]["version"] = 1
        browser = p.chromium.launch(executable_path="/usr/bin/chromium", headless=True)
        for width, account in ((320, "tester"), (1366, None)):
            page = browser.new_page(viewport=dict(width=width, height=850), locale="ko-KR",
                                    service_workers="block", permissions=["clipboard-read", "clipboard-write"])
            checks(page, build / "public", data, first, second, account)
            page.close()
        browser.close()
