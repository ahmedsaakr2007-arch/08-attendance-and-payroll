"""Tests for the pay rules set in Settings and for scheduled versus actual hours."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data.database import Database                # noqa: E402
from logic.core import DEFAULT_RULES              # noqa: E402
from logic.exceptions import ValidationError      # noqa: E402
from logic.hub import PayTimeHub                  # noqa: E402

NOW = datetime(2026, 11, 18, 9, 7)                # a Wednesday


def make_hub() -> PayTimeHub:
    db = Database(os.path.join(tempfile.mkdtemp(), "t.db"))
    db.init_schema()
    hub = PayTimeHub(db)
    hub.fixed_now = NOW
    db.insert("departments", {"name": "Ops", "color": "#0A8080"})
    db.insert("job_roles", {"title": "Clerk", "dept_id": 1})
    db.insert("locations", {"name": "HQ", "city": "Cairo"})
    db.insert("tax_brackets", {"from_cents": 0, "rate_pct": 0})
    db.insert("employees", {"code": "E1", "name": "Person 1", "email": "p1@x.example", "pin": "1234", "dept_id": 1, "role_id": 1,
                            "location_id": 1, "pay_type": "hourly", "rate_cents": 2000, "hired": "2026-01-05"})
    db.insert("pay_periods", {"label": "P2", "start_day": "2026-11-16", "end_day": "2026-11-29", "pay_day": "2026-12-04"})
    return hub


def entry(hub: PayTimeHub, day: str, start: str, end: str, brk: int = 0) -> int:
    return hub.db.insert("time_entries", {"emp_id": 1, "day": day, "clock_in": f"{day}T{start}", "clock_out": f"{day}T{end}",
                                          "break_min": brk, "status": "approved"})


class RuleSettingTests(unittest.TestCase):
    def test_defaults_are_the_documented_rules(self):
        hub = make_hub()
        self.assertEqual(hub.rules(), DEFAULT_RULES)

    def test_saved_rules_drive_overtime(self):
        hub = make_hub()
        entry(hub, "2026-11-17", "08:00", "18:00")           # 10 hours, no break
        self.assertEqual(hub.split_hours(1, "2026-11-16", "2026-11-29")["ot"], 2.0)
        hub.save_settings({"daily_ot": 6})
        self.assertEqual(hub.split_hours(1, "2026-11-16", "2026-11-29")["ot"], 4.0)
        self.assertEqual(hub.rules()["daily_ot"], 6.0)

    def test_saved_rules_drive_the_late_flag(self):
        hub = make_hub()
        hub.save_shift(1, "2026-11-18", "2026-11-18T09:00", "2026-11-18T17:00")
        self.assertEqual(hub.clock_in(1)["late_min"], 0)        # 09:07 rounds to 09:05, inside the 10 minute grace
        hub.db.run("DELETE FROM time_entries")
        hub.save_settings({"grace_min": 2})
        self.assertEqual(hub.clock_in(1)["late_min"], 5)

    def test_out_of_range_rule_is_refused(self):
        hub = make_hub()
        with self.assertRaises(ValidationError):
            hub.save_settings({"grace_min": 500})
        with self.assertRaises(ValidationError):
            hub.save_settings({"daily_ot": "eight"})
        self.assertEqual(hub.rules()["grace_min"], 10.0)

    def test_double_time_must_start_after_daily_overtime(self):
        hub = make_hub()
        with self.assertRaises(ValidationError):
            hub.save_settings({"daily_ot": 10, "daily_dt": 8})

    def test_settings_survive_a_reopen(self):
        hub = make_hub()
        hub.save_settings({"weekly_ot": 35})
        again = PayTimeHub(hub.db)
        self.assertEqual(again.rules()["weekly_ot"], 35.0)


class ScheduledVersusActualTests(unittest.TestCase):
    def test_entry_carries_the_shift_and_the_difference(self):
        hub = make_hub()
        hub.save_shift(1, "2026-11-17", "2026-11-17T09:00", "2026-11-17T17:00")
        entry(hub, "2026-11-17", "09:15", "16:30", brk=30)
        row = hub.entries(1, "2026-11-16", "2026-11-29")[0]
        self.assertEqual(row["sched_start"], "2026-11-17T09:00")
        self.assertEqual(row["sched_min"], 480)
        self.assertEqual(row["minutes"], 405)          # 7h15 minus the 30 minute break
        self.assertEqual(row["diff_min"], -75)
        self.assertEqual(row["in_diff"], 15)

    def test_entry_without_a_shift_has_no_difference(self):
        hub = make_hub()
        entry(hub, "2026-11-17", "09:00", "17:00")
        row = hub.entries(1, "2026-11-16", "2026-11-29")[0]
        self.assertIsNone(row["sched_start"])
        self.assertIsNone(row["diff_min"])


if __name__ == "__main__":
    unittest.main()
