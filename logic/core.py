"""Shared base of the logic tier: clock, money, validation, hour maths.

Business rules (R1-R20) live next to the code that enforces them:
  R1  one open clock-in per employee          R2  clock-out must be after clock-in
  R3  a shift over 6 hours gets a 30 minute unpaid break if none was logged
  R4  overtime: over 8 hours a day or over 40 a week is paid at 1.5x (no double count)
  R5  double time: hours past 12 in a day are paid at 2x
  R6  hours worked on a paid holiday are paid at 2x; hourly staff are paid 8 hours for an unworked paid holiday
  R7  arriving more than 10 minutes after the shift start is late (flag, not a deduction)
  R8  clock times round to the nearest 5 minutes
  R9  entries are locked once their pay period is approved
  R10 a payroll run cannot be approved with pending or open time entries
  R11 paid time off needs enough balance (unpaid leave is exempt)
  R12 time off requests cannot overlap
  R13 paid time off accrues monthly up to a cap
  R14 income tax is progressive (annualised, then split by period)
  R15 social insurance is 11% of pay up to a cap (150,000 a year)
  R16 health, dental and transit premiums are pre-tax
  R17 retirement is a pre-tax percentage, the employer matches part of it
  R18 net pay = gross - deductions, deductions never push it below zero
  R19 runs go draft, approved, paid; a paid run is read-only
  R20 salary is prorated for unpaid leave and mid-period hires
"""

from __future__ import annotations

import re
import secrets
from datetime import date, datetime, timedelta
from typing import Any

from data.database import Database
from logic.exceptions import ValidationError

FMT = "%Y-%m-%dT%H:%M"
DAY = "%Y-%m-%d"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
ROUND_MIN = 5
AUTO_BREAK_AFTER_H = 6
AUTO_BREAK_MIN = 30
LATE_GRACE_MIN = 10
DAILY_OT_H = 8.0
DAILY_DT_H = 12.0
WEEKLY_OT_H = 40.0
OT_MULT = 1.5
DT_MULT = 2.0
HOLIDAY_MULT = 2.0
HOLIDAY_PAID_H = 8.0
PERIODS_PER_YEAR = 26
SOCIAL_PCT = 11.0
SOCIAL_CAP_CENTS = 15_000_000 // PERIODS_PER_YEAR            # annual cap 150,000.00 split by period (cents)
EMPLOYER_SOCIAL_PCT = 12.0
STD_DAY_H = 8.0


class Base:
    def __init__(self, db: Database):
        self.db = db
        self.fixed_now: datetime | None = None

    # ------------------------------------------------------------ clock and ids
    def now(self) -> datetime:
        return self.fixed_now or datetime.now().replace(second=0, microsecond=0)

    def now_s(self) -> str:
        return self.now().strftime(FMT)

    def today(self) -> str:
        return self.now().strftime(DAY)

    def stamp(self) -> str:
        return (self.fixed_now or datetime.now()).strftime("%Y-%m-%dT%H:%M:%S")

    @staticmethod
    def parse(s: str) -> datetime:
        try:
            return datetime.strptime(s[:16], FMT)
        except (ValueError, TypeError):
            raise ValidationError("Use a date and time like 2026-11-30T09:00.") from None

    @staticmethod
    def parse_day(s: str) -> date:
        try:
            return datetime.strptime(str(s)[:10], DAY).date()
        except (ValueError, TypeError):
            raise ValidationError("Use a date like 2026-11-30.") from None

    @staticmethod
    def round5(dt: datetime) -> datetime:
        """R8: round a clock time to the nearest 5 minutes."""
        total = dt.hour * 60 + dt.minute
        r = int(round(total / ROUND_MIN)) * ROUND_MIN
        return dt.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=r)

    def new_code(self, prefix: str, table: str) -> str:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        while True:
            code = prefix + "".join(secrets.choice(alphabet) for _ in range(6))
            if not self.db.value(f"SELECT 1 FROM {table} WHERE code = ?", [code], 0):
                return code

    def log(self, actor: str, action: str, detail: str = "") -> None:
        self.db.insert("activity_log", {"at": self.stamp(), "actor": actor, "action": action, "detail": detail})

    def notify(self, emp_id: int, text: str, link: str = "") -> None:
        self.db.insert("notifications", {"emp_id": emp_id, "at": self.stamp(), "text": text, "link": link, "seen": 0})

    # ------------------------------------------------------------ validation and lookups
    def need(self, cond: bool, message: str, rule: str | None = None) -> None:
        if not cond:
            raise ValidationError(message, rule)

    def check_email(self, email: str) -> str:
        email = (email or "").strip().lower()
        self.need(bool(EMAIL_RE.match(email)), "Enter a valid email address.")
        return email

    def emp(self, emp_id: int) -> dict[str, Any]:
        e = self.db.row("SELECT * FROM employees WHERE id = ?", [emp_id])
        self.need(e is not None, "That employee does not exist.")
        assert e is not None
        return e

    def entry(self, entry_id: int) -> dict[str, Any]:
        e = self.db.row("SELECT * FROM time_entries WHERE id = ?", [entry_id])
        self.need(e is not None, "That time entry does not exist.")
        assert e is not None
        return e

    def period_for(self, day: str) -> dict[str, Any] | None:
        return self.db.row("SELECT * FROM pay_periods WHERE start_day <= ? AND end_day >= ?", [day, day])

    def locked(self, day: str) -> bool:
        """R9: a day inside an approved or paid pay period is read-only."""
        p = self.period_for(day)
        return bool(p and p["status"] != "open")

    # ------------------------------------------------------------ hour maths
    @staticmethod
    def entry_minutes(e: dict[str, Any], now: datetime | None = None) -> int:
        """Worked minutes of one entry (open entries run up to ``now``)."""
        start = datetime.strptime(e["clock_in"][:16], FMT)
        if e["clock_out"]:
            end = datetime.strptime(e["clock_out"][:16], FMT)
        elif now is not None:
            end = now
        else:
            return 0
        return max(0, int((end - start).total_seconds() // 60) - int(e["break_min"] or 0))

    def holiday_days(self, start: str, end: str) -> set[str]:
        return {r["day"] for r in self.db.rows("SELECT day FROM holidays WHERE paid = 1 AND day BETWEEN ? AND ?", [start, end])}

    def split_hours(self, emp_id: int, start: str, end: str) -> dict[str, float]:
        """R4, R5, R6: split approved or pending hours of a date range into regular, overtime, double time and holiday hours.

        Weeks run Monday to Sunday. Daily overtime and weekly overtime never count the same hour twice.
        """
        rows = self.db.rows("SELECT day, clock_in, clock_out, break_min FROM time_entries WHERE emp_id = ? AND day BETWEEN ? AND ? AND clock_out IS NOT NULL AND status != 'rejected' ORDER BY day", [emp_id, start, end])
        per_day: dict[str, float] = {}
        for r in rows:
            per_day[r["day"]] = per_day.get(r["day"], 0.0) + self.entry_minutes(r) / 60.0
        holidays = self.holiday_days(start, end)
        out = {"regular": 0.0, "ot": 0.0, "dt": 0.0, "holiday": 0.0, "total": 0.0}
        week_regular: dict[str, float] = {}
        for day in sorted(per_day):
            hours = per_day[day]
            out["total"] += hours
            if day in holidays:
                out["holiday"] += hours
                continue
            monday = (self.parse_day(day) - timedelta(days=self.parse_day(day).weekday())).isoformat()
            dt = max(0.0, hours - DAILY_DT_H)
            ot = max(0.0, min(hours, DAILY_DT_H) - DAILY_OT_H)
            reg = hours - dt - ot
            room = max(0.0, WEEKLY_OT_H - week_regular.get(monday, 0.0))
            if reg > room:
                ot += reg - room
                reg = room
            week_regular[monday] = week_regular.get(monday, 0.0) + reg
            out["regular"] += reg
            out["ot"] += ot
            out["dt"] += dt
        return {k: round(v, 2) for k, v in out.items()}

    def working_days(self, start: str, end: str) -> list[str]:
        d, last, days = self.parse_day(start), self.parse_day(end), []
        while d <= last:
            if d.weekday() < 5:
                days.append(d.isoformat())
            d += timedelta(days=1)
        return days


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
