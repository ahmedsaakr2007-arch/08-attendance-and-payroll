"""Time off: balances, monthly accrual, requests, approvals and the team calendar."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from logic.core import STD_DAY_H, Base


class TimeOff(Base):
    def balances(self, emp_id: int) -> list[dict[str, Any]]:
        self.emp(emp_id)
        rows = self.db.rows("SELECT t.id AS type_id, t.name, t.color, t.paid, t.accrual_hours_month, t.max_balance_hours, COALESCE(b.hours, 0) AS hours FROM time_off_types t LEFT JOIN time_off_balances b ON b.type_id = t.id AND b.emp_id = ? ORDER BY t.id", [emp_id])
        pending = {r["type_id"]: r["h"] for r in self.db.rows("SELECT type_id, SUM(hours) AS h FROM time_off_requests WHERE emp_id = ? AND status = 'pending' GROUP BY type_id", [emp_id])}
        for r in rows:
            r["pending"] = pending.get(r["type_id"], 0.0)
            r["available"] = round(r["hours"] - r["pending"], 2)
        return rows

    def set_balance(self, emp_id: int, type_id: int, hours: float) -> None:
        self.need(hours >= 0, "A balance cannot be negative.")
        self.db.run("INSERT INTO time_off_balances (emp_id, type_id, hours) VALUES (?, ?, ?) ON CONFLICT(emp_id, type_id) DO UPDATE SET hours = excluded.hours", [emp_id, type_id, round(hours, 2)])

    def accrue(self, month: str) -> int:
        """R13: add one month of paid time off to every active employee, up to the cap of each type."""
        marker = f"accrued-{month}"
        if self.db.value("SELECT 1 FROM meta WHERE key = ?", [marker], 0):
            return 0
        n = 0
        for e in self.db.rows("SELECT id FROM employees WHERE status != 'terminated'"):
            for t in self.db.rows("SELECT * FROM time_off_types WHERE accrual_hours_month > 0"):
                cur = float(self.db.value("SELECT hours FROM time_off_balances WHERE emp_id = ? AND type_id = ?", [e["id"], t["id"]], 0.0))
                new = min(cur + t["accrual_hours_month"], t["max_balance_hours"] or 9999)
                self.set_balance(e["id"], t["id"], new)
                n += 1
        self.db.run("INSERT INTO meta (key, value) VALUES (?, ?)", [marker, self.stamp()])
        self.log("System", "Time off accrued", month)
        return n

    def days_hours(self, start: str, end: str) -> float:
        return len(self.working_days(start, end)) * STD_DAY_H

    def request_off(self, emp_id: int, type_id: int, start: str, end: str, reason: str = "", hours: float | None = None) -> int:
        e = self.emp(emp_id)
        t = self.db.row("SELECT * FROM time_off_types WHERE id = ?", [type_id])
        self.need(t is not None, "Choose a type of time off.")
        assert t is not None
        s, f = self.parse_day(start), self.parse_day(end)
        self.need(f >= s, "The last day is before the first day.")
        need_h = self.days_hours(start, end) if hours is None else float(hours)
        self.need(need_h > 0, "That range has no working days.")
        mx = self.days_hours(start, end)
        self.need(need_h <= mx, "More hours than the days you picked.")
        clash = self.db.value("SELECT 1 FROM time_off_requests WHERE emp_id = ? AND status IN ('pending', 'approved') AND start_day <= ? AND end_day >= ?", [emp_id, end, start], 0)
        self.need(not clash, "You already have time off in these days.", "R12")                  # R12
        if t["paid"]:
            avail = next(b["available"] for b in self.balances(emp_id) if b["type_id"] == type_id)
            self.need(avail >= need_h, f"Not enough balance: you have {avail:g} h available and asked for {need_h:g} h.", "R11")   # R11
        self.need(not self.locked(start) and not self.locked(end), "Those days are in a pay period that is already approved.", "R9")
        rid = self.db.insert("time_off_requests", {"emp_id": emp_id, "type_id": type_id, "start_day": start, "end_day": end, "hours": need_h, "reason": reason, "status": "pending", "requested_at": self.stamp()})
        mgr = e["manager_id"] or 1
        self.notify(mgr, f"{e['name']} asked for {t['name']} ({start} to {end})", "#/a/timeoff")
        return rid

    def decide(self, request_id: int, approve: bool, note: str = "", actor: str = "Manager") -> None:
        r = self.db.row("SELECT * FROM time_off_requests WHERE id = ?", [request_id])
        self.need(r is not None, "Request not found.")
        assert r is not None
        self.need(r["status"] == "pending", "This request was already decided.")
        t = self.db.row("SELECT * FROM time_off_types WHERE id = ?", [r["type_id"]])
        assert t is not None
        if approve and t["paid"]:
            have = float(self.db.value("SELECT hours FROM time_off_balances WHERE emp_id = ? AND type_id = ?", [r["emp_id"], r["type_id"]], 0.0))
            self.need(have >= r["hours"], "The balance is no longer enough.", "R11")
            self.set_balance(r["emp_id"], r["type_id"], have - r["hours"])
        self.db.update("time_off_requests", request_id, {"status": "approved" if approve else "denied", "decided_by": 1, "decided_at": self.stamp(), "decision_note": note})
        self.notify(r["emp_id"], f"Your {t['name']} request was {'approved' if approve else 'denied'}", "#/e/timeoff")
        self.log(actor, "Time off " + ("approved" if approve else "denied"), self.emp(r["emp_id"])["name"])

    def cancel(self, request_id: int) -> None:
        r = self.db.row("SELECT * FROM time_off_requests WHERE id = ?", [request_id])
        self.need(r is not None, "Request not found.")
        assert r is not None
        self.need(r["status"] in ("pending", "approved"), "This request cannot be cancelled.")
        self.need(r["status"] == "pending" or r["start_day"] > self.today(), "Time off that already started cannot be cancelled.")
        self.need(not self.locked(r["start_day"]), "That pay period is approved and locked.", "R9")
        if r["status"] == "approved":
            t = self.db.row("SELECT paid FROM time_off_types WHERE id = ?", [r["type_id"]])
            if t and t["paid"]:
                have = float(self.db.value("SELECT hours FROM time_off_balances WHERE emp_id = ? AND type_id = ?", [r["emp_id"], r["type_id"]], 0.0))
                self.set_balance(r["emp_id"], r["type_id"], have + r["hours"])
        self.db.update("time_off_requests", request_id, {"status": "cancelled"})

    def requests(self, emp_id: int = 0, status: str = "") -> list[dict[str, Any]]:
        sql = "SELECT l.*, e.name, e.code, t.name AS type, t.color, t.paid FROM time_off_requests l JOIN employees e ON e.id = l.emp_id JOIN time_off_types t ON t.id = l.type_id WHERE 1 = 1"
        args: list[Any] = []
        if emp_id:
            sql += " AND l.emp_id = ?"
            args.append(emp_id)
        if status:
            sql += " AND l.status = ?"
            args.append(status)
        return self.db.rows(sql + " ORDER BY CASE l.status WHEN 'pending' THEN 0 ELSE 1 END, l.start_day DESC LIMIT 300", args)

    def calendar(self, month: str) -> dict[str, Any]:
        """Who is off on which day of a month (approved and pending), plus holidays."""
        first = self.parse_day(month + "-01")
        nxt = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
        last = (nxt - timedelta(days=1)).isoformat()
        rows = self.db.rows("SELECT l.id, l.emp_id, l.start_day, l.end_day, l.status, e.name, t.name AS type, t.color FROM time_off_requests l JOIN employees e ON e.id = l.emp_id JOIN time_off_types t ON t.id = l.type_id WHERE l.status IN ('approved', 'pending') AND l.start_day <= ? AND l.end_day >= ?", [last, first.isoformat()])
        hol = self.db.rows("SELECT * FROM holidays WHERE day BETWEEN ? AND ?", [first.isoformat(), last])
        return {"month": month, "first": first.isoformat(), "last": last, "requests": rows, "holidays": hol}
