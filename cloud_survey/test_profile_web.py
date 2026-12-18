"""Offline signup, profile isolation and survey copy tests. Set LUCK_BUNNY_WEB_SOURCE."""
import os
import json
from pathlib import Path
from shutil import copytree
from subprocess import run
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect
import collect
from desk import Desk
import destinations

SOURCE = Path(os.environ["LUCK_BUNNY_WEB_SOURCE"])
SITE = "https://offline.test"
NAME = "김토끼"
PHONE = "01000000000"


def checks(page, public, data, first, width, mode):
    csp = json.loads((SOURCE / "vercel.json").read_text())["headers"][0]["headers"][-1]["value"]
    actor = "userid" if width == 320 else "email_user"
    username = "UserId" if width == 320 else "user@example.com"
    if mode == "wrong_user":
        username = "DifferentUser"
    data.update(member=True, account=actor)
    record = {"name": "", "phone": "", "rev": 0}
    errors, register, calls, held = [], [], [], []
    bad_save = mode == "retry"
    delay = conflict = False

    def route(r):
        req = r.request
        assert req.url.startswith(SITE + "/"), req.url
        assert PHONE not in req.url
        if req.method == "GET":
            path = public / (urlsplit(req.url).path.lstrip("/") or "index.html")
            assert public in path.resolve().parents and path.is_file(), path.name
            return r.fulfill(path=path, headers={"Content-Security-Policy": csp})
        assert req.method == "POST" and req.url.startswith(SITE + "/api/cloud?op=")
        op = req.url.split("op=")[1]
        body = req.post_data_json
        if op != "profile":
            assert NAME not in req.post_data and PHONE not in req.post_data
        if op == "mail-options":
            return r.fulfill(json={"enabled": True})
        if op == "signup-info":
            return r.fulfill(json={"ready": True})
        if op == "data":
            if not register:
                return r.fulfill(status=401, json={"error": "로그인이 필요합니다."})
            return r.fulfill(json=data)
        if op == "register":
            register.append(body)
            assert body == dict(username=username.lower(), password="test-password",
                                confirm="test-password", attach=False)
            expected = "another" if mode == "mismatch" else actor
            return r.fulfill(json={"ok": True} if mode == "missing" else {"registeredAccount": expected})
        if op == "status":
            return r.fulfill(json={"version": 1, "catalog": 1})
        assert req.headers["x-lucky-account"] == actor
        if op == "survey":
            assert body == dict(action="load", id=first)
            return r.fulfill(json={"rev": 0, "document": {"url": "", "answers": []}})
        assert op == "profile"
        calls.append(body)
        if body["action"] == "load":
            assert len(body) == 1
            if delay:
                held.append(r)
                return
            return r.fulfill(json=record)
        assert sorted(body) == ["action", "name", "phone", "rev"]
        assert body["action"] == "save" and record["rev"] == body["rev"]
        if bad_save or conflict:
            return r.fulfill(status=409 if conflict else 500, json={"error": "저장 오류"})
        record.update(name=body["name"], phone=body["phone"], rev=body["rev"] + 1)
        return r.fulfill(json=record)

    def picture(target):
        folder = os.environ.get("PROFILE_SCREENSHOTS")
        if folder and mode == "standard":
            page.screenshot(path=Path(folder) / f"{target}-{width}.png")

    def layout(selector):
        assert page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth+1")

    page.route("**/*", route)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(5000)
    page.goto(SITE)
    ui = lambda key: page.locator("#" + key)
    expect(ui("joinProfile")).to_be_hidden()
    ui("gateJoin").click()
    expect(ui("joinProfile")).to_be_visible()
    layout("#gate")
    picture("signup")
    ui("gateUsername").fill(username)
    ui("gatePass").fill("test-password")
    ui("gateRepeat").fill("test-password")
    submit = page.locator("#gateForm [type=submit]")
    if mode != "empty":
        ui("joinPhone").fill("+821234")
        submit.click()
        expect(ui("gateNote")).to_contain_text("국내 전화번호")
        ui("joinPhone").fill(PHONE)
        ui("joinName").fill("가" * 41)
        submit.click()
        expect(ui("gateNote")).to_contain_text("40자")
        expect(ui("joinPhone")).to_have_value("010-0000-0000")
        ui("joinName").fill(NAME)
    assert not register and not calls
    submit.click()
    expect(ui("gate")).to_be_hidden()
    expect(ui("joinName")).to_have_value("")
    expect(ui("joinPhone")).to_have_value("")
    expect(ui("profileOpen")).to_be_visible()
    assert len(register) == 1 and not errors, errors
    if mode in {"missing", "mismatch", "wrong_user", "empty"}:
        assert not calls
        assert ui("profileRetry").count() == int(mode != "empty")
        return
    assert calls == [dict(action="save", name=NAME, phone=PHONE, rev=0)]
    if mode == "retry":
        bad_save = False
        page.locator("#profileRetry button").click()
        expect(ui("profileCopyName")).to_be_disabled()
        ui("profileEdit").click()
        ui("profileName").fill(NAME)
        ui("profileSave").click()
        expect(ui("profileRetry")).to_have_count(0)
        assert record == dict(name=NAME, phone="", rev=1)
        assert len(register) == 1
        return
    picture("dashboard")
    ui("profileOpen").click()
    expect(ui("profileNameValue")).to_have_text("김••")
    expect(ui("profilePhoneValue")).to_have_text("010-••••-0000")
    layout("#profileDialog")
    picture("profile")
    ui("profileCopyName").click()
    expect(ui("profileNote")).to_contain_text("이름을 복사")
    assert page.evaluate("navigator.clipboard.readText()") == NAME
    ui("profileCopyPhone").click()
    expect(ui("profileNote")).to_contain_text("전화번호를 복사")
    assert page.evaluate("navigator.clipboard.readText()") == PHONE
    ui("profileReveal").click()
    expect(ui("profileNameValue")).to_have_text(NAME)
    expect(ui("profilePhoneValue")).to_have_text("010-0000-0000")
    ui("profileEdit").click()
    picture("edit")
    ui("profilePhone").fill("02 000 0000")
    conflict = True
    ui("profileSave").click()
    expect(ui("profileReload")).to_be_visible()
    expect(ui("profilePhone")).to_have_value("02-000-0000")
    conflict = False
    page.once("dialog", lambda d: d.accept())
    ui("profileReload").click()
    expect(ui("profileNameValue")).to_have_text("김••")
    ui("profileEdit").click()
    ui("profilePhone").fill("02 000 0000")
    ui("profileSave").click()
    expect(ui("profilePhoneValue")).to_have_text("02-••••-0000")
    ui("profileClose").click()
    expect(ui("profileDialog")).to_be_empty()
    page.evaluate("id=>details(eventById(id))", first)
    page.locator(".surveyDraft>summary").click()
    page.locator(".sd-notes").fill("도서관 소식")
    layout(".surveyDraft")
    picture("survey")
    page.locator(".surveyDraft [data-profile-open]").click()
    expect(ui("profilePhoneValue")).to_have_text("02-••••-0000")
    page.once("dialog", lambda d: d.accept())
    ui("profileClear").click()
    expect(ui("profileNameValue")).to_have_text("미등록")
    expect(ui("profileCopyPhone")).to_be_disabled()
    assert record == dict(name="", phone="", rev=3)
    page.keyboard.press("Escape")
    expect(ui("profileDialog")).to_be_empty()
    expect(page.locator(".sd-notes")).to_have_value("도서관 소식")
    assert NAME not in page.evaluate("JSON.stringify([localStorage, sessionStorage, data])")
    delay = True
    with page.expect_request("**/api/cloud?op=profile"):
        page.locator(".surveyDraft [data-profile-open]").click()
    data["account"] = "another"
    page.evaluate("load()")
    expect(ui("profileDialog")).to_be_empty()
    held[0].fulfill(json=dict(name=NAME, phone=PHONE, rev=4))
    expect(ui("profileDialog")).to_be_empty()
    assert not errors, errors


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
        first = db.write_manual(dict(title="문화 행사 설문", host="행운 도서관", method="설문", winners="10"))
        data = dict(
            **db.dashboard(), feeds=db.feeds(), officialPages=destinations.PAGES,
            watch=db.watchlist(), socialFeeds=list(db.social_feeds), socialError="",
            cloud=True, catalog=1, today=collect.now().date().isoformat(), methods=collect.METHODS,
        )
        for row in data["events"]:
            row.update(memo="개인 메모 미전송", unread=False, closed=False)
        data["status"]["version"] = 1
        browser = p.chromium.launch(executable_path="/usr/bin/chromium", headless=True)
        for width, mode in [(320, "standard"), (1366, "standard"), (390, "empty"),
                            (390, "retry"), (390, "missing"), (390, "mismatch"), (320, "wrong_user")]:
            page = browser.new_page(viewport=dict(width=width, height=830), locale="ko-KR",
                                    service_workers="block", permissions=["clipboard-read", "clipboard-write"])
            checks(page, build / "public", data, first, width, mode)
            page.close()
            print(width, mode, "verified", flush=True)
        browser.close()
