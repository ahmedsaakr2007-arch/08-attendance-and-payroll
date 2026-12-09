"""Attendance: clock in and out, manual entries, approvals, the live board, schedule and lateness."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from logic.core import AUTO_BREAK_AFTER_H, AUTO_BREAK_MIN, FMT, LATE_GRACE_MIN, Base, _int


class TimeClock(Base):
    # ------------------------------------------------------------ clocking
    def open_entry(self, emp_id: int) -> dict[str, Any] | None:
        return self.db.row("SELECT * FROM time_entries WHERE emp_id = ? AND clock_out IS NULL ORDER BY clock_in DESC LIMIT 1", [emp_id])

    def audit(self, entry_id: int, actor: str, action: str, detail: str = "") -> None:
        self.db.insert("time_entry_audit", {"entry_id": entry_id, "at": self.stamp(), "actor": actor, "action": action, "detail": detail})

    def shift_for(self, emp_id: int, when: datetime) -> dict[str, Any] | None:
        """The shift this clock-in belongs to: the one that starts closest to now on the same day."""
        rows = self.db.rows("SELECT * FROM shifts WHERE emp_id = ? AND day = ? AND published = 1", [emp_id, when.strftime("%Y-%m-%d")])
        if not rows:
            return None
        return min(rows, key=lambda s: abs((self.parse(s["start"]) - when).total_seconds()))

    def clock_in(self, emp_id: int, source: str = "web", pin: str | None = None, note: str = "") -> dict[str, Any]:
        e = self.emp(emp_id)
        self.need(e["status"] != "terminated", "This employee has left the company.")
        if pin is not None:
            self.need(str(pin) == e["pin"], "Wrong PIN.")
        self.need(self.open_entry(emp_id) is None, "Already clocked in. Clock out first.", "R1")      # R1
        when = self.round5(self.now())                                                            # R8
        day = when.strftime("%Y-%m-%d")
        self.need(not self.locked(day), "This pay period is approved. Ask an admin to reopen it.", "R9")
        leave = self.db.value("SELECT 1 FROM time_off_requests WHERE emp_id = ? AND status = 'approved' AND ? BETWEEN start_day AND end_day", [emp_id, day], 0)
        self.need(not leave, "You have approved time off today.", "R12")
        shift = self.shift_for(emp_id, when)
        late = 0
        if shift:
            late = max(0, int((when - self.parse(shift["start"])).total_seconds() // 60))
            if late <= self.rules()["grace_min"]:                                                 # R7
                late = 0
        eid = self.db.insert("time_entries", {"emp_id": emp_id, "day": day, "clock_in": when.strftime(FMT), "source": source, "late_min": late,
                                              "shift_id": shift["id"] if shift else None, "note": note, "status": "pending"})
        self.audit(eid, e["name"], "clock_in", source)
        return {"entry_id": eid, "at": when.strftime(FMT), "late_min": late}

    def clock_out(self, emp_id: int, source: str = "web", pin: str | None = None, break_min: int | None = None) -> dict[str, Any]:
        e = self.emp(emp_id)
        if pin is not None:
            self.need(str(pin) == e["pin"], "Wrong PIN.")
        entry = self.open_entry(emp_id)
        self.need(entry is not None, "You are not clocked in.", "R1")
        assert entry is not None
        when = self.round5(self.now())
        start = self.parse(entry["clock_in"])
        if when <= start:
            when = start + timedelta(minutes=5)                                                   # R2
        brk = _int(break_min, entry["break_min"])
        span_h = (when - start).total_seconds() / 3600
        rules = self.rules()
        if brk == 0 and span_h > rules["auto_break_after_h"]:                                    # R3
            brk = int(rules["auto_break_min"])
        self.db.update("time_entries", entry["id"], {"clock_out": when.strftime(FMT), "break_min": brk})
        self.audit(entry["id"], e["name"], "clock_out", f"break {brk} min")
        return {"entry_id": entry["id"], "at": when.strftime(FMT), "minutes": self.entry_minutes({**entry, "clock_out": when.strftime(FMT), "break_min": brk})}

    def add_break(self, emp_id: int, minutes: int) -> dict[str, Any]:
        entry = self.open_entry(emp_id)
        self.need(entry is not None, "You are not clocked in.", "R1")
        assert entry is not None
        self.need(0 < minutes <= 180, "A break is between 1 and 180 minutes.")
        self.db.update("time_entries", entry["id"], {"break_min": entry["break_min"] + minutes})
        return {"break_min": entry["break_min"] + minutes}

    def status_of(self, emp_id: int) -> dict[str, Any]:
        """What the clock page shows: in or out, running time, today and this week."""
        e = self.emp(emp_id)
        entry = self.open_entry(emp_id)
        now = self.now()
        today = self.today()
        monday = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")
        week_rows = self.db.rows("SELECT * FROM time_entries WHERE emp_id = ? AND day >= ? AND status != 'rejected'", [emp_id, monday])
        week_min = sum(self.entry_minutes(r, now) for r in week_rows)
        today_min = sum(self.entry_minutes(r, now) for r in week_rows if r["day"] == today)
        shift = self.db.row("SELECT s.*, r.title FROM shifts s LEFT JOIN job_roles r ON r.id = s.role_id WHERE s.emp_id = ? AND s.day >= ? AND s.published = 1 ORDER BY s.start LIMIT 1", [emp_id, today])
        return {"employee": {"id": e["id"], "name": e["name"], "code": e["code"]}, "in": entry is not None, "since": entry["clock_in"] if entry else None, "break_min": entry["break_min"] if entry else 0,
                "today_min": today_min, "week_min": week_min, "next_shift": shift, "now": self.now_s()}

    # ------------------------------------------------------------ entries
    def entries(self, emp_id: int | None = None, start: str = "", end: str = "", status: str = "", dept_id: int = 0, q: str = "", limit: int = 400) -> list[dict[str, Any]]:
        sql = ("SELECT t.*, e.name, e.code, d.name AS dept, d.color AS dept_color, s.start AS sched_start, s.end AS sched_end "
               "FROM time_entries t JOIN employees e ON e.id = t.emp_id JOIN departments d ON d.id = e.dept_id "
               "LEFT JOIN shifts s ON s.id = t.shift_id WHERE 1 = 1")
        args: list[Any] = []
        if emp_id:
            sql += " AND t.emp_id = ?"
            args.append(emp_id)
        if start:
            sql += " AND t.day >= ?"
            args.append(start)
        if end:
            sql += " AND t.day <= ?"
            args.append(end)
        if status:
            sql += " AND t.status = ?"
            args.append(status)
        if dept_id:
            sql += " AND e.dept_id = ?"
            args.append(dept_id)
        if q:
            sql += " AND (e.name LIKE ? OR e.code LIKE ?)"
            args += [f"%{q}%", f"%{q}%"]
        sql += " ORDER BY t.day DESC, t.clock_in DESC LIMIT ?"
        args.append(limit)
        now = self.now()
        rows = self.db.rows(sql, args)
        for r in rows:
            r["minutes"] = self.entry_minutes(r, now)
            r["open"] = r["clock_out"] is None
            r["locked"] = self.locked(r["day"])
            if not r.get("sched_start"):
                sh = self.db.row("SELECT start, end FROM shifts WHERE emp_id = ? AND day = ? ORDER BY start LIMIT 1", [r["emp_id"], r["day"]])
                r["sched_start"] = sh["start"] if sh else None
                r["sched_end"] = sh["end"] if sh else None
            if r.get("sched_start") and r.get("sched_end"):
                r["sched_min"] = int((self.parse(r["sched_end"]) - self.parse(r["sched_start"])).total_seconds() // 60)
                r["diff_min"] = r["minutes"] - r["sched_min"]
                r["in_diff"] = int((self.parse(r["clock_in"]) - self.parse(r["sched_start"])).total_seconds() // 60)
            else:
                r["sched_min"] = None
                r["diff_min"] = None
                r["in_diff"] = None
        return rows

    def _overlap(self, emp_id: int, start: str, end: str, skip: int = 0) -> bool:
        rows = self.db.rows("SELECT clock_in, clock_out FROM time_entries WHERE emp_id = ? AND id != ? AND day BETWEEN ? AND ?", [emp_id, skip, start[:10], end[:10]])
        s, e = self.parse(start), self.parse(end)
        for r in rows:
            rs = self.parse(r["clock_in"])
            re_ = self.parse(r["clock_out"]) if r["clock_out"] else self.now()
            if s < re_ and rs < e:
                return True
        return False

    def add_entry(self, emp_id: int, clock_in: str, clock_out: str, break_min: int = 0, note: str = "", actor: str = "Admin") -> int:
        """Manual entry typed by a manager (or a correction asked for by the employee)."""
        self.emp(emp_id)
        s, e = self.round5(self.parse(clock_in)), self.round5(self.parse(clock_out))
        self.need(e > s, "Clock out must be after clock in.", "R2")
        day = s.strftime("%Y-%m-%d")
        self.need(not self.locked(day), "This pay period is approved and locked.", "R9")
        self.need(self.parse_day(day) <= self.now().date(), "You cannot add hours in the future.")
        self.need(not self._overlap(emp_id, s.strftime(FMT), e.strftime(FMT)), "These hours overlap another entry.", "R1")
        brk = _int(break_min)
        rules = self.rules()
        if brk == 0 and (e - s).total_seconds() / 3600 > rules["auto_break_after_h"]:
            brk = int(rules["auto_break_min"])
        self.need(0 <= brk < (e - s).total_seconds() / 60, "The break is longer than the shift.")
        eid = self.db.insert("time_entries", {"emp_id": emp_id, "day": day, "clock_in": s.strftime(FMT), "clock_out": e.strftime(FMT), "break_min": brk, "source": "manual",
                                              "status": "approved", "note": note, "approved_by": 1})
        self.audit(eid, actor, "added", f"{s.strftime(FMT)} to {e.strftime(FMT)}")
        self.log(actor, "Time entry added", self.emp(emp_id)["name"])
        return eid

    def edit_entry(self, entry_id: int, clock_in: str, clock_out: str | None, break_min: int, note: str = "", actor: str = "Admin") -> None:
        old = self.entry(entry_id)
        self.need(not self.locked(old["day"]), "This pay period is approved and locked.", "R9")
        self.need(bool((note or "").strip()), "Say why the entry is being corrected.")
        s = self.round5(self.parse(clock_in))
        e = self.round5(self.parse(clock_out)) if clock_out else None
        if e is not None:
            self.need(e > s, "Clock out must be after clock in.", "R2")
            self.need(not self._overlap(old["emp_id"], s.strftime(FMT), e.strftime(FMT), entry_id), "These hours overlap another entry.", "R1")
        self.db.update("time_entries", entry_id, {"day": s.strftime("%Y-%m-%d"), "clock_in": s.strftime(FMT), "clock_out": e.strftime(FMT) if e else None, "break_min": max(0, _int(break_min)), "note": note, "status": "pending"})
        self.audit(entry_id, actor, "corrected", f"was {old['clock_in']} to {old['clock_out'] or 'open'} - {note.strip()}")
        self.log(actor, "Time entry corrected", f"#{entry_id}: {note.strip()}")

    def delete_entry(self, entry_id: int, actor: str = "Admin") -> None:
        old = self.entry(entry_id)
        self.need(not self.locked(old["day"]), "This pay period is approved and locked.", "R9")
        self.db.run("DELETE FROM time_entries WHERE id = ?", [entry_id])
        self.log(actor, "Time entry deleted", f"#{entry_id} {old['day']}")

    def set_status(self, ids: list[int], status: str, actor: str = "Manager") -> int:
        """R10: managers approve or reject entries."""
        self.need(status in ("approved", "rejected"), "Unknown status.")
        n = 0
        for i in ids:
            e = self.entry(i)
            if e["clock_out"] is None:
                continue
            self.need(not self.locked(e["day"]), "This pay period is approved and locked.", "R9")
            self.db.update("time_entries", i, {"status": status, "approved_by": 1})
            self.audit(i, actor, status)
            n += 1
        if n:
            self.log(actor, f"Time entries {status}", f"{n} entries")
        return n

    def approve_all_pending(self, start: str, end: str, actor: str = "Manager") -> int:
        ids = [r["id"] for r in self.db.rows("SELECT id FROM time_entries WHERE status = 'pending' AND clock_out IS NOT NULL AND day BETWEEN ? AND ?", [start, end])]
        return self.set_status(ids, "approved", actor)

    def entry_audit(self, entry_id: int) -> list[dict[str, Any]]:
        return self.db.rows("SELECT * FROM time_entry_audit WHERE entry_id = ? ORDER BY id", [entry_id])

    # ------------------------------------------------------------ live board
    def live(self) -> dict[str, Any]:
        now = self.now()
        today = self.today()
        people = self.db.rows("SELECT e.id, e.name, e.code, e.status, d.name AS dept, d.color, r.title FROM employees e JOIN departments d ON d.id = e.dept_id JOIN job_roles r ON r.id = e.role_id WHERE e.status != 'terminated' ORDER BY e.name")
        out: list[dict[str, Any]] = []
        counts = {"in": 0, "out": 0, "late": 0, "leave": 0, "not_in": 0}
        for p in people:
            op = self.open_entry(p["id"])
            leave = self.db.value("SELECT 1 FROM time_off_requests WHERE emp_id = ? AND status = 'approved' AND ? BETWEEN start_day AND end_day", [p["id"], today], 0)
            shift = self.db.row("SELECT * FROM shifts WHERE emp_id = ? AND day = ? AND published = 1 ORDER BY start LIMIT 1", [p["id"], today])
            done = self.db.value("SELECT COUNT(*) FROM time_entries WHERE emp_id = ? AND day = ? AND clock_out IS NOT NULL", [p["id"], today], 0)
            state = "leave" if leave else "in" if op else "done" if done else "scheduled" if shift else "off"
            if state == "scheduled" and shift and self.parse(shift["start"]) + timedelta(minutes=self.rules()["grace_min"]) < now:
                state = "late"
            late_min = op["late_min"] if op else 0
            counts["in" if op else "leave" if leave else "late" if state == "late" else "out"] += 1
            if late_min:
                counts["late"] += 1
            p.update({"state": state, "since": op["clock_in"] if op else None, "late_min": late_min, "shift": shift, "minutes": self.entry_minutes(op, now) if op else 0})
            out.append(p)
        return {"people": out, "counts": counts, "now": self.now_s()}

    # ------------------------------------------------------------ schedule
    def schedule(self, start: str, days: int = 7, dept_id: int = 0) -> dict[str, Any]:
        d0 = self.parse_day(start)
        end = (d0 + timedelta(days=days - 1)).isoformat()
        sql = "SELECT s.*, e.name, e.code, r.title, r.color FROM shifts s JOIN employees e ON e.id = s.emp_id LEFT JOIN job_roles r ON r.id = s.role_id WHERE s.day BETWEEN ? AND ?"
        args: list[Any] = [d0.isoformat(), end]
        if dept_id:
            sql += " AND e.dept_id = ?"
            args.append(dept_id)
        shifts = self.db.rows(sql + " ORDER BY e.name, s.start", args)
        people_sql = "SELECT e.id, e.name, e.code, r.title FROM employees e JOIN job_roles r ON r.id = e.role_id WHERE e.status != 'terminated'"
        pargs: list[Any] = []
        if dept_id:
            people_sql += " AND e.dept_id = ?"
            pargs.append(dept_id)
        people = self.db.rows(people_sql + " ORDER BY e.name", pargs)
        leaves = self.db.rows("SELECT l.emp_id, l.start_day, l.end_day, t.name, t.color FROM time_off_requests l JOIN time_off_types t ON t.id = l.type_id WHERE l.status = 'approved' AND l.start_day <= ? AND l.end_day >= ?", [end, d0.isoformat()])
        hol = self.db.rows("SELECT * FROM holidays WHERE day BETWEEN ? AND ?", [d0.isoformat(), end])
        hours = sum((self.parse(s["end"]) - self.parse(s["start"])).total_seconds() / 3600 for s in shifts)
        return {"start": d0.isoformat(), "end": end, "shifts": shifts, "people": people, "leaves": leaves, "holidays": hol, "scheduled_hours": round(hours, 1)}

    def save_shift(self, emp_id: int, day: str, start: str, end: str, role_id: int | None = None, shift_id: int | None = None, published: bool = True, note: str = "") -> int:
        e = self.emp(emp_id)
        self.parse_day(day)
        st, en = self.parse(f"{day}T{start}") if len(start) == 5 else self.parse(start), self.parse(f"{day}T{end}") if len(end) == 5 else self.parse(end)
        self.need(en > st, "A shift must end after it starts.")
        self.need((en - st).total_seconds() <= 16 * 3600, "A shift cannot be longer than 16 hours.")
        clash = self.db.rows("SELECT id, start, end FROM shifts WHERE emp_id = ? AND day = ? AND id != ?", [emp_id, day, shift_id or 0])
        for c in clash:
            self.need(not (st < self.parse(c["end"]) and self.parse(c["start"]) < en), "This person already has a shift at that time.")
        leave = self.db.value("SELECT 1 FROM time_off_requests WHERE emp_id = ? AND status = 'approved' AND ? BETWEEN start_day AND end_day", [emp_id, day], 0)
        self.need(not leave, "This person has approved time off that day.", "R12")
        vals = {"emp_id": emp_id, "day": day, "start": st.strftime(FMT), "end": en.strftime(FMT), "role_id": role_id or e["role_id"], "location_id": e["location_id"], "published": 1 if published else 0, "note": note}
        if shift_id:
            self.db.update("shifts", shift_id, vals)
            return shift_id
        return self.db.insert("shifts", vals)

    def delete_shift(self, shift_id: int) -> None:
        self.db.run("DELETE FROM shifts WHERE id = ?", [shift_id])

    def publish_week(self, start: str) -> int:
        end = (self.parse_day(start) + timedelta(days=6)).isoformat()
        self.db.run("UPDATE shifts SET published = 1 WHERE day BETWEEN ? AND ?", [start, end])
        self.log("Admin", "Schedule published", f"week of {start}")
        return int(self.db.value("SELECT COUNT(*) FROM shifts WHERE day BETWEEN ? AND ?", [start, end], 0))

    def copy_week(self, from_start: str, to_start: str) -> int:
        """Copy every shift of one week to another week (skipping people on approved leave)."""
        d_from, d_to = self.parse_day(from_start), self.parse_day(to_start)
        shift_delta = d_to - d_from
        rows = self.db.rows("SELECT * FROM shifts WHERE day BETWEEN ? AND ?", [from_start, (d_from + timedelta(days=6)).isoformat()])
        n = 0
        for s in rows:
            day = (self.parse_day(s["day"]) + shift_delta).isoformat()
            try:
                self.save_shift(s["emp_id"], day, (self.parse(s["start"]) + shift_delta).strftime(FMT), (self.parse(s["end"]) + shift_delta).strftime(FMT), s["role_id"], None, False, s["note"])
                n += 1
            except Exception:
                continue
        return n

    # ------------------------------------------------------------ attendance numbers
    def attendance_summary(self, emp_id: int, start: str, end: str) -> dict[str, Any]:
        shifts = self.db.rows("SELECT * FROM shifts WHERE emp_id = ? AND day BETWEEN ? AND ? AND day <= ? AND published = 1", [emp_id, start, end, self.today()])
        worked_days = {r["day"] for r in self.db.rows("SELECT day FROM time_entries WHERE emp_id = ? AND day BETWEEN ? AND ? AND status != 'rejected'", [emp_id, start, end])}
        leave_days: set[str] = set()
        for l in self.db.rows("SELECT start_day, end_day FROM time_off_requests WHERE emp_id = ? AND status = 'approved' AND start_day <= ? AND end_day >= ?", [emp_id, end, start]):
            for d in self.working_days(max(l["start_day"], start), min(l["end_day"], end)):
                leave_days.add(d)
        absent = [s["day"] for s in shifts if s["day"] not in worked_days and s["day"] not in leave_days]
        late = int(self.db.value("SELECT COUNT(*) FROM time_entries WHERE emp_id = ? AND day BETWEEN ? AND ? AND late_min > 0", [emp_id, start, end], 0))
        late_min = int(self.db.value("SELECT SUM(late_min) FROM time_entries WHERE emp_id = ? AND day BETWEEN ? AND ?", [emp_id, start, end], 0))
        scheduled = len(shifts)
        return {"scheduled_days": scheduled, "worked_days": len(worked_days), "absent_days": len(absent), "absent": absent, "late_count": late, "late_minutes": late_min,
                "on_time_rate": round(100 * (1 - late / max(1, len(worked_days))), 1), "leave_days": len(leave_days)}
