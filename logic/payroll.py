"""Payroll: pay periods, the pay calculation, runs, payslips, adjustments and benefits."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from logic.core import (DT_MULT, EMPLOYER_SOCIAL_PCT, HOLIDAY_MULT, HOLIDAY_PAID_H, OT_MULT, PERIODS_PER_YEAR, SOCIAL_CAP_CENTS, SOCIAL_PCT, STD_DAY_H, Base)


class Payroll(Base):
    # ------------------------------------------------------------ periods
    def periods(self) -> list[dict[str, Any]]:
        rows = self.db.rows("SELECT p.*, r.id AS run_id, r.status AS run_status, r.gross_cents, r.net_cents FROM pay_periods p LEFT JOIN payroll_runs r ON r.period_id = p.id ORDER BY p.start_day DESC")
        today = self.today()
        for p in rows:
            p["current"] = p["start_day"] <= today <= p["end_day"]
            p["pending_entries"] = int(self.db.value("SELECT COUNT(*) FROM time_entries WHERE day BETWEEN ? AND ? AND (status = 'pending' OR clock_out IS NULL)", [p["start_day"], p["end_day"]], 0))
        return rows

    def create_period(self, start: str, end: str, pay_day: str, label: str = "") -> int:
        s, e = self.parse_day(start), self.parse_day(end)
        self.need(e > s, "The period must end after it starts.")
        self.need(self.parse_day(pay_day) >= e, "Pay day cannot be before the period ends.")
        clash = self.db.value("SELECT 1 FROM pay_periods WHERE start_day <= ? AND end_day >= ?", [end, start], 0)
        self.need(not clash, "This period overlaps another pay period.")
        return self.db.insert("pay_periods", {"label": label or f"{s.strftime('%b %d')} - {e.strftime('%b %d, %Y')}", "start_day": start, "end_day": end, "pay_day": pay_day})

    def next_period(self) -> int:
        last = self.db.row("SELECT * FROM pay_periods ORDER BY end_day DESC LIMIT 1")
        start = (self.parse_day(last["end_day"]) + timedelta(days=1)) if last else self.now().date() - timedelta(days=self.now().date().weekday())
        end = start + timedelta(days=13)
        return self.create_period(start.isoformat(), end.isoformat(), (end + timedelta(days=5)).isoformat())

    def reopen_period(self, period_id: int) -> None:
        p = self.db.row("SELECT * FROM pay_periods WHERE id = ?", [period_id])
        self.need(p is not None, "Pay period not found.")
        assert p is not None
        self.need(p["status"] != "paid", "A paid period cannot be reopened.", "R19")
        self.db.run("UPDATE pay_periods SET status = 'open' WHERE id = ?", [period_id])
        self.db.run("UPDATE payroll_runs SET status = 'draft', approved_at = NULL WHERE period_id = ?", [period_id])
        self.log("Admin", "Pay period reopened", p["label"])

    # ------------------------------------------------------------ tax
    def tax_on_annual(self, annual: int) -> int:
        """R14: progressive income tax on an annual taxable amount (cents)."""
        rows = self.db.rows("SELECT from_cents, rate_pct FROM tax_brackets ORDER BY from_cents")
        tax = 0.0
        for i, b in enumerate(rows):
            top = rows[i + 1]["from_cents"] if i + 1 < len(rows) else None
            if annual <= b["from_cents"]:
                break
            part = (min(annual, top) if top is not None else annual) - b["from_cents"]
            tax += part * b["rate_pct"] / 100
        return int(round(tax))

    # ------------------------------------------------------------ the pay calculation
    def leave_days_in(self, emp_id: int, start: str, end: str) -> tuple[float, float]:
        """Working days of approved paid and unpaid leave inside a range (holidays are not counted twice)."""
        hol = self.holiday_days(start, end)
        paid = unpaid = 0.0
        for l in self.db.rows("SELECT l.start_day, l.end_day, l.hours, t.paid FROM time_off_requests l JOIN time_off_types t ON t.id = l.type_id WHERE l.emp_id = ? AND l.status = 'approved' AND l.start_day <= ? AND l.end_day >= ?", [emp_id, end, start]):
            days = [d for d in self.working_days(max(l["start_day"], start), min(l["end_day"], end)) if d not in hol]
            if l["paid"]:
                paid += len(days)
            else:
                unpaid += len(days)
        return paid, unpaid

    def calc(self, emp: dict[str, Any], period: dict[str, Any]) -> dict[str, Any]:
        """Work out one payslip (nothing is saved). Returns hours, lines and totals in cents."""
        start, end = period["start_day"], period["end_day"]
        rate = int(emp["rate_cents"])
        lines: list[dict[str, Any]] = []
        rules = self.rules()
        hours = self.split_hours(emp["id"], start, end)
        paid_days, unpaid_days = self.leave_days_in(emp["id"], start, end)

        def add(kind: str, label: str, qty: float, unit: int, amount: int) -> None:
            lines.append({"kind": kind, "label": label, "qty": round(qty, 2), "rate_cents": unit, "amount_cents": int(amount)})

        pto_h = 0.0
        holiday_h = hours["holiday"]
        if emp["pay_type"] == "hourly":
            if hours["regular"]:
                add("earning", "Regular hours", hours["regular"], rate, round(hours["regular"] * rate))
            if hours["ot"]:
                add("earning", f"Overtime ({rules['ot_mult']:g}x)", hours["ot"], round(rate * rules["ot_mult"]), round(hours["ot"] * rate * rules["ot_mult"]))
            if hours["dt"]:
                add("earning", f"Double time ({rules['dt_mult']:g}x)", hours["dt"], round(rate * rules["dt_mult"]), round(hours["dt"] * rate * rules["dt_mult"]))
            if holiday_h:
                add("earning", f"Holiday worked ({rules['holiday_mult']:g}x)", holiday_h, round(rate * rules["holiday_mult"]), round(holiday_h * rate * rules["holiday_mult"]))
            worked_days = {r["day"] for r in self.db.rows("SELECT day FROM time_entries WHERE emp_id = ? AND day BETWEEN ? AND ? AND status != 'rejected'", [emp["id"], start, end])}
            lo = max(start, emp["hired"])
            hol_unworked = [d for d in sorted(self.holiday_days(lo, end)) if d not in worked_days and self.parse_day(d).weekday() < 5]
            if hol_unworked:
                add("earning", "Paid holiday", len(hol_unworked) * HOLIDAY_PAID_H, rate, round(len(hol_unworked) * HOLIDAY_PAID_H * rate))
            if paid_days:
                pto_h = paid_days * STD_DAY_H
                add("earning", "Paid time off", pto_h, rate, round(pto_h * rate))
        else:
            wd = self.working_days(start, end)
            eligible = [d for d in wd if d >= emp["hired"] and (not emp["terminated"] or d <= emp["terminated"])]
            base = rate / PERIODS_PER_YEAR
            share = max(0.0, len(eligible) - unpaid_days) / max(1, len(wd))              # R20
            label = "Salary" if share >= 0.999 else f"Salary (prorated {share * 100:.0f}%)"
            add("earning", label, 1, int(round(base)), round(base * share))
            pto_h = paid_days * STD_DAY_H
        for a in self.db.rows("SELECT * FROM adjustments WHERE emp_id = ? AND period_id = ? ORDER BY id", [emp["id"], period["id"]]):
            if a["kind"] == "bonus":
                add("earning", f"Bonus: {a['label']}", 1, a["amount_cents"], a["amount_cents"])
        taxable_earn = sum(l["amount_cents"] for l in lines if l["kind"] == "earning")
        reimb = 0
        for a in self.db.rows("SELECT * FROM adjustments WHERE emp_id = ? AND period_id = ? AND kind = 'reimbursement'", [emp["id"], period["id"]]):
            add("earning", f"Reimbursement: {a['label']}", 1, a["amount_cents"], a["amount_cents"])
            reimb += a["amount_cents"]
        gross = taxable_earn + reimb
        # pre-tax benefits (R16, R17)
        pretax = 0
        employer_extra = 0
        for en in self.db.rows("SELECT en.pct, p.* FROM enrollments en JOIN benefit_plans p ON p.id = en.plan_id WHERE en.emp_id = ?", [emp["id"]]):
            if en["kind"] == "retirement":
                mine = round(taxable_earn * en["pct"] / 100)
                match = round(taxable_earn * min(en["pct"], en["match_pct"]) / 100)
                add("pretax", f"{en['name']} ({en['pct']:g}%)", en["pct"], 0, mine)
                add("employer", f"{en['name']} match", min(en["pct"], en["match_pct"]), 0, match)
                pretax += mine
                employer_extra += match
            else:
                if en["employee_cents"]:
                    add("pretax" if en["pretax"] else "deduction", en["name"], 1, en["employee_cents"], en["employee_cents"])
                    pretax += en["employee_cents"] if en["pretax"] else 0
                if en["employer_cents"]:
                    add("employer", f"{en['name']} (employer share)", 1, en["employer_cents"], en["employer_cents"])
                    employer_extra += en["employer_cents"]
        pretax = min(pretax, taxable_earn)
        taxable = max(0, taxable_earn - pretax)
        tax = int(round(self.tax_on_annual(taxable * PERIODS_PER_YEAR) / PERIODS_PER_YEAR))
        social = int(round(min(taxable_earn, SOCIAL_CAP_CENTS) * rules["social_pct"] / 100))
        social_emp = int(round(min(taxable_earn, SOCIAL_CAP_CENTS) * rules["employer_social_pct"] / 100))
        if tax:
            add("tax", "Income tax", 1, 0, tax)
        if social:
            add("tax", f"Social insurance ({rules['social_pct']:g}%)", 1, 0, social)
        other = 0
        for a in self.db.rows("SELECT * FROM adjustments WHERE emp_id = ? AND period_id = ? AND kind IN ('deduction', 'advance')", [emp["id"], period["id"]]):
            other += a["amount_cents"]
        non_pretax_plans = sum(l["amount_cents"] for l in lines if l["kind"] == "deduction")
        room = max(0, gross - pretax - tax - social - non_pretax_plans)               # R18
        other_taken = min(other, room)
        for a in self.db.rows("SELECT * FROM adjustments WHERE emp_id = ? AND period_id = ? AND kind IN ('deduction', 'advance')", [emp["id"], period["id"]]):
            amt = min(a["amount_cents"], room)
            if amt > 0:
                add("deduction", ("Advance: " if a["kind"] == "advance" else "Deduction: ") + a["label"], 1, a["amount_cents"], amt)
                room -= amt
        add("employer", f"Employer social insurance ({rules['employer_social_pct']:g}%)", 1, 0, social_emp)
        deductions = tax + social + non_pretax_plans + other_taken
        net = max(0, gross - pretax - deductions)
        return {"emp": emp, "regular_hours": hours["regular"], "ot_hours": hours["ot"], "dt_hours": hours["dt"], "holiday_hours": holiday_h, "pto_hours": pto_h, "lines": lines,
                "gross_cents": gross, "pretax_cents": pretax, "tax_cents": tax, "social_cents": social, "other_deductions_cents": non_pretax_plans + other_taken, "net_cents": net,
                "employer_cents": social_emp + employer_extra, "total_hours": hours["total"], "shortfall_cents": other - other_taken}

    def eligible(self, period: dict[str, Any]) -> list[dict[str, Any]]:
        return self.db.rows("SELECT * FROM employees WHERE hired <= ? AND (terminated IS NULL OR terminated >= ?) ORDER BY name", [period["end_day"], period["start_day"]])

    def preview(self, period_id: int) -> dict[str, Any]:
        period = self.db.row("SELECT * FROM pay_periods WHERE id = ?", [period_id])
        self.need(period is not None, "Pay period not found.")
        assert period is not None
        rows = []
        for e in self.eligible(period):
            c = self.calc(e, period)
            rows.append({"emp_id": e["id"], "name": e["name"], "code": e["code"], "pay_type": e["pay_type"], "hours": c["total_hours"], "ot_hours": c["ot_hours"] + c["dt_hours"], "gross_cents": c["gross_cents"],
                         "deductions_cents": c["gross_cents"] - c["net_cents"], "net_cents": c["net_cents"], "employer_cents": c["employer_cents"]})
        issues = self.run_issues(period)
        return {"period": period, "rows": rows, "issues": issues, "totals": {"gross": sum(r["gross_cents"] for r in rows), "net": sum(r["net_cents"] for r in rows), "employer": sum(r["employer_cents"] for r in rows),
                                                                                 "cost": sum(r["gross_cents"] + r["employer_cents"] for r in rows), "people": len(rows)}}

    def run_issues(self, period: dict[str, Any]) -> dict[str, Any]:
        pend = self.db.rows("SELECT t.id, e.name, t.day FROM time_entries t JOIN employees e ON e.id = t.emp_id WHERE t.day BETWEEN ? AND ? AND t.status = 'pending' AND t.clock_out IS NOT NULL ORDER BY t.day", [period["start_day"], period["end_day"]])
        opened = self.db.rows("SELECT t.id, e.name, t.day FROM time_entries t JOIN employees e ON e.id = t.emp_id WHERE t.day BETWEEN ? AND ? AND t.clock_out IS NULL", [period["start_day"], period["end_day"]])
        leave = int(self.db.value("SELECT COUNT(*) FROM time_off_requests WHERE status = 'pending' AND start_day <= ? AND end_day >= ?", [period["end_day"], period["start_day"]], 0))
        return {"pending": pend, "open": opened, "pending_leave": leave}

    # ------------------------------------------------------------ runs
    def runs(self) -> list[dict[str, Any]]:
        return self.db.rows("SELECT r.*, p.label, p.start_day, p.end_day, p.pay_day, (SELECT COUNT(*) FROM payslips s WHERE s.run_id = r.id) AS people FROM payroll_runs r JOIN pay_periods p ON p.id = r.period_id ORDER BY p.start_day DESC")

    def _fill_run(self, run_id: int, period: dict[str, Any]) -> None:
        gross = ded = net = cost = 0
        for e in self.eligible(period):
            c = self.calc(e, period)
            if c["gross_cents"] <= 0 and c["total_hours"] <= 0:
                continue
            sid = self.db.insert("payslips", {"run_id": run_id, "emp_id": e["id"], "code": self.new_code("PS-", "payslips"), "regular_hours": c["regular_hours"], "ot_hours": c["ot_hours"], "dt_hours": c["dt_hours"],
                                              "holiday_hours": c["holiday_hours"], "pto_hours": c["pto_hours"], "gross_cents": c["gross_cents"], "pretax_cents": c["pretax_cents"], "tax_cents": c["tax_cents"],
                                              "social_cents": c["social_cents"], "other_deductions_cents": c["other_deductions_cents"], "net_cents": c["net_cents"], "employer_cents": c["employer_cents"]})
            for l in c["lines"]:
                self.db.insert("payslip_lines", {"payslip_id": sid, **l})
            gross += c["gross_cents"]
            ded += c["gross_cents"] - c["net_cents"]
            net += c["net_cents"]
            cost += c["gross_cents"] + c["employer_cents"]
        self.db.update("payroll_runs", run_id, {"gross_cents": gross, "deductions_cents": ded, "net_cents": net, "employer_cost_cents": cost})

    def create_run(self, period_id: int, actor: str = "Admin") -> int:
        period = self.db.row("SELECT * FROM pay_periods WHERE id = ?", [period_id])
        self.need(period is not None, "Pay period not found.")
        assert period is not None
        self.need(not self.db.value("SELECT 1 FROM payroll_runs WHERE period_id = ?", [period_id], 0), "This period already has a payroll run.")
        rid = self.db.insert("payroll_runs", {"period_id": period_id, "created_at": self.stamp(), "created_by": actor})
        self._fill_run(rid, period)
        self.log(actor, "Payroll run created", period["label"])
        return rid

    def run_detail(self, run_id: int) -> dict[str, Any]:
        run = self.db.row("SELECT r.*, p.label, p.start_day, p.end_day, p.pay_day, p.status AS period_status FROM payroll_runs r JOIN pay_periods p ON p.id = r.period_id WHERE r.id = ?", [run_id])
        self.need(run is not None, "Payroll run not found.")
        assert run is not None
        slips = self.db.rows("SELECT s.*, e.name, e.code AS emp_code, e.pay_type, e.rate_cents, d.name AS dept FROM payslips s JOIN employees e ON e.id = s.emp_id JOIN departments d ON d.id = e.dept_id WHERE s.run_id = ? ORDER BY e.name", [run_id])
        period = self.db.row("SELECT * FROM pay_periods WHERE id = ?", [run["period_id"]])
        assert period is not None
        return {"run": run, "payslips": slips, "issues": self.run_issues(period)}

    def recalc_run(self, run_id: int) -> None:
        run = self.db.row("SELECT * FROM payroll_runs WHERE id = ?", [run_id])
        self.need(run is not None, "Payroll run not found.")
        assert run is not None
        self.need(run["status"] == "draft", "Only a draft run can be recalculated.", "R19")
        period = self.db.row("SELECT * FROM pay_periods WHERE id = ?", [run["period_id"]])
        assert period is not None
        self.db.run("DELETE FROM payslips WHERE run_id = ?", [run_id])
        self._fill_run(run_id, period)

    def approve_run(self, run_id: int, actor: str = "Admin") -> None:
        run = self.db.row("SELECT * FROM payroll_runs WHERE id = ?", [run_id])
        self.need(run is not None, "Payroll run not found.")
        assert run is not None
        self.need(run["status"] == "draft", "This run is already approved.", "R19")
        period = self.db.row("SELECT * FROM pay_periods WHERE id = ?", [run["period_id"]])
        assert period is not None
        issues = self.run_issues(period)
        self.need(not issues["open"], f"{len(issues['open'])} person(s) are still clocked in. Close those entries first.", "R10")
        self.need(not issues["pending"], f"{len(issues['pending'])} time entries are waiting for approval.", "R10")
        self.recalc_run(run_id)
        self.db.run("UPDATE payroll_runs SET status = 'approved', approved_at = ? WHERE id = ?", [self.stamp(), run_id])
        self.db.run("UPDATE pay_periods SET status = 'approved' WHERE id = ?", [period["id"]])
        self.log(actor, "Payroll run approved", period["label"])

    def pay_run(self, run_id: int, actor: str = "Admin") -> None:
        run = self.db.row("SELECT * FROM payroll_runs WHERE id = ?", [run_id])
        self.need(run is not None, "Payroll run not found.")
        assert run is not None
        self.need(run["status"] == "approved", "Approve the run before paying it.", "R19")
        self.db.run("UPDATE payroll_runs SET status = 'paid', paid_at = ? WHERE id = ?", [self.stamp(), run_id])
        self.db.run("UPDATE pay_periods SET status = 'paid' WHERE id = ?", [run["period_id"]])
        period = self.db.row("SELECT label FROM pay_periods WHERE id = ?", [run["period_id"]])
        label = period["label"] if period else ""
        for s in self.db.rows("SELECT emp_id, code FROM payslips WHERE run_id = ?", [run_id]):
            self.notify_once(s["emp_id"], "Your payslip is ready" + (" for " + label if label else ""), f"#/e/pay/{s['code']}")
        self.log(actor, "Payroll run paid", f"run #{run_id}")

    def delete_run(self, run_id: int) -> None:
        run = self.db.row("SELECT * FROM payroll_runs WHERE id = ?", [run_id])
        self.need(run is not None, "Payroll run not found.")
        assert run is not None
        self.need(run["status"] == "draft", "Only a draft run can be deleted.", "R19")
        self.db.run("DELETE FROM payroll_runs WHERE id = ?", [run_id])

    # ------------------------------------------------------------ payslips
    def payslip(self, code: str) -> dict[str, Any]:
        s = self.db.row("SELECT s.*, r.status AS run_status, r.paid_at, p.label, p.start_day, p.end_day, p.pay_day FROM payslips s JOIN payroll_runs r ON r.id = s.run_id JOIN pay_periods p ON p.id = r.period_id WHERE s.code = ? OR s.id = ?", [str(code).upper(), _to_int(code)])
        self.need(s is not None, "Payslip not found.")
        assert s is not None
        e = self.emp(s["emp_id"])
        lines = self.db.rows("SELECT * FROM payslip_lines WHERE payslip_id = ? ORDER BY id", [s["id"]])
        ytd = self.db.row("SELECT SUM(s2.gross_cents) AS gross, SUM(s2.net_cents) AS net, SUM(s2.tax_cents) AS tax FROM payslips s2 JOIN payroll_runs r2 ON r2.id = s2.run_id JOIN pay_periods p2 ON p2.id = r2.period_id WHERE s2.emp_id = ? AND substr(p2.end_day, 1, 4) = substr(?, 1, 4) AND p2.end_day <= ?", [s["emp_id"], s["end_day"], s["end_day"]])
        return {"payslip": s, "employee": e, "lines": lines, "ytd": ytd}

    def my_payslips(self, emp_id: int) -> list[dict[str, Any]]:
        return self.db.rows("SELECT s.*, r.status AS run_status, p.label, p.pay_day, p.end_day FROM payslips s JOIN payroll_runs r ON r.id = s.run_id JOIN pay_periods p ON p.id = r.period_id WHERE s.emp_id = ? AND r.status != 'draft' ORDER BY p.end_day DESC", [emp_id])

    # ------------------------------------------------------------ adjustments
    def adjustments(self, period_id: int) -> list[dict[str, Any]]:
        return self.db.rows("SELECT a.*, e.name FROM adjustments a JOIN employees e ON e.id = a.emp_id WHERE a.period_id = ? ORDER BY a.id DESC", [period_id])

    def add_adjustment(self, emp_id: int, period_id: int, kind: str, label: str, amount_cents: int) -> int:
        self.emp(emp_id)
        p = self.db.row("SELECT * FROM pay_periods WHERE id = ?", [period_id])
        self.need(p is not None, "Pay period not found.")
        assert p is not None
        self.need(p["status"] == "open", "This pay period is approved and locked.", "R9")
        self.need(kind in ("bonus", "reimbursement", "deduction", "advance"), "Unknown adjustment type.")
        self.need(bool(label.strip()), "Give the adjustment a short name.")
        self.need(amount_cents > 0, "The amount must be more than zero.")
        aid = self.db.insert("adjustments", {"emp_id": emp_id, "period_id": period_id, "kind": kind, "label": label.strip(), "amount_cents": int(amount_cents), "created_at": self.stamp()})
        self.log("Admin", f"Adjustment added ({kind})", self.emp(emp_id)["name"])
        return aid

    def delete_adjustment(self, adj_id: int) -> None:
        a = self.db.row("SELECT * FROM adjustments WHERE id = ?", [adj_id])
        self.need(a is not None, "Adjustment not found.")
        assert a is not None
        p = self.db.row("SELECT status FROM pay_periods WHERE id = ?", [a["period_id"]])
        self.need(p is not None and p["status"] == "open", "This pay period is approved and locked.", "R9")
        self.db.run("DELETE FROM adjustments WHERE id = ?", [adj_id])

    # ------------------------------------------------------------ benefits
    def plans(self) -> list[dict[str, Any]]:
        rows = self.db.rows("SELECT p.*, (SELECT COUNT(*) FROM enrollments e WHERE e.plan_id = p.id) AS members FROM benefit_plans p ORDER BY p.kind, p.name")
        return rows

    def enrollments(self, emp_id: int) -> list[dict[str, Any]]:
        return self.db.rows("SELECT en.*, p.name, p.kind, p.employee_cents, p.employer_cents, p.match_pct FROM enrollments en JOIN benefit_plans p ON p.id = en.plan_id WHERE en.emp_id = ?", [emp_id])

    def enroll(self, emp_id: int, plan_id: int, pct: float = 0.0) -> None:
        self.emp(emp_id)
        p = self.db.row("SELECT * FROM benefit_plans WHERE id = ?", [plan_id])
        self.need(p is not None, "Plan not found.")
        assert p is not None
        if p["kind"] == "retirement":
            self.need(0 < pct <= 25, "Retirement contributions are between 1% and 25%.", "R17")
        self.db.run("INSERT INTO enrollments (emp_id, plan_id, pct, since) VALUES (?, ?, ?, ?) ON CONFLICT(emp_id, plan_id) DO UPDATE SET pct = excluded.pct", [emp_id, plan_id, pct, self.today()])

    def unenroll(self, emp_id: int, plan_id: int) -> None:
        self.db.run("DELETE FROM enrollments WHERE emp_id = ? AND plan_id = ?", [emp_id, plan_id])


def _to_int(v: Any) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return -1
