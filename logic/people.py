"""People, dashboards, reports, holidays, announcements and notifications."""

from __future__ import annotations

import json

from datetime import timedelta
from typing import Any

from logic.core import _int
from logic.exceptions import ValidationError
from logic.payroll import Payroll
from logic.timeclock import TimeClock
from logic.timeoff import TimeOff


class People(Payroll, TimeOff, TimeClock):
    # ------------------------------------------------------------ lookups
    def lookups(self) -> dict[str, Any]:
        return {"departments": self.db.rows("SELECT * FROM departments ORDER BY name"), "roles": self.db.rows("SELECT r.*, d.name AS dept FROM job_roles r JOIN departments d ON d.id = r.dept_id ORDER BY r.title"),
                "locations": self.db.rows("SELECT * FROM locations ORDER BY name"), "types": self.db.rows("SELECT * FROM time_off_types ORDER BY id"),
                "managers": self.db.rows("SELECT id, name FROM employees WHERE status != 'terminated' AND (is_admin = 1 OR id IN (SELECT manager_id FROM employees WHERE manager_id IS NOT NULL)) ORDER BY name")}

    def who(self) -> list[dict[str, Any]]:
        """The people the demo can sign in as."""
        return self.db.rows("SELECT e.id, e.name, e.code, e.is_admin, r.title FROM employees e JOIN job_roles r ON r.id = e.role_id WHERE e.status != 'terminated' ORDER BY e.is_admin DESC, e.name")

    # ------------------------------------------------------------ employees
    def employees(self, q: str = "", dept_id: int = 0, status: str = "", location_id: int = 0) -> list[dict[str, Any]]:
        sql = ("SELECT e.*, d.name AS dept, d.color AS dept_color, r.title, l.name AS location, m.name AS manager FROM employees e JOIN departments d ON d.id = e.dept_id JOIN job_roles r ON r.id = e.role_id "
               "JOIN locations l ON l.id = e.location_id LEFT JOIN employees m ON m.id = e.manager_id WHERE 1 = 1")
        args: list[Any] = []
        if q:
            sql += " AND (e.name LIKE ? OR e.code LIKE ? OR e.email LIKE ? OR r.title LIKE ?)"
            args += [f"%{q}%"] * 4
        if dept_id:
            sql += " AND e.dept_id = ?"
            args.append(dept_id)
        if location_id:
            sql += " AND e.location_id = ?"
            args.append(location_id)
        if status:
            sql += " AND e.status = ?"
            args.append(status)
        rows = self.db.rows(sql + " ORDER BY e.name", args)
        for r in rows:
            r.pop("pin", None)
        return rows

    def profile(self, emp_id: int) -> dict[str, Any]:
        e = self.emp(emp_id)
        e.pop("pin", None)
        info = self.db.row("SELECT d.name AS dept, d.color AS dept_color, r.title, l.name AS location, l.city, m.name AS manager FROM employees e JOIN departments d ON d.id = e.dept_id JOIN job_roles r ON r.id = e.role_id "
                           "JOIN locations l ON l.id = e.location_id LEFT JOIN employees m ON m.id = e.manager_id WHERE e.id = ?", [emp_id]) or {}
        today = self.today()
        month_start = today[:8] + "01"
        reports = self.db.rows("SELECT id, name, code FROM employees WHERE manager_id = ? AND status != 'terminated' ORDER BY name", [emp_id])
        return {"employee": e, **info, "balances": self.balances(emp_id), "enrollments": self.enrollments(emp_id), "attendance": self.attendance_summary(emp_id, month_start, today), "reports": reports,
                "payslips": self.my_payslips(emp_id)[:6], "requests": self.requests(emp_id)[:8], "status": self.status_of(emp_id), "years": round((self.now().date() - self.parse_day(e["hired"])).days / 365.25, 1)}

    def save_employee(self, data: dict[str, Any], emp_id: int | None = None) -> int:
        name = str(data.get("name", "")).strip()
        self.need(len(name) >= 2, "Enter the employee's full name.")
        email = self.check_email(str(data.get("email", "")))
        pay_type = str(data.get("pay_type", "hourly"))
        self.need(pay_type in ("hourly", "salary"), "Choose hourly or salary.")
        rate = _int(data.get("rate_cents"))
        self.need(rate > 0, "Enter a pay rate above zero.")
        if pay_type == "hourly":
            self.need(rate <= 50_000, "That hourly rate is too high (maximum $500.00).")
        hired = str(data.get("hired", self.today()))
        self.parse_day(hired)
        pin = str(data.get("pin") or "").strip()
        if pin:
            self.need(pin.isdigit() and len(pin) == 4, "A PIN is four digits.")
        dup = self.db.value("SELECT 1 FROM employees WHERE email = ? AND id != ?", [email, emp_id or 0], 0)
        self.need(not dup, "Another employee already uses this email.")
        mgr = _int(data.get("manager_id")) or None
        self.need(mgr != emp_id or mgr is None, "A person cannot be their own manager.")
        for key, table in (("dept_id", "departments"), ("role_id", "job_roles"), ("location_id", "locations")):
            self.need(bool(self.db.value(f"SELECT 1 FROM {table} WHERE id = ?", [_int(data.get(key))], 0)), "Pick a department, role and location.")
        vals = {"name": name, "email": email, "phone": str(data.get("phone", "")), "dept_id": _int(data.get("dept_id")), "role_id": _int(data.get("role_id")), "location_id": _int(data.get("location_id")),
                "manager_id": mgr, "pay_type": pay_type, "rate_cents": rate, "hired": hired, "emergency_contact": str(data.get("emergency_contact", "")), "notes": str(data.get("notes", ""))}
        if emp_id:
            if pin:
                vals["pin"] = pin
            self.db.update("employees", emp_id, vals)
            self.log("Admin", "Employee updated", name)
            return emp_id
        n = int(self.db.value("SELECT COUNT(*) FROM employees", [], 0)) + 1
        vals.update({"code": f"E{1000 + n}", "pin": pin or f"{(n * 7919) % 10000:04d}", "is_admin": 0, "status": "active"})
        while self.db.value("SELECT 1 FROM employees WHERE code = ?", [vals["code"]], 0):
            n += 1
            vals["code"] = f"E{1000 + n}"
        new_id = self.db.insert("employees", vals)
        for t in self.db.rows("SELECT id FROM time_off_types WHERE accrual_hours_month > 0"):
            self.set_balance(new_id, t["id"], 0)
        self.notify(new_id, "Welcome to PayTime. Clock in from the home page.", "#/e/home")
        self.log("Admin", "Employee added", name)
        return new_id

    def terminate(self, emp_id: int, day: str) -> None:
        e = self.emp(emp_id)
        self.need(e["status"] != "terminated", "This employee has already left.")
        self.parse_day(day)
        self.need(day >= e["hired"], "The last day is before the hire date.")
        self.need(self.open_entry(emp_id) is None, "Close the open clock-in first.", "R1")
        self.db.update("employees", emp_id, {"status": "terminated", "terminated": day})
        self.db.run("DELETE FROM shifts WHERE emp_id = ? AND day > ?", [emp_id, day])
        self.log("Admin", "Employee left", e["name"])

    def reinstate(self, emp_id: int) -> None:
        self.db.update("employees", emp_id, {"status": "active", "terminated": None})

    # ------------------------------------------------------------ dashboards
    def dashboard(self) -> dict[str, Any]:
        today = self.today()
        live = self.live()
        period = self.db.row("SELECT * FROM pay_periods WHERE start_day <= ? AND end_day >= ?", [today, today]) or self.db.row("SELECT * FROM pay_periods WHERE status != 'paid' ORDER BY start_day LIMIT 1")
        nxt = None
        if period:
            pv = self.preview(period["id"])
            nxt = {"period": period, "totals": pv["totals"], "issues": {"pending": len(pv["issues"]["pending"]), "open": len(pv["issues"]["open"]), "pending_leave": pv["issues"]["pending_leave"]}}
        last = self.db.row("SELECT r.*, p.label FROM payroll_runs r JOIN pay_periods p ON p.id = r.period_id WHERE r.status = 'paid' ORDER BY p.end_day DESC LIMIT 1")
        # Seven positions ending today, so the chart always draws a week's axis and an
        # empty slot stays empty instead of a single day's hours filling the whole plot.
        days = [(self.now().date() - timedelta(days=6 - i)).isoformat() for i in range(7)]
        rows = self.db.rows("SELECT day, ROUND(SUM((julianday(COALESCE(clock_out, ?)) - julianday(clock_in)) * 24 - break_min / 60.0), 1) AS h FROM time_entries WHERE day >= ? AND status != 'rejected' GROUP BY day ORDER BY day", [self.now_s().replace("T", " "), days[0]])
        by_day = {r["day"]: r["h"] for r in rows}
        hours_week = [{"day": d, "h": by_day.get(d) or 0} for d in days]
        cost_trend = self.db.rows("SELECT p.label, p.end_day, r.gross_cents, r.employer_cost_cents FROM payroll_runs r JOIN pay_periods p ON p.id = r.period_id WHERE r.status = 'paid' ORDER BY p.end_day DESC LIMIT 8")
        cost_trend.reverse()
        return {"live": live["counts"], "people_total": int(self.db.value("SELECT COUNT(*) FROM employees WHERE status != 'terminated'", [], 0)), "next": nxt, "last": last,
                "pending_entries": int(self.db.value("SELECT COUNT(*) FROM time_entries WHERE status = 'pending'", [], 0)),
                "pending_open": int(self.db.value("SELECT COUNT(*) FROM time_entries WHERE status = 'pending' AND clock_out IS NULL", [], 0)),
                "pending_leave": int(self.db.value("SELECT COUNT(*) FROM time_off_requests WHERE status = 'pending'", [], 0)),
                "late_today": [p for p in live["people"] if p["state"] == "late" or p["late_min"]][:6],
                "off_today": [p for p in live["people"] if p["state"] == "leave"][:8], "hours_week": hours_week, "cost_trend": cost_trend,
                "birthdays": [], "anniversaries": self._anniversaries(), "announcements": self.announcements()[:3],
                "headcount_by_dept": self.db.rows("SELECT d.name, d.color, COUNT(e.id) AS n FROM departments d LEFT JOIN employees e ON e.dept_id = d.id AND e.status != 'terminated' GROUP BY d.id ORDER BY n DESC")}

    def _anniversaries(self) -> list[dict[str, Any]]:
        now = self.now().date()
        out = []
        for e in self.db.rows("SELECT id, name, hired FROM employees WHERE status != 'terminated'"):
            h = self.parse_day(e["hired"])
            if h.year < now.year and 0 <= (h.replace(year=now.year) - now).days <= 30:
                out.append({"id": e["id"], "name": e["name"], "years": now.year - h.year, "day": h.replace(year=now.year).isoformat()})
        return sorted(out, key=lambda x: x["day"])[:5]

    def home(self, emp_id: int) -> dict[str, Any]:
        """Employee self service home."""
        e = self.emp(emp_id)
        today = self.today()
        p = self.period_for(today)
        est = None
        if p:
            c = self.calc(e, p)
            est = {"label": p["label"], "pay_day": p["pay_day"], "gross_cents": c["gross_cents"], "net_cents": c["net_cents"], "hours": c["total_hours"]}
        week = self.db.rows("SELECT s.*, r.title FROM shifts s LEFT JOIN job_roles r ON r.id = s.role_id WHERE s.emp_id = ? AND s.day >= ? AND s.published = 1 ORDER BY s.start LIMIT 7", [emp_id, today])
        recent = self.entries(emp_id, limit=8)
        return {"status": self.status_of(emp_id), "estimate": est, "shifts": week, "recent": recent, "balances": self.balances(emp_id), "notifications": self.notifications(emp_id)[:6],
                "announcements": self.announcements()[:3], "last_payslip": (self.my_payslips(emp_id) or [None])[0], "team_off": self.db.rows("SELECT e.name, l.start_day, l.end_day FROM time_off_requests l JOIN employees e ON e.id = l.emp_id WHERE l.status = 'approved' AND l.end_day >= ? AND l.start_day <= ? AND l.emp_id != ? LIMIT 6", [today, (self.now().date() + timedelta(days=14)).isoformat(), emp_id])}

    # ------------------------------------------------------------ announcements, notifications, holidays
    def announcements(self) -> list[dict[str, Any]]:
        return self.db.rows("SELECT * FROM announcements ORDER BY pinned DESC, posted_at DESC")

    def post_announcement(self, title: str, body: str, pinned: bool = False) -> int:
        self.need(bool(title.strip()) and bool(body.strip()), "Write a title and a message.")
        aid = self.db.insert("announcements", {"title": title.strip(), "body": body.strip(), "posted_at": self.stamp(), "pinned": 1 if pinned else 0})
        for e in self.db.rows("SELECT id FROM employees WHERE status != 'terminated'"):
            self.notify(e["id"], f"New announcement: {title.strip()}", "#/e/home")
        return aid

    def notifications(self, emp_id: int) -> list[dict[str, Any]]:
        return self.db.rows("SELECT * FROM notifications WHERE emp_id = ? ORDER BY id DESC LIMIT 40", [emp_id])

    def mark_seen(self, emp_id: int) -> None:
        self.db.run("UPDATE notifications SET seen = 1 WHERE emp_id = ?", [emp_id])

    def holidays(self) -> list[dict[str, Any]]:
        return self.db.rows("SELECT * FROM holidays ORDER BY day")

    def save_holiday(self, day: str, name: str, paid: bool = True) -> None:
        self.parse_day(day)
        self.need(bool(name.strip()), "Give the holiday a name.")
        self.need(not self.locked(day), "That day is in a locked pay period.", "R9")
        self.db.run("INSERT INTO holidays (day, name, paid) VALUES (?, ?, ?) ON CONFLICT(day) DO UPDATE SET name = excluded.name, paid = excluded.paid", [day, name.strip(), 1 if paid else 0])

    def delete_holiday(self, day: str) -> None:
        self.need(not self.locked(day), "That day is in a locked pay period.", "R9")
        self.db.run("DELETE FROM holidays WHERE day = ?", [day])

    def activity(self, limit: int = 120) -> list[dict[str, Any]]:
        return self.db.rows("SELECT * FROM activity_log ORDER BY id DESC LIMIT ?", [limit])

    # ------------------------------------------------------------ reports
    def reports(self, start: str, end: str) -> dict[str, Any]:
        self.parse_day(start)
        self.parse_day(end)
        self.need(end >= start, "The end date is before the start date.")
        per_emp = []
        for e in self.db.rows("SELECT e.id, e.name, e.code, e.pay_type, e.rate_cents, d.name AS dept, d.color FROM employees e JOIN departments d ON d.id = e.dept_id WHERE e.hired <= ? ORDER BY e.name", [end]):
            h = self.split_hours(e["id"], start, end)
            att = self.attendance_summary(e["id"], start, end)
            per_emp.append({**e, "hours": h["total"], "regular": h["regular"], "ot": h["ot"] + h["dt"], "holiday": h["holiday"], "late_count": att["late_count"], "absent_days": att["absent_days"], "on_time_rate": att["on_time_rate"]})
        by_dept: dict[str, dict[str, Any]] = {}
        for r in per_emp:
            d = by_dept.setdefault(r["dept"], {"name": r["dept"], "color": r["color"], "hours": 0.0, "ot": 0.0, "people": 0})
            d["hours"] += r["hours"]
            d["ot"] += r["ot"]
            d["people"] += 1
        labor = self.db.rows("SELECT d.name, d.color, SUM(s.gross_cents) AS gross, SUM(s.employer_cents) AS employer, SUM(s.net_cents) AS net FROM payslips s JOIN payroll_runs r ON r.id = s.run_id JOIN pay_periods p ON p.id = r.period_id "
                             "JOIN employees e ON e.id = s.emp_id JOIN departments d ON d.id = e.dept_id WHERE p.end_day >= ? AND p.start_day <= ? AND r.status != 'draft' GROUP BY d.id ORDER BY gross DESC", [start, end])
        daily = self.db.rows("SELECT day, COUNT(DISTINCT emp_id) AS people, ROUND(SUM((julianday(clock_out) - julianday(clock_in)) * 24 - break_min / 60.0), 1) AS hours FROM time_entries WHERE day BETWEEN ? AND ? AND clock_out IS NOT NULL AND status != 'rejected' GROUP BY day ORDER BY day", [start, end])
        leave = self.db.rows("SELECT t.name, t.color, ROUND(SUM(l.hours), 1) AS hours, COUNT(*) AS n FROM time_off_requests l JOIN time_off_types t ON t.id = l.type_id WHERE l.status = 'approved' AND l.start_day <= ? AND l.end_day >= ? GROUP BY t.id", [end, start])
        weekday = self.db.rows("SELECT CAST(strftime('%w', day) AS INTEGER) AS wd, COUNT(*) AS n FROM time_entries WHERE day BETWEEN ? AND ? AND late_min > 0 GROUP BY wd", [start, end])
        totals = {"hours": round(sum(r["hours"] for r in per_emp), 1), "ot": round(sum(r["ot"] for r in per_emp), 1), "late": sum(r["late_count"] for r in per_emp), "absent": sum(r["absent_days"] for r in per_emp),
                  "gross": sum(r["gross"] or 0 for r in labor), "employer": sum(r["employer"] or 0 for r in labor)}
        return {"start": start, "end": end, "employees": per_emp, "by_dept": list(by_dept.values()), "labor": labor, "daily": daily, "leave": leave, "late_by_weekday": weekday, "totals": totals}

    def search(self, q: str) -> dict[str, Any]:
        q = q.strip()
        if len(q) < 2:
            return {"employees": [], "runs": []}
        return {"employees": self.employees(q=q)[:8], "runs": self.db.rows("SELECT r.id, p.label FROM payroll_runs r JOIN pay_periods p ON p.id = r.period_id WHERE p.label LIKE ? LIMIT 5", [f"%{q}%"])}

    RULE_LIMITS = {"grace_min": (0, 120), "daily_ot": (1, 24), "daily_dt": (1, 24), "weekly_ot": (1, 168),
                   "ot_mult": (1, 5), "dt_mult": (1, 5), "holiday_mult": (1, 5), "round_min": (1, 60),
                   "auto_break_after_h": (0, 24), "auto_break_min": (0, 240), "social_pct": (0, 60), "employer_social_pct": (0, 60)}

    def get_settings(self) -> dict[str, Any]:
        return {"company": self.db.value("SELECT value FROM settings WHERE key = 'company'", [], "PayTime Demo Co"),
                "rules": self.rules(),
                "brackets": self.db.rows("SELECT * FROM tax_brackets ORDER BY from_cents")}

    def save_settings(self, rules: dict[str, Any], company: str | None = None) -> dict[str, Any]:
        """Set the pay rules once; every calculation reads them from here."""
        cur = self.rules()
        for key, value in (rules or {}).items():
            if key not in cur:
                continue
            try:
                val = float(value)
            except (TypeError, ValueError):
                raise ValidationError(f"{key} must be a number.") from None
            lo, hi = self.RULE_LIMITS[key]
            if not lo <= val <= hi:
                raise ValidationError(f"{key.replace('_', ' ')} must be between {lo:g} and {hi:g}.")
            cur[key] = val
        if cur["daily_dt"] < cur["daily_ot"]:
            raise ValidationError("Double time must start at or after daily overtime.")
        self.db.run("INSERT INTO settings (key, value) VALUES ('rules', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", [json.dumps(cur)])
        if company is not None and company.strip():
            self.db.run("INSERT INTO settings (key, value) VALUES ('company', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", [company.strip()])
        self.log("Admin", "settings", "pay rules updated")
        return self.get_settings()
