"""Move the shipped demo onto today.

`data/demo-template.db` is committed with the dates it was seeded on and copied
verbatim for each visitor, so a demo opened days later shows a roster that has
already run out: the newest clocked entry is the seed day, the last shifts are a
fixed two weeks ahead, and once the shift table ends the dashboard has no shift
to show at all.

`rebase()` runs once, on the visitor's fresh copy, and moves every operational
date column by the same number of whole days, anchored so the newest clocked
entry lands on today. Time of day is kept, so a shift that started at 08:00 still
starts at 08:00, and every interval inside the data (a 14-day pay period, a leave
request that spans a weekend) keeps its shape because everything moves together.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

COLUMNS = (
    ("shifts", "day"),
    ("shifts", "start"),
    ("shifts", "end"),
    ("time_entries", "day"),
    ("time_entries", "clock_in"),
    ("time_entries", "clock_out"),
    ("time_off_requests", "start_day"),
    ("time_off_requests", "end_day"),
    ("time_off_requests", "requested_at"),
    ("time_off_requests", "decided_at"),
    ("holidays", "day"),
    ("pay_periods", "start_day"),
    ("pay_periods", "end_day"),
    ("pay_periods", "pay_day"),
    ("payroll_runs", "created_at"),
    ("payroll_runs", "approved_at"),
    ("payroll_runs", "paid_at"),
    ("adjustments", "created_at"),
    ("enrollments", "since"),
    ("announcements", "posted_at"),
    ("employees", "hired"),
)

# Where the demo's "now" sits: the newest clocked entry is the seed day.
ANCHOR = ("time_entries", "day")

_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d")


def _shift(value: object, days: int) -> str | None:
    text = str(value)
    for fmt in _FORMATS:
        try:
            return (datetime.strptime(text, fmt) + timedelta(days=days)).strftime(fmt)
        except ValueError:
            continue
    return None


def _move_table(con: sqlite3.Connection, table: str, columns: list[str], days: int) -> int:
    """Move a table's date columns together, one row at a time.

    Together matters: `shifts` carries CHECK (end > start) and a unit cannot expire
    before it was made, so moving one column at a time can break a constraint that
    the final row satisfies. Newest row first, so a unique key on the date cannot
    collide with a row that has not moved yet.
    """
    order = "DESC" if days > 0 else "ASC"
    key = columns[0]
    rows = con.execute(
        f"SELECT rowid, {', '.join(columns)} FROM {table} WHERE {key} IS NOT NULL AND {key} != '' ORDER BY {key} {order}"
    ).fetchall()
    moved = 0
    for row in rows:
        rowid, values = row[0], row[1:]
        shifted = []
        changed = False
        for value in values:
            if value in (None, ""):
                shifted.append(value)
                continue
            new = _shift(value, days)
            shifted.append(new if new is not None else value)
            changed = changed or (new is not None and new != value)
        if not changed:
            continue
        sets = ", ".join(f"{c} = ?" for c in columns)
        con.execute(f"UPDATE {table} SET {sets} WHERE rowid = ?", (*shifted, rowid))
        moved += 1
    return moved


def rebase(path: str, day: date | None = None) -> dict[str, int]:
    """Move a demo database's dates onto `day` (today by default). Returns what moved."""
    today = day or date.today()
    out = {"days": 0, "rows": 0}
    con = sqlite3.connect(path)
    try:
        row = con.execute(f"SELECT MAX({ANCHOR[1]}) FROM {ANCHOR[0]} WHERE {ANCHOR[1]} IS NOT NULL AND {ANCHOR[1]} != ''").fetchone()
        if row and row[0]:
            anchor = datetime.strptime(str(row[0])[:10], "%Y-%m-%d").date()
            out["days"] = (today - anchor).days
        if out["days"]:
            tables: dict[str, list[str]] = {}
            for table, column in COLUMNS:
                tables.setdefault(table, []).append(column)
            for table, columns in tables.items():
                out["rows"] += _move_table(con, table, columns, out["days"])
        con.commit()
    finally:
        con.close()
    return out
