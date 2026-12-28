"""Run with python -m unittest. No Kakao account, key or network needed."""
from datetime import datetime
import unittest

from collect import KST
import alert_rules as rules

NOW = dict(choices=["new", "watch", "deadline", "result"], enabled=True)
TUESDAY, SATURDAY = datetime(2026, 12, 22, 9, 5, tzinfo=KST), datetime(2026, 12, 26, 9, 5, tzinfo=KST)


def ask(text, **changes):
    found = rules.understand(text, dict(NOW, **changes))
    return found["kind"], found["change"]


class TestAlertRules(unittest.TestCase):
    def test_older_settings_keep_the_old_schedule(self):
        self.assertEqual(rules.view({}), dict(hours=list(range(9, 22)), weekend=True))
        for hour in range(24):
            self.assertEqual(rules.due({}, TUESDAY.replace(hour=hour)), 9 <= hour <= 21, hour)

    def test_chosen_hours(self):
        once = dict(hours=[9])
        self.assertTrue(rules.due(once, TUESDAY))
        self.assertFalse(rules.due(once, TUESDAY.replace(hour=8)))
        self.assertFalse(rules.due(dict(once, slot="2026-12-22T09"), TUESDAY.replace(hour=10)))
        # A missed run is made up for soon after, but never late at night.
        self.assertTrue(rules.due(once, TUESDAY.replace(hour=11)))
        self.assertFalse(rules.due(once, TUESDAY.replace(hour=12)))
        self.assertFalse(rules.due(dict(hours=[21]), TUESDAY.replace(hour=22)))
        self.assertFalse(rules.due(dict(once, weekend=False), SATURDAY))
        self.assertTrue(rules.due(once, SATURDAY))

    def test_reject_bad_fields(self):
        self.assertEqual(rules.chosen(dict(hours=[18, 9], weekend=False)), dict(hours=[9, 18], weekend=False))
        self.assertEqual(rules.chosen({}), {})
        for fields in (dict(hours=[]), dict(hours=[24]), dict(hours=[9, 9]), dict(hours=["9"]), dict(hours=[True]),
                       dict(hours="9"), dict(weekend="no"), dict(weekend=1)):
            with self.assertRaises(ValueError, msg=fields):
                rules.chosen(fields)

    def test_digest(self):
        def row(**changes):
            return dict(dict(seq=1, state="open", end="2026-12-31", until="", announcement="", watch=False), **changes)
        rows = [row(seq=9, watch=True), row(end="2026-12-22"), row(end="2026-12-23"), row(end="2026-12-23"),
                row(state="entered", announcement="2026-12-22"), row(state="entered", announcement="2026-12-20"),
                row(state="entered", announcement="2026-10-01"), row(state="won", announcement="2026-12-20")]
        c = dict(choices=list(rules.OPTIONS), cursor=5)
        text = rules.digest(c, rows, TUESDAY)
        for line in ("새 이벤트 1건", "관심 키워드 일치 1건", "오늘 마감 · 미응모 1건", "내일 마감 · 미응모 2건",
                     "오늘 발표 예정 1건", "발표 지남 · 결과 확인 1건"):
            self.assertIn(line, text)
        self.assertLessEqual(len(text), 200)
        # Daily parts go out once a day, and nothing at all is an empty message.
        self.assertNotIn("마감", rules.digest(dict(c, day="2026-12-22"), rows, TUESDAY))
        self.assertEqual(rules.digest(dict(c, choices=["check"]), rows[:2], TUESDAY), "")

    def test_times_in_words(self):
        for text, hours in (
                ("마감 알림 아침 9시만", [9]), ("아침 9시와 저녁 6시에만 알림 보내줘", [9, 18]),
                ("하루 두 번만 알림 줘", [9, 18]), ("저녁에 한 번만 알림", [19]), ("발표 알림 오후 3시로 바꿔줘", [15]),
                ("오전 8시부터 오후 10시까지 알림", list(range(8, 23))), ("9시부터 6시까지 알림 보내줘", list(range(9, 19))),
                ("밤 9시 이후엔 알림 보내지 마", list(range(9, 21))), ("밤에는 알림 보내지 마", list(range(9, 21))),
                ("13시 알림은 빼줘", [h for h in range(9, 22) if h != 13])):
            self.assertTrue(rules.is_alert(text), text)
            self.assertEqual(ask(text), ("options", dict(hours=hours)), text)
        self.assertEqual(ask("저녁 6시에도 알림 보내줘", hours=[9]), ("options", dict(hours=[9, 18])))
        self.assertEqual(ask("알림 매시간 보내줘", hours=[9]), ("options", dict(hours=rules.HOURLY)))

    def test_kinds_in_words(self):
        for text, choices in (
                ("신규 알림 꺼줘", ["watch", "deadline", "result"]), ("마감 알림만 받을래", ["deadline"]),
                ("결과 확인 알림 추가해줘", ["new", "watch", "deadline", "result", "check"]),
                ("신규는 끄고 내일 마감 알림은 켜줘", ["watch", "tomorrow", "deadline", "result"])):
            self.assertEqual(ask(text), ("options", dict(choices=choices)), text)

    def test_other_requests(self):
        self.assertEqual(ask("주말 알림 꺼줘"), ("options", dict(weekend=False)))
        self.assertEqual(ask("주말에도 알림 보내줘", weekend=False), ("options", dict(weekend=True)))
        self.assertEqual(ask("알림 꺼줘"), ("pause", {}))
        self.assertEqual(ask("알림 켜줘", enabled=False), ("resume", {}))
        self.assertEqual(ask("알림 테스트"), ("test", {}))
        self.assertEqual(ask("알림 상태"), ("status", {}))
        self.assertEqual(ask("신규 알림 꺼줘", choices=["new"]), ("pause", {}))
        # Not supported, so it must not quietly change every day.
        self.assertEqual(ask("주말에는 마감 알림만 보내줘"), ("unknown", {}))
        self.assertIn("이미", rules.understand("알림 매시간 보내줘", NOW)["reply"])
        self.assertIn("연결", rules.understand("알림 꺼줘", NOW, connected=False)["reply"])

    def test_event_searches_are_not_settings(self):
        for text in ("이번 주 마감 커피 쿠폰", "알림톡 이벤트 찾아줘", "알림장 앱 이벤트 받기", "주말 여행 이벤트"):
            self.assertFalse(rules.is_alert(text), text)

    def test_every_answer_is_a_valid_setting(self):
        words = ["마감", "신규", "밤에는", "주말", "9시", "오후 3시", "매시간", "만", "꺼줘", "켜줘", "말고", "부터", "25시", "0시"]
        for a in words:
            for b in words:
                for c in words:
                    found = rules.understand(f"알림 {a} {b} {c}", NOW)
                    rules.chosen(found["change"])
                    self.assertTrue(set(found["change"].get("choices", ["new"])) <= set(rules.OPTIONS))
                    self.assertNotEqual(found["change"].get("choices"), [])


if __name__ == "__main__":
    unittest.main()
