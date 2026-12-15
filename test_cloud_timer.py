import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from cloud_timer import main, next_timer, refresh_due


class TimerTests(unittest.TestCase):
    now = datetime(2026, 12, 15, 10, tzinfo=timezone.utc)

    def feed(self, minutes=15, ok=True):
        return {"date": "2026-12-15", "ok": ok, "checked_at": (self.now - timedelta(minutes=minutes)).isoformat()}

    def test_stale_and_fresh(self):
        self.assertTrue(refresh_due(self.now, self.feed(), []))
        self.assertFalse(refresh_due(self.now, self.feed(5), []))

    def test_busy_and_recent(self):
        for status, minutes in [("in_progress", 18), ("queued", 15), ("completed", 9)]:
            runs = [{"status": status, "created_at": self.feed(minutes)["checked_at"]}]
            self.assertFalse(refresh_due(self.now, self.feed(20), runs))

    def test_refusal_cooldown(self):
        for minutes in [30, 62]:
            feed = dict(self.feed(minutes, False), days=[{"detail": "Access denied"}])
            self.assertEqual(refresh_due(self.now, feed, []), minutes >= 60)

    def test_days_off(self):
        for delta in (1, 2):
            now = self.now - timedelta(days=delta)
            self.assertFalse(refresh_due(now, self.feed(), []))
            self.assertEqual(next_timer(now), "trevor-12h")
        self.assertEqual(next_timer(self.now), "trevor-15m")

    def test_london_midnight(self):
        now = datetime(2026, 6, 1, 23, 1, tzinfo=timezone.utc)
        self.assertTrue(refresh_due(now, self.feed(), []))

    @patch.dict("os.environ", GITHUB_RUN_ID="42", TIMER="trevor-15m")
    @patch("cloud_timer.gh")
    def test_missing_wait_stops_chain(self, gh):
        import json
        gh.return_value = json.dumps({"created_at": datetime.now(timezone.utc).isoformat()})
        with self.assertRaises(RuntimeError):
            main()
        self.assertEqual(gh.call_count, 1)

    @patch.dict("os.environ", GITHUB_RUN_ID="42", TIMER="start")
    @patch("cloud_timer.runs", return_value=[{"id": 19, "status": "waiting", "display_title": "Cloud backup (trevor-15m)"}])
    @patch("cloud_timer.gh")
    def test_watchdog_does_not_duplicate_timer(self, gh, runs):
        main()
        gh.assert_not_called()
