"""One payslip makes one notice, and the notice says which period it is for."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data.database import Database                # noqa: E402
from logic.hub import PayTimeHub                  # noqa: E402

NOW = datetime(2026, 11, 18, 9, 7)


def make_hub() -> PayTimeHub:
    db = Database(os.path.join(tempfile.mkdtemp(), "t.db"))
    db.init_schema()
    hub = PayTimeHub(db)
    hub.fixed_now = NOW
    db.insert("departments", {"name": "Ops", "color": "#0A8080"})
    db.insert("job_roles", {"title": "Clerk", "dept_id": 1})
    db.insert("locations", {"name": "HQ", "city": "Cairo"})
    db.insert("tax_brackets", {"from_cents": 0, "rate_pct": 0})
    db.insert("employees", {"code": "E1", "name": "Person 1", "email": "p1@x.example", "pin": "1234", "dept_id": 1,
                            "role_id": 1, "location_id": 1, "pay_type": "hourly", "rate_cents": 2000, "hired": "2026-01-05"})
    db.insert("pay_periods", {"label": "Nov 16 - Nov 29, 2026", "start_day": "2026-11-16",
                              "end_day": "2026-11-29", "pay_day": "2026-12-04"})
    return hub


class NoticeTests(unittest.TestCase):
    def test_notify_once_keeps_one_notice_per_link(self):
        hub = make_hub()
        hub.notify_once(1, "Your payslip is ready for Nov 16 - Nov 29, 2026", "#/e/pay/PS-AAA")
        hub.notify_once(1, "Your payslip is ready for Nov 16 - Nov 29, 2026", "#/e/pay/PS-AAA")
        self.assertEqual(len(hub.notifications(1)), 1)

    def test_a_different_payslip_still_gets_its_own_notice(self):
        hub = make_hub()
        hub.notify_once(1, "Your payslip is ready for P1", "#/e/pay/PS-AAA")
        hub.notify_once(1, "Your payslip is ready for P2", "#/e/pay/PS-BBB")
        self.assertEqual(len(hub.notifications(1)), 2)

    def test_paying_a_run_names_the_period_and_links_the_payslip(self):
        hub = make_hub()
        rid = hub.db.insert("payroll_runs", {"period_id": 1, "status": "approved", "created_at": "2026-11-18T09:00:00"})
        hub.db.insert("payslips", {"run_id": rid, "emp_id": 1, "code": "PS-TEST1"})
        hub.pay_run(rid)
        notes = hub.notifications(1)
        self.assertEqual(len(notes), 1)
        self.assertIn("Nov 16 - Nov 29, 2026", notes[0]["text"])
        self.assertEqual(notes[0]["link"], "#/e/pay/PS-TEST1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
