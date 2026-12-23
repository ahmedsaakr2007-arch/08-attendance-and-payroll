"""Demo data: 32 employees, 8 weeks of attendance, schedules, time off, benefits and paid payroll runs.

    python data/seed.py [path/to/paytime.db]
"""

from __future__ import annotations

import os
import random
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data.database import Database  # noqa: E402
from logic.hub import PayTimeHub  # noqa: E402

FMT = "%Y-%m-%dT%H:%M"
DEPTS = [("Operations", "#0A8080"), ("Sales", "#F45D48"), ("Engineering", "#3D5AFE"), ("Customer Support", "#E5A100"), ("Finance", "#8E4EC6"), ("Warehouse", "#6C6C72"), ("People", "#2E9E5B")]
ROLES = {"Operations": ["Operations Lead", "Coordinator"], "Sales": ["Account Executive", "Sales Manager"], "Engineering": ["Software Engineer", "Engineering Manager"], "Customer Support": ["Support Agent", "Support Lead"],
         "Finance": ["Accountant", "Finance Manager"], "Warehouse": ["Warehouse Associate", "Shift Supervisor"], "People": ["HR Partner", "HR Director"]}
LOCS = [("Cairo HQ", "Cairo", "Africa/Cairo"), ("Alexandria Hub", "Alexandria", "Africa/Cairo"), ("Dubai Office", "Dubai", "Asia/Dubai")]
NAMES = ["Nadia Hassan", "Omar Khaled", "Layla Mansour", "Youssef Adel", "Mariam Fathy", "Karim Nabil", "Salma Ibrahim", "Tamer Gaber", "Hana Saeed", "Ziad Morsy", "Rana Ashraf", "Mostafa Lotfy", "Dina Farouk", "Ahmed Samir",
         "Farah Younes", "Hossam Ramadan", "Noor El-Din", "Sherif Aziz", "Yara Mahmoud", "Walid Hegazy", "Reem Tawfik", "Amr Sobhy", "Jana Wahba", "Khaled Anwar", "Mai Shawky", "Bassem Fouad", "Lina Kamel", "Hady Selim",
         "Aya Rizk", "Marwan Zaki", "Nour Habib", "Tarek Emad"]
TOP = {"People": "HR Director", "Engineering": "Engineering Manager", "Sales": "Sales Manager", "Finance": "Finance Manager", "Operations": "Operations Lead", "Customer Support": "Support Lead", "Warehouse": "Shift Supervisor"}


def seed(path: str) -> None:
    if os.path.exists(path):
        os.remove(path)
    db = Database(path)
    db.init_schema()
    hub = PayTimeHub(db)
    rnd = random.Random(8)
    today = datetime.now().date()
    hub.fixed_now = None
    db.insert("settings", {"key": "company", "value": "Northwind Logistics"})
    db.insert("meta", {"key": "seeded", "value": today.isoformat()})
    for n, c in DEPTS:
        db.insert("departments", {"name": n, "color": c, "budget_cents": rnd.randint(40, 120) * 100_000})
    dept_id = {r["name"]: r["id"] for r in db.rows("SELECT id, name FROM departments")}
    for dn, titles in ROLES.items():
        for t in titles:
            db.insert("job_roles", {"title": t, "dept_id": dept_id[dn], "color": dict(DEPTS)[dn]})
    role_id = {r["title"]: r["id"] for r in db.rows("SELECT id, title FROM job_roles")}
    for n, c, tz in LOCS:
        db.insert("locations", {"name": n, "city": c, "timezone": tz})
    for name, color, paid, acc, cap in (("Vacation", "#0A8080", 1, 10.0, 160), ("Sick leave", "#F45D48", 1, 6.0, 80), ("Personal day", "#8E4EC6", 1, 2.0, 24), ("Unpaid leave", "#6C6C72", 0, 0, 0)):
        db.insert("time_off_types", {"name": name, "color": color, "paid": paid, "accrual_hours_month": acc, "max_balance_hours": cap})
    for frm, pct in ((0, 0), (1_200_000, 10), (3_000_000, 15), (6_000_000, 20), (11_000_000, 25), (20_000_000, 30)):
        db.insert("tax_brackets", {"from_cents": frm, "rate_pct": pct})
    plans = [("Health Basic", "health", 4500, 12000, 1, 0, 0), ("Health Plus", "health", 8500, 16000, 1, 0, 0), ("Dental", "dental", 1500, 2500, 1, 0, 0), ("Retirement Plan", "retirement", 0, 0, 1, 0, 4), ("Transit Pass", "transit", 2000, 0, 1, 0, 0)]
    for n, k, e, r, pt, p, m in plans:
        db.insert("benefit_plans", {"name": n, "kind": k, "employee_cents": e, "employer_cents": r, "pretax": pt, "pct": p, "match_pct": m})

    # ---- employees
    people: list[dict] = []
    for i, name in enumerate(NAMES):
        dn = [d for d, _ in DEPTS][i % 7] if i >= 7 else [d for d, _ in DEPTS][i]
        titles = ROLES[dn]
        is_top = i < 7
        title = TOP[dn] if is_top else titles[0]
        salaried = dn in ("Engineering", "Finance", "People", "Sales") or is_top
        rate = rnd.randint(52, 135) * 100_000 if salaried else rnd.randint(1450, 3400)
        if is_top and salaried:
            rate = rnd.randint(110, 150) * 100_000
        hired = today - timedelta(days=rnd.randint(30, 365 * 6)) if i > 3 else today - timedelta(days=365 * 7 + i * 30)
        people.append({"name": name, "dept": dn, "title": title, "salaried": salaried, "rate": rate, "hired": hired, "top": is_top})
    # a few recent hires and one leaver
    people[-1]["hired"] = today - timedelta(days=9)
    people[-2]["hired"] = today - timedelta(days=24)
    ids: list[int] = []
    for i, p in enumerate(people):
        mgr = None
        if not p["top"]:
            mgr = next(j + 1 for j, q in enumerate(people) if q["top"] and q["dept"] == p["dept"])
        if p["dept"] == "People" and p["top"]:
            mgr = None
        elif p["top"]:
            mgr = 1
        eid = db.insert("employees", {"code": f"E{1001 + i}", "name": p["name"], "email": p["name"].lower().replace(" ", ".").replace("-", "") + "@northwind.example", "phone": f"+20 10{rnd.randint(10000000, 99999999)}",
                                      "pin": "1234" if i == 0 else f"{rnd.randint(1000, 9999)}", "dept_id": dept_id[p["dept"]], "role_id": role_id[p["title"]], "location_id": [1, 1, 2, 3][i % 4], "manager_id": mgr, "is_admin": 1 if i == 0 else 0,
                                      "pay_type": "salary" if p["salaried"] else "hourly", "rate_cents": p["rate"], "hired": p["hired"].isoformat(), "emergency_contact": "Family contact, +20 100 000 0000",
                                      "status": "active"})
        ids.append(eid)
    # one person who left a few weeks ago
    leaver = db.insert("employees", {"code": "E1099", "name": "Samer Latif", "email": "samer.latif@northwind.example", "phone": "+20 1000000099", "pin": "4321", "dept_id": dept_id["Warehouse"], "role_id": role_id["Warehouse Associate"],
                                     "location_id": 2, "manager_id": 6, "is_admin": 0, "pay_type": "hourly", "rate_cents": 1800, "hired": (today - timedelta(days=800)).isoformat(), "terminated": (today - timedelta(days=33)).isoformat(), "status": "terminated"})
    ids.append(leaver)

    # ---- periods: 14-day periods that end today-ish; the current one contains today
    monday = today - timedelta(days=today.weekday())
    cur_start = monday - timedelta(days=7)
    periods: list[int] = []
    for k in range(-6, 2):
        s = cur_start + timedelta(days=14 * k)
        e = s + timedelta(days=13)
        periods.append(db.insert("pay_periods", {"label": f"{s.strftime('%b %d')} - {e.strftime('%b %d, %Y')}", "start_day": s.isoformat(), "end_day": e.isoformat(), "pay_day": (e + timedelta(days=5)).isoformat()}))
    first_day = cur_start - timedelta(days=14 * 6)
    # holidays
    hol = [(date(today.year, 10, 6), "Armed Forces Day"), (date(today.year, 12, 25), "Winter holiday"), (date(today.year + 1, 1, 1), "New Year's Day"), (date(today.year + 1, 1, 7), "Coptic Christmas"), (date(today.year, 9, 7), "Founders Day")]
    for d, n in hol:
        db.insert("holidays", {"day": d.isoformat(), "name": n, "paid": 1})
    holiday_days = {d.isoformat() for d, _ in hol}

    # ---- time off requests (approved past, pending/approved future)
    leave_days: dict[int, set[str]] = {i: set() for i in ids}
    def add_leave(eid: int, type_id: int, s: date, e: date, status: str, reason: str) -> None:
        wd = hub.working_days(s.isoformat(), e.isoformat())
        if not wd:
            return
        db.insert("time_off_requests", {"emp_id": eid, "type_id": type_id, "start_day": s.isoformat(), "end_day": e.isoformat(), "hours": len(wd) * 8.0, "reason": reason, "status": status,
                                        "requested_at": (datetime.combine(s, datetime.min.time()) - timedelta(days=rnd.randint(3, 20))).strftime("%Y-%m-%dT%H:%M:%S"), "decided_by": 1 if status != "pending" else None,
                                        "decided_at": (datetime.combine(s, datetime.min.time()) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S") if status != "pending" else None})
        if status == "approved":
            leave_days[eid].update(wd)
    for eid in ids[:-3]:
        for _ in range(rnd.randint(0, 2)):
            s = first_day + timedelta(days=rnd.randint(0, 80))
            if s.weekday() > 4:
                s += timedelta(days=7 - s.weekday())
            ln = rnd.choice([1, 1, 2, 3, 5])
            if s + timedelta(days=ln) < today and s.isoformat() not in holiday_days:
                add_leave(eid, rnd.choice([1, 1, 2, 3]), s, s + timedelta(days=ln - 1), "approved", rnd.choice(["Family trip", "Doctor appointment", "Rest days", "Moving house", "Wedding"]))
    for eid in ids[2:12]:
        s = today + timedelta(days=rnd.randint(4, 40))
        if s.weekday() > 4:
            s += timedelta(days=7 - s.weekday())
        add_leave(eid, 1, s, s + timedelta(days=rnd.choice([1, 2, 4])), rnd.choice(["pending", "pending", "approved"]), "Holiday")
    # people on leave today (to make the live board interesting)
    add_leave(ids[9], 2, today - timedelta(days=1 if today.weekday() > 0 else 0), today + timedelta(days=1), "approved", "Flu")

    # ---- shifts and time entries
    day = first_day
    end_day = today + timedelta(days=14)
    pending_days = {(cur_start - timedelta(days=14) + timedelta(days=i)).isoformat() for i in range(0, 14)}
    cur_period_days_start = cur_start.isoformat()
    now = datetime.now().replace(second=0, microsecond=0)
    clocked_in_today = 0
    while day <= end_day:
        iso = day.isoformat()
        weekend = day.weekday() >= 5
        for eid, p in zip(ids[:-1], people):
            if day < p["hired"] or weekend and not (p["dept"] == "Warehouse" and day.weekday() == 5):
                continue
            if iso in leave_days[eid]:
                continue
            start_h = {"Warehouse": 7, "Customer Support": 8, "Operations": 8}.get(p["dept"], 9)
            start = datetime.combine(day, datetime.min.time()) + timedelta(hours=start_h)
            end = start + timedelta(hours=8, minutes=30)
            published = 1 if day <= monday + timedelta(days=13) else 0
            sid = db.insert("shifts", {"emp_id": eid, "day": iso, "start": start.strftime(FMT), "end": end.strftime(FMT), "role_id": db.value("SELECT role_id FROM employees WHERE id = ?", [eid]),
                                       "location_id": db.value("SELECT location_id FROM employees WHERE id = ?", [eid]), "published": published})
            if day > today:
                continue
            if iso in holiday_days and rnd.random() > 0.15:
                continue
            if rnd.random() < 0.035 and day < today:
                continue                                            # absent without notice
            late = 0
            if rnd.random() < 0.13:
                late = rnd.randint(11, 45)
            wiggle = rnd.randint(-8, 4) if not late else late
            cin = start + timedelta(minutes=wiggle)
            cin = hub.round5(cin)
            worked = 8 + (rnd.choice([1, 1.5, 2, 3]) if rnd.random() < 0.14 else 0) - (rnd.choice([0.5, 1]) if rnd.random() < 0.08 else 0)
            cout = hub.round5(cin + timedelta(hours=worked, minutes=30 + rnd.randint(-5, 10)))
            brk = 30
            open_entry = False
            if day == today:
                if cin > now:
                    continue
                if cout > now:
                    open_entry = True
                    clocked_in_today += 1
            if cout <= cin:
                continue
            status = "approved" if iso < (cur_start - timedelta(days=0)).isoformat() else "pending"
            if iso in pending_days:
                status = "approved" if rnd.random() < 0.9 or p["dept"] == "Finance" else "pending"
            if iso < (cur_start - timedelta(days=14)).isoformat():
                status = "approved"
            if day < today - timedelta(days=1) and iso >= cur_period_days_start:
                status = "approved" if rnd.random() < 0.55 else "pending"
            db.insert("time_entries", {"emp_id": eid, "day": iso, "clock_in": cin.strftime(FMT), "clock_out": None if open_entry else cout.strftime(FMT), "break_min": brk, "source": rnd.choice(["web", "web", "kiosk", "mobile"]),
                                       "status": status, "shift_id": sid, "late_min": late if late > 10 else 0, "note": rnd.choice(["", "", "", "Stayed for inventory", "Covered a colleague", "Client call"]) if status != "pending" else "",
                                       "approved_by": 1 if status == "approved" else None})
        day += timedelta(days=1)
    # a couple of manual corrections in the audit trail
    for e in db.rows("SELECT id, emp_id FROM time_entries WHERE source != 'web' ORDER BY id LIMIT 40"):
        db.insert("time_entry_audit", {"entry_id": e["id"], "at": hub.stamp(), "actor": "System", "action": "clock_in", "detail": "kiosk or mobile"})

    # ---- benefits
    for eid in ids[:-1]:
        if rnd.random() < 0.8:
            db.run("INSERT INTO enrollments (emp_id, plan_id, pct, since) VALUES (?, ?, 0, ?)", [eid, rnd.choice([1, 2]), today.isoformat()])
        if rnd.random() < 0.6:
            db.run("INSERT INTO enrollments (emp_id, plan_id, pct, since) VALUES (?, 3, 0, ?)", [eid, today.isoformat()])
        if rnd.random() < 0.65:
            db.run("INSERT INTO enrollments (emp_id, plan_id, pct, since) VALUES (?, 4, ?, ?)", [eid, rnd.choice([3, 4, 5, 6, 8]), today.isoformat()])
        if rnd.random() < 0.3:
            db.run("INSERT INTO enrollments (emp_id, plan_id, pct, since) VALUES (?, 5, 0, ?)", [eid, today.isoformat()])

    # ---- balances (after approved past leave) and a few adjustments
    for eid in ids[:-1]:
        for t, base in ((1, 70), (2, 40), (3, 10)):
            used = float(db.value("SELECT SUM(hours) FROM time_off_requests WHERE emp_id = ? AND type_id = ? AND status = 'approved'", [eid, t], 0.0))
            hub.set_balance(eid, t, max(8.0, round(base + rnd.randint(-20, 40) - used, 1)))
    for k in range(4):
        pid = periods[k]
        for _ in range(5):
            eid = rnd.choice(ids[:-1])
            hub.add_adjustment(eid, pid, rnd.choice(["bonus", "bonus", "reimbursement", "deduction"]), rnd.choice(["Performance", "Referral", "Taxi expenses", "Uniform", "Training materials", "Spot award"]), rnd.randint(5, 40) * 1000)
    hub.add_adjustment(ids[5], periods[6], "bonus", "Welcome gift", 25_000)

    # ---- payroll runs: the oldest 6 periods are paid
    for pid in periods[:5]:
        rid = hub.create_run(pid)
        hub.approve_run(rid)
        hub.pay_run(rid)
    # the period that just ended has a draft run that is waiting for approval
    hub.create_run(periods[5])

    # ---- announcements, notifications, activity
    for title, body, pinned in (("Payroll calendar for the quarter", "Pay day is five days after each period closes. Approve your timesheet before Friday.", 1), ("New kiosk at the Alexandria hub", "Use your 4 digit PIN on the kiosk by the entrance to clock in and out.", 0),
                                ("Open enrollment", "Pick or change your health plan and retirement percentage before the end of the month.", 0), ("Holiday schedule published", "See the Holidays page for the paid holidays of the year.", 0)):
        db.insert("announcements", {"title": title, "body": body, "posted_at": (datetime.now() - timedelta(days=rnd.randint(1, 20))).strftime("%Y-%m-%dT%H:%M:%S"), "pinned": pinned})
    # each paid run already sent its own notice with the payslip link; no generic copy here
    hub.notify(1, "Time off requests are waiting for your decision", "#/a/timeoff")
    hub.log("Admin", "Demo data loaded", f"{len(ids) - 1} employees")
    db.close()


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else Database().path
    seed(out)
    print("Seeded", out)
