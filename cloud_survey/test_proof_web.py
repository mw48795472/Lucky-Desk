"""Run the public screenshot helper under Chromium without a server, login or social network."""
import base64
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

SOURCE = Path(__file__).resolve().parent / "survey-release"
SITE = "https://offline.test/"
CHANNEL = "https://www.youtube.com/@luckbunny"
FORM = "https://form.naver.com/response/proofDemo"
HTML = b"""<!doctype html><html lang="ko"><meta charset="utf-8">
<link rel="stylesheet" href="web/proof.css">
<script src="static/survey.js" defer></script>
<script src="web/comment.js" defer></script>
<script src="web/proof-events.js" defer></script>
<script src="web/proof.js" defer></script>
<body><dialog id="commentDialog"></dialog><dialog id="commentPrefs"></dialog>
</body></html>"""

# A synthetic canvas stream exercises the same first-frame, cancellation and
# shutdown paths as the system chooser without screen or camera permissions.
STREAM = """() => {
    const surface=document.createElement("canvas");
    surface.width=640; surface.height=360;
    const ctx=surface.getContext('2d');
    ctx.fillStyle='#48a887';ctx.fillRect(0,0,640,360);
    window.sample=surface.toDataURL().split(',')[1];
    window.starts=[];
    navigator.mediaDevices.getDisplayMedia=async opts=>{
      const s=surface.captureStream(5);
      window.starts.push({opts,track:s.getVideoTracks()[0]});
      setTimeout(()=>ctx.fillRect(0,0,640,360),80);
      return s;
    };
}"""


def drag(page, start, end):
    canvas = page.locator('#proofCanvas')
    canvas.scroll_into_view_if_needed()
    box = canvas.bounding_box()
    def move(point):
        page.mouse.move(box['x']+box['width']*point[0], box['y']+box['height']*point[1], steps=4)
    move(start)
    page.mouse.down()
    move(end)
    page.mouse.up()


def verify_saved(page):
    with page.expect_download() as download:
        page.locator("#proofDownload").click()
    assert download.value.suggested_filename == 'subscription-proof.png'
    raw = download.value.path().read_bytes()
    assert raw.startswith(b'\x89PNG\r\n\x1a\n') and b'Original-Private' not in raw
    result = page.evaluate("""async data=>{
      const bytes=Uint8Array.from(atob(data), c=>c.charCodeAt(0));
      const bitmap=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
      const c=document.createElement('canvas');
      c.width=bitmap.width;c.height=bitmap.height;
      const g=c.getContext('2d');g.drawImage(bitmap,0,0);
      const sample=f=>Array.from(g.getImageData(c.width*f,c.height*f,1,1).data);
      return [c.width,c.height,sample(.5),sample(.05)];
    }""", base64.b64encode(raw).decode())
    w, h, middle, corner = result
    assert 460 < w < 490 and 255 < h < 285, result
    assert max(middle[:3]) < 40 and middle[3] == 255, result
    assert corner == [72, 168, 135, 255], result


def checks(page):
    calls, errors = [], []
    def route(req):
        url = req.request.url
        if url == SITE:
            return req.fulfill(body=HTML, content_type="text/html", headers={
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
            })
        name = urlsplit(url).path.lstrip("/")
        if url == SITE+name and name.encode() in HTML and (SOURCE/name).is_file():
            return req.fulfill(path=SOURCE/name)
        calls.append(url)
        return req.abort()

    page.route("**/*", route)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(10000)
    page.goto(SITE)
    page.evaluate(STREAM)
    counts = page.evaluate("""()=>[
      {steps:'구독 인증샷을 첨부해 주세요.'},{title:'인스타그램 팔로우 이벤트'},
      {conditions:[{key:'capture',kind:'required'}]}, {title:'구독 없이 참여'},
      {memo:'팔로우 인증'}, {conditions:[{key:'capture',kind:'exempt'}]},
      {title:'설문 조사'},{details:'캡쳐해서 사진 업로드'}].map(ProofEvents.eligible)""")
    assert counts == [True, True, True, False, False, False, False, True]
    event = dict(title="구독 인증 테스트", channelPage=['채널', CHANNEL+'?tracking=1'],
                 directUrl=FORM+'?entry.8=test', relatedLinks=[['안내', CHANNEL]],
                 steps='https://youtu.be/abcdefghijk?t=23 https://pf.kakao.com/_abcd\n'
                       'https://www.youtube.com/redirect?url=test https://instagram.com.evil.test/foo\n'
                       'https://youtube.com@evil.test/@wrong https://form.naver.com.evil.test/response/spam\n'
                       'https://www.instagram.com/login/ https://www.youtube.com/%2e%2e/@wrong',
                 memo="https://youtube.com/@secret")
    assert page.evaluate("e=>ProofEvents.links(e)", event) == {
        "forms":[FORM], "channels":[CHANNEL,"https://www.youtube.com/watch?v=abcdefghijk","https://pf.kakao.com/_abcd"]}
    page.evaluate("e=>{window.data={cloud:true};ProofEvents.open(e)}", event)
    g = page.locator
    expect(g('#proofChannel')).to_have_attribute('href', CHANNEL)
    expect(g('#proofForm')).to_have_attribute('href', FORM)
    expect(g('#proofDownload')).to_be_disabled()
    assert page.evaluate("starts.length===0")
    g('#proofCapture').click()
    expect(g('#proofCanvas')).to_be_visible()
    assert page.evaluate("""starts.length===1 && starts[0].track.readyState==='ended' &&
                         !starts[0].opts.audio && !!starts[0].opts.video""")
    g('#proofMask').click()
    drag(page,(.35,.35),(.65,.65))
    expect(g('#proofUndo')).to_be_enabled()
    g('#proofCrop').click()
    drag(page,(.875,.875),(.125,.125))
    verify_saved(page)
    g('#proofUndo').click()
    expect(g('#proofCanvas')).to_have_attribute('width','640')
    g('#proofReset').click()
    expect(g('#proofUndo')).to_be_disabled()
    g('#proofFile').set_input_files(dict(name="bad.png",mimeType="image/png",buffer=b"not a png"))
    expect(g('#proofNote[data-error]')).to_be_visible()
    expect(g('#proofCanvas')).to_have_attribute('width','640')
    g('#proofClose').click()
    expect(g('#proofDialog')).to_have_count(0)
    page.evaluate("""() => {navigator.mediaDevices.getDisplayMedia=undefined;LuckyProof.open({channel:'javascript:alert(1)'})}""")
    expect(g('#proofCapture')).to_be_hidden()
    expect(g('#proofChannel')).to_be_hidden()
    expect(g('#proofCanvas')).to_be_hidden()
    g('#proofFile').set_input_files(dict(name="Original-Private.png",mimeType="image/png",
                                        buffer=base64.b64decode(page.evaluate("sample"))))
    expect(g('#proofCanvas')).to_be_visible()
    assert g('#proofDialog').evaluate('d=>d.scrollWidth<=d.clientWidth+1')
    page.keyboard.press("Escape")
    expect(g('#proofDialog')).to_have_count(0)
    page.evaluate("""() => {
      LuckyProof.open();
      const data=new DataTransfer();
      const a=Uint8Array.from(atob(sample), c=>c.charCodeAt(0));
      data.items.add(new File([a],'test.png',{type:'image/png'}));
      document.dispatchEvent(new ClipboardEvent('paste',{clipboardData:data,bubbles:true}));
    }""")
    expect(g('#proofCanvas')).to_be_visible()
    page.evaluate("LuckyProof.close()")
    assert page.evaluate("localStorage.length===0&&sessionStorage.length===0")
    assert not errors and not calls, (errors,calls)
    print(page.viewport_size["width"],"verified local capture, paste, masking, crop, undo, file and PNG")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM"))
        for width in (1366,320):
            page=browser.new_page(viewport={"width":width,"height":830},locale="ko-KR")
            checks(page)
            page.close()
        browser.close()
