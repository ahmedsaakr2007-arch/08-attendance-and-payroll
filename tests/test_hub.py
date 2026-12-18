"""Rule tests for PayTime (R1-R20). Each test builds a small fresh database."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data.database import Database  # noqa: E402
from logic.exceptions import ValidationError  # noqa: E402
from logic.hub import PayTimeHub  # noqa: E402

NOW = datetime(2026, 11, 18, 9, 3)        # a Wednesday


def make_hub() -> PayTimeHub:
    db = Database(os.path.join(tempfile.mkdtemp(), "t.db"))
    db.init_schema()
    hub = PayTimeHub(db)
    hub.fixed_now = NOW
    db.insert("departments", {"name": "Ops", "color": "#0A8080"})
    db.insert("job_roles", {"title": "Clerk", "dept_id": 1})
    db.insert("locations", {"name": "HQ", "city": "Cairo"})
    for n, paid, acc in (("Vacation", 1, 10.0), ("Unpaid", 0, 0)):
        db.insert("time_off_types", {"name": n, "color": "#000000", "paid": paid, "accrual_hours_month": acc, "max_balance_hours": 20})
    for frm, pct in ((0, 0), (1_200_000, 10), (3_000_000, 20)):
        db.insert("tax_brackets", {"from_cents": frm, "rate_pct": pct})
    for i, (pt, rate) in enumerate((("hourly", 2000), ("salary", 5_200_000)), start=1):
        db.insert("employees", {"code": f"E{i}", "name": f"Person {i}", "email": f"p{i}@x.example", "pin": "1234", "dept_id": 1, "role_id": 1, "location_id": 1, "pay_type": pt, "rate_cents": rate, "hired": "2026-01-05"})
    hub.set_balance(1, 1, 16)
    db.insert("pay_periods", {"label": "P1", "start_day": "2026-11-02", "end_day": "2026-11-15", "pay_day": "2026-11-20"})
    db.insert("pay_periods", {"label": "P2", "start_day": "2026-11-16", "end_day": "2026-11-29", "pay_day": "2026-12-04"})
    return hub


def entry(hub: PayTimeHub, emp: int, day: str, start: str, end: str, brk: int = 30, status: str = "approved") -> int:
    return hub.db.insert("time_entries", {"emp_id": emp, "day": day, "clock_in": f"{day}T{start}", "clock_out": f"{day}T{end}", "break_min": brk, "status": status})


class KioskTests(unittest.TestCase):
    """The shared tablet types digits only; employee codes carry a letter."""

    def test_kiosk_finds_the_employee_from_digits_alone(self):
        from ui.api import build_routes

        hub = make_hub()
        kiosk = build_routes(hub)["/api/kiosk"]
        r = kiosk({}, {"code": "1", "pin": "1234"})
        self.assertEqual(r["name"], "Person 1")
        self.assertEqual(r["action"], "in")

    def test_kiosk_still_takes_the_full_code(self):
        from ui.api import build_routes

        hub = make_hub()
        kiosk = build_routes(hub)["/api/kiosk"]
        kiosk({}, {"code": "1", "pin": "1234"})
        r = kiosk({}, {"code": "E1", "pin": "1234"})
        self.assertEqual(r["action"], "out")


class ClockTests(unittest.TestCase):
    def test_r1_one_open_clock_in(self):
        hub = make_hub()
        hub.clock_in(1)
        with self.assertRaises(ValidationError) as ctx:
            hub.clock_in(1)
        self.assertEqual(ctx.exception.rule, "R1")

    def test_r2_clock_out_after_clock_in_and_r8_rounding(self):
        hub = make_hub()
        r = hub.clock_in(1)
        self.assertEqual(r["at"], "2026-11-18T09:05")                      # 09:03 rounds to 09:05
        hub.fixed_now = datetime(2026, 11, 18, 9, 4)
        out = hub.clock_out(1)
        self.assertGreater(out["at"], r["at"])

    def test_r3_auto_break(self):
        hub = make_hub()
        hub.clock_in(1)
        hub.fixed_now = datetime(2026, 11, 18, 17, 30)
        hub.clock_out(1)
        self.assertEqual(hub.db.value("SELECT break_min FROM time_entries"), 30)

    def test_r7_late_flag_uses_grace(self):
        hub = make_hub()
        hub.db.insert("shifts", {"emp_id": 1, "day": "2026-11-18", "start": "2026-11-18T08:30", "end": "2026-11-18T17:00"})
        self.assertEqual(hub.clock_in(1)["late_min"], 35)
        hub2 = make_hub()
        hub2.db.insert("shifts", {"emp_id": 1, "day": "2026-11-18", "start": "2026-11-18T08:55", "end": "2026-11-18T17:00"})
        self.assertEqual(hub2.clock_in(1)["late_min"], 0)

    def test_r9_locked_period(self):
        hub = make_hub()
        hub.db.run("UPDATE pay_periods SET status = 'approved' WHERE id = 1")
        with self.assertRaises(ValidationError) as ctx:
            hub.add_entry(1, "2026-11-10T09:00", "2026-11-10T17:00")
        self.assertEqual(ctx.exception.rule, "R9")

    def test_manual_entry_overlap(self):
        hub = make_hub()
        hub.add_entry(1, "2026-11-10T09:00", "2026-11-10T17:00")
        with self.assertRaises(ValidationError):
            hub.add_entry(1, "2026-11-10T16:00", "2026-11-10T18:00")


class HoursTests(unittest.TestCase):
    def test_r4_daily_overtime(self):
        hub = make_hub()
        entry(hub, 1, "2026-11-03", "08:00", "18:30")                     # 10 h worked
        h = hub.split_hours(1, "2026-11-02", "2026-11-15")
        self.assertEqual((h["regular"], h["ot"], h["dt"]), (8.0, 2.0, 0.0))

    def test_r4_weekly_overtime_no_double_count(self):
        hub = make_hub()
        for d in ("02", "03", "04", "05", "06"):
            entry(hub, 1, f"2026-11-{d}", "08:00", "17:30")                # 9 h a day = 45 h
        h = hub.split_hours(1, "2026-11-02", "2026-11-08")
        self.assertEqual(h["regular"], 40.0)
        self.assertEqual(h["ot"], 5.0)

    def test_r5_double_time(self):
        hub = make_hub()
        entry(hub, 1, "2026-11-03", "06:00", "20:30")                     # 14 h worked
        h = hub.split_hours(1, "2026-11-02", "2026-11-15")
        self.assertEqual((h["regular"], h["ot"], h["dt"]), (8.0, 4.0, 2.0))

    def test_r6_holiday_worked(self):
        hub = make_hub()
        hub.db.insert("holidays", {"day": "2026-11-10", "name": "Test day", "paid": 1})
        entry(hub, 1, "2026-11-10", "09:00", "17:30")
        h = hub.split_hours(1, "2026-11-02", "2026-11-15")
        self.assertEqual((h["holiday"], h["regular"]), (8.0, 0.0))


class TimeOffTests(unittest.TestCase):
    def test_r11_needs_balance(self):
        hub = make_hub()
        with self.assertRaises(ValidationError) as ctx:
            hub.request_off(1, 1, "2026-12-07", "2026-12-11", "trip")      # 40 h asked, 16 h held
        self.assertEqual(ctx.exception.rule, "R11")
        hub.request_off(1, 2, "2026-12-07", "2026-12-11")                 # unpaid is exempt

    def test_r12_no_overlap(self):
        hub = make_hub()
        hub.request_off(1, 1, "2026-12-07", "2026-12-08")
        with self.assertRaises(ValidationError) as ctx:
            hub.request_off(1, 1, "2026-12-08", "2026-12-09")
        self.assertEqual(ctx.exception.rule, "R12")

    def test_approval_takes_balance_and_cancel_returns_it(self):
        hub = make_hub()
        rid = hub.request_off(1, 1, "2026-12-07", "2026-12-08")
        hub.decide(rid, True)
        self.assertEqual(hub.db.value("SELECT hours FROM time_off_balances WHERE emp_id = 1 AND type_id = 1"), 0.0)
        hub.cancel(rid)
        self.assertEqual(hub.db.value("SELECT hours FROM time_off_balances WHERE emp_id = 1 AND type_id = 1"), 16.0)

    def test_r13_accrual_once_per_month_and_capped(self):
        hub = make_hub()
        hub.accrue("2026-11")
        self.assertEqual(hub.db.value("SELECT hours FROM time_off_balances WHERE emp_id = 1 AND type_id = 1"), 20.0)   # 16 + 10, capped at 20
        self.assertEqual(hub.accrue("2026-11"), 0)


class PayTests(unittest.TestCase):
    def test_r14_progressive_tax(self):
        hub = make_hub()
        self.assertEqual(hub.tax_on_annual(1_000_000), 0)
        self.assertEqual(hub.tax_on_annual(2_000_000), 80_000)            # 10% of 8,000.00
        self.assertEqual(hub.tax_on_annual(4_000_000), 180_000 + 200_000)  # 10% of 18,000 + 20% of 10,000

    def test_hourly_pay_lines(self):
        hub = make_hub()
        entry(hub, 1, "2026-11-03", "08:00", "18:30")
        c = hub.calc(hub.emp(1), hub.db.row("SELECT * FROM pay_periods WHERE id = 1") or {})
        labels = {l["label"]: l["amount_cents"] for l in c["lines"]}
        self.assertEqual(labels["Regular hours"], 8 * 2000)
        self.assertEqual(labels["Overtime (1.5x)"], 2 * 3000)
        self.assertEqual(c["net_cents"], c["gross_cents"] - c["tax_cents"] - c["social_cents"])    # R18

    def test_r15_social_insurance(self):
        hub = make_hub()
        c = hub.calc(hub.emp(2), hub.db.row("SELECT * FROM pay_periods WHERE id = 1") or {})
        self.assertEqual(c["gross_cents"], 5_200_000 // 26)
        self.assertEqual(c["social_cents"], round(c["gross_cents"] * 0.11))

    def test_r16_r17_benefits_pretax(self):
        hub = make_hub()
        hub.db.insert("benefit_plans", {"name": "Health", "kind": "health", "employee_cents": 5000, "employer_cents": 10000, "pretax": 1, "pct": 0, "match_pct": 0})
        hub.db.insert("benefit_plans", {"name": "Retire", "kind": "retirement", "employee_cents": 0, "employer_cents": 0, "pretax": 1, "pct": 0, "match_pct": 4})
        hub.enroll(2, 1)
        hub.enroll(2, 2, 6)
        c = hub.calc(hub.emp(2), hub.db.row("SELECT * FROM pay_periods WHERE id = 1") or {})
        self.assertEqual(c["pretax_cents"], 5000 + round(c["gross_cents"] * 0.06))
        match = next(l for l in c["lines"] if l["label"] == "Retire match")
        self.assertEqual(match["amount_cents"], round(c["gross_cents"] * 0.04))
        with self.assertRaises(ValidationError):
            hub.enroll(2, 2, 40)

    def test_r18_deductions_never_make_net_negative(self):
        hub = make_hub()
        hub.add_adjustment(2, 1, "advance", "Big advance", 99_999_999)
        c = hub.calc(hub.emp(2), hub.db.row("SELECT * FROM pay_periods WHERE id = 1") or {})
        self.assertEqual(c["net_cents"], 0)
        self.assertGreater(c["shortfall_cents"], 0)

    def test_r20_salary_prorated_for_unpaid_leave_and_new_hire(self):
        hub = make_hub()
        hub.request_off(2, 2, "2026-11-03", "2026-11-04")
        hub.db.run("UPDATE time_off_requests SET status = 'approved'")
        c = hub.calc(hub.emp(2), hub.db.row("SELECT * FROM pay_periods WHERE id = 1") or {})
        self.assertEqual(c["lines"][0]["amount_cents"], round(5_200_000 / 26 * 8 / 10))
        hub.db.run("UPDATE employees SET hired = '2026-11-09' WHERE id = 2")
        hub.db.run("UPDATE time_off_requests SET status = 'cancelled'")
        c2 = hub.calc(hub.emp(2), hub.db.row("SELECT * FROM pay_periods WHERE id = 1") or {})
        self.assertEqual(c2["lines"][0]["amount_cents"], round(5_200_000 / 26 * 5 / 10))

    def test_r10_r19_run_lifecycle(self):
        hub = make_hub()
        entry(hub, 1, "2026-11-03", "09:00", "17:30", status="pending")
        rid = hub.create_run(1)
        with self.assertRaises(ValidationError) as ctx:
            hub.approve_run(rid)
        self.assertEqual(ctx.exception.rule, "R10")
        hub.approve_all_pending("2026-11-02", "2026-11-15")
        with self.assertRaises(ValidationError):
            hub.pay_run(rid)                                               # must be approved first
        hub.approve_run(rid)
        self.assertEqual(hub.db.value("SELECT status FROM pay_periods WHERE id = 1"), "approved")
        with self.assertRaises(ValidationError):
            hub.add_adjustment(1, 1, "bonus", "Late", 1000)               # R9: locked
        with self.assertRaises(ValidationError):
            hub.recalc_run(rid)
        hub.pay_run(rid)
        self.assertEqual(hub.db.value("SELECT status FROM payroll_runs WHERE id = ?", [rid]), "paid")
        with self.assertRaises(ValidationError):
            hub.reopen_period(1)
        with self.assertRaises(ValidationError):
            hub.delete_run(rid)

    def test_totals_add_up(self):
        hub = make_hub()
        entry(hub, 1, "2026-11-03", "09:00", "17:30")
        rid = hub.create_run(1)
        d = hub.run_detail(rid)
        self.assertEqual(d["run"]["gross_cents"], sum(s["gross_cents"] for s in d["payslips"]))
        self.assertEqual(d["run"]["net_cents"], sum(s["net_cents"] for s in d["payslips"]))


class PeopleTests(unittest.TestCase):
    def test_save_employee_validation(self):
        hub = make_hub()
        base = {"name": "New Person", "email": "new@x.example", "dept_id": 1, "role_id": 1, "location_id": 1, "pay_type": "hourly", "rate_cents": 1800, "hired": "2026-11-01"}
        eid = hub.save_employee(base)
        self.assertGreater(eid, 2)
        with self.assertRaises(ValidationError):
            hub.save_employee({**base, "email": "p1@x.example"})            # duplicate email
        with self.assertRaises(ValidationError):
            hub.save_employee({**base, "email": "bad"})
        with self.assertRaises(ValidationError):
            hub.save_employee({**base, "email": "z@x.example", "rate_cents": 0})

    def test_terminate_needs_closed_clock(self):
        hub = make_hub()
        hub.clock_in(1)
        with self.assertRaises(ValidationError):
            hub.terminate(1, "2026-11-18")


class SeedTests(unittest.TestCase):
    def test_seed_builds_a_full_company(self):
        from data.seed import seed
        path = os.path.join(tempfile.mkdtemp(), "s.db")
        seed(path)
        hub = PayTimeHub(Database(path))
        self.assertGreaterEqual(len(hub.employees()), 30)
        self.assertGreaterEqual(len(hub.runs()), 6)
        self.assertTrue(hub.dashboard()["next"])
        hub.db.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
