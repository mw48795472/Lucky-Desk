import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent


def names(*events):
    code = ("const fs=require('fs');const src=fs.readFileSync('static/platforms.js','utf8');"
            "const P=new Function(src+';return PlatformIcons')();"
            "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(e=>P.names(e))))")
    return json.loads(subprocess.run(["node", "-e", code, json.dumps(events)], cwd=ROOT, check=True,
                                     capture_output=True, encoding="utf-8").stdout)


class PlatformIconTests(unittest.TestCase):
    def test_both_sites_use_the_same_icons(self):
        def block(path):
            return re.search(r"// <platform-icons>.*?// </platform-icons>", (ROOT / path).read_text(encoding="utf-8"),
                             re.S)[0]
        self.assertEqual(block("src/static/platforms.ts"),
                         block("src/cloud_survey/survey-release/static/survey-platforms.ts"))

    def test_the_app_has_every_badge(self):
        source = (ROOT / "mobile/lib/design.dart").read_text(encoding="utf-8")
        table = source.split("const platformAssets = {")[1].split("};")[0]
        web = re.findall(r"^    '([^']+)': \['", (ROOT / "src/static/platforms.ts").read_text(encoding="utf-8"), re.M)
        app = dict(re.findall(r"^  (?:'([^']+)'|otherSns): '([^']+)'", table, re.M))
        app["기타 SNS"] = app.pop("")
        self.assertEqual(list(app), web)
        for file in app.values():
            self.assertTrue((ROOT / f"mobile/assets/platforms/{file}.png").is_file(), file)

    @unittest.skipUnless(shutil.which("node"), "Requires Node.js")
    def test_names(self):
        cases = [
            (dict(platform="인스타그램"), ["인스타그램"]),
            (dict(platform="X"), ["X(트위터)"]),
            (dict(platform="SNS"), ["기타 SNS"]),
            (dict(platform="웹사이트", title="네이버페이 증정", prize="카카오톡 선물하기"), []),
            (dict(platform="네이버폼", steps="인스타그램 팔로우 → 폼 제출"), ["인스타그램", "네이버폼"]),
            (dict(platform="웹사이트", url="https://forms.gle/abc123"), ["구글폼"]),
            (dict(platform="", steps="카카오톡 채널 추가", directUrl="https://notx.com/a"), ["카카오"]),
            (dict(platform="웹사이트", details="공식 유튜브 채널 운영 중. 문의는 전화로."), []),
            (dict(platform="웹사이트", relatedLinks=[["페이스북", "https://www.facebook.com/brand"]]), ["페이스북"]),
        ]
        self.assertEqual(names(*(c[0] for c in cases)), [c[1] for c in cases])

    @unittest.skipUnless(shutil.which("node"), "Requires Node.js")
    def test_web_results_are_due_by_the_app_rule(self):
        def event(key, state="entered", **dates):
            return dict(dict(id=key, state=state), **dates)
        events = [event("future", announcement="2027-01-05"), event("today", announcement="2026-12-22"),
                  event("past", announcement="2026-12-20"), event("old", end="2026-12-08"),
                  event("recent", end="2026-12-09"), event("open", "open", announcement="2026-12-01"),
                  event("won", "won", announcement="2026-12-01"), event("undated")]
        code = ("const fs=require('fs');const src=fs.readFileSync("
                "'cloud_survey/survey-release/static/survey-platforms.js','utf8');"
                "const A=new Function(src+';return AppLook')();"
                "console.log(A.due(JSON.parse(process.argv[1]),'2026-12-22').map(e=>e.id).join())")
        out = subprocess.run(["node", "-e", code, json.dumps(events)], cwd=ROOT, check=True, capture_output=True,
                             encoding="utf-8").stdout
        self.assertEqual(out.strip(), "old,past,today")


if __name__ == "__main__":
    unittest.main()
