"""UI tier: the JSON actions the web page calls. Each one is a thin wrapper over PayTimeHub."""

from __future__ import annotations

from typing import Any, Callable

from logic.hub import PayTimeHub


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def build_routes(hub: PayTimeHub) -> dict[str, Callable[[dict, dict], Any]]:
    def emp(q: dict, b: dict) -> int:
        return _int(q.get("emp", b.get("emp")), 1) or 1

    def actor(q: dict, b: dict) -> str:
        return str(hub.emp(emp(q, b))["name"])

    def admin_only(q: dict, b: dict) -> None:
        hub.need(bool(hub.emp(emp(q, b))["is_admin"]) or bool(hub.db.value("SELECT 1 FROM employees WHERE manager_id = ?", [emp(q, b)], 0)), "Only managers and admins can do this.")

    def guarded(fn: Callable[[dict, dict], Any]) -> Callable[[dict, dict], Any]:
        def inner(q: dict, b: dict) -> Any:
            admin_only(q, b)
            return fn(q, b)
        return inner

    def kiosk(q: dict, b: dict) -> Any:
        # The kiosk keypad types digits only, while an employee code carries its letter
        # (E1001). Match the code with or without that letter so the tablet can clock
        # anyone in; a full code typed on a keyboard still works.
        typed = str(b.get("code", "")).strip().upper()
        e = hub.db.row("SELECT id FROM employees WHERE UPPER(code) = ? OR UPPER(code) = 'E' || ?",
                       [typed, typed])
        hub.need(e is not None, "No employee with that code.")
        assert e is not None
        if hub.open_entry(e["id"]):
            r = hub.clock_out(e["id"], "kiosk", str(b.get("pin", "")))
            return {"action": "out", "name": hub.emp(e["id"])["name"], **r}
        r = hub.clock_in(e["id"], "kiosk", str(b.get("pin", "")))
        return {"action": "in", "name": hub.emp(e["id"])["name"], **r}

    def signin(q: dict, b: dict) -> Any:
        """Check the demo credentials without changing anything."""
        typed = str(b.get("code", "")).strip().upper()
        e = hub.db.row("SELECT id, name, pin, is_admin FROM employees WHERE UPPER(code) = ? OR UPPER(code) = 'E' || ?",
                       [typed, typed])
        hub.need(e is not None, "No employee with that code.")
        hub.need(str(b.get("pin", "")) == e["pin"], "Wrong PIN.")
        return {"id": e["id"], "name": e["name"], "is_admin": bool(e["is_admin"])}

    def report_range(q: dict, b: dict) -> Any:
        today = hub.today()
        return hub.reports(q.get("start") or today[:8] + "01", q.get("end") or today)

    def week_start(q: dict) -> str:
        from datetime import timedelta
        n = hub.now().date()
        return q.get("start") or (n - timedelta(days=n.weekday())).isoformat()

    routes: dict[str, Callable[[dict, dict], Any]] = {
        # session, lookups
        "/api/who": lambda q, b: hub.who(),
        "/api/signin": signin,
        "/api/lookups": lambda q, b: hub.lookups(),
        "/api/search": lambda q, b: hub.search(q.get("q", "")),
        "/api/settings": lambda q, b: hub.get_settings(),
        "/api/settings/save": lambda q, b: hub.save_settings(b.get("rules") or {}, b.get("company")),
        "/api/notifications": lambda q, b: hub.notifications(emp(q, b)),
        "/api/notifications/seen": lambda q, b: hub.mark_seen(emp(q, b)),
        # employee self service
        "/api/home": lambda q, b: hub.home(emp(q, b)),
        "/api/clock/status": lambda q, b: hub.status_of(emp(q, b)),
        "/api/clock/in": lambda q, b: hub.clock_in(emp(q, b), "web", None, b.get("note", "")),
        "/api/clock/out": lambda q, b: hub.clock_out(emp(q, b), "web", None, b.get("break_min")),
        "/api/clock/break": lambda q, b: hub.add_break(emp(q, b), _int(b.get("minutes"))),
        "/api/kiosk": kiosk,
        "/api/my/entries": lambda q, b: hub.entries(emp(q, b), q.get("start", ""), q.get("end", "")),
        "/api/my/payslips": lambda q, b: hub.my_payslips(emp(q, b)),
        "/api/my/timeoff": lambda q, b: {"balances": hub.balances(emp(q, b)), "requests": hub.requests(emp(q, b))},
        "/api/timeoff/request": lambda q, b: hub.request_off(emp(q, b), _int(b.get("type_id")), b.get("start_day", ""), b.get("end_day", ""), b.get("reason", ""), b.get("hours")),
        "/api/timeoff/cancel": lambda q, b: hub.cancel(_int(b.get("id"))),
        "/api/my/schedule": lambda q, b: hub.schedule(week_start(q), 7, 0),
        "/api/profile": lambda q, b: hub.profile(_int(q.get("id"), emp(q, b))),
        "/api/enroll": lambda q, b: hub.enroll(emp(q, b) if not b.get("emp_id") else _int(b.get("emp_id")), _int(b.get("plan_id")), float(b.get("pct", 0) or 0)),
        "/api/unenroll": lambda q, b: hub.unenroll(_int(b.get("emp_id"), emp(q, b)), _int(b.get("plan_id"))),
        # admin console
        "/api/dashboard": guarded(lambda q, b: hub.dashboard()),
        "/api/live": guarded(lambda q, b: hub.live()),
        "/api/employees": guarded(lambda q, b: hub.employees(q.get("q", ""), _int(q.get("dept_id")), q.get("status", ""), _int(q.get("location_id")))),
        "/api/employee/save": guarded(lambda q, b: hub.save_employee(b, _int(b.get("id")) or None)),
        "/api/employee/terminate": guarded(lambda q, b: hub.terminate(_int(b.get("id")), b.get("day", hub.today()))),
        "/api/employee/reinstate": guarded(lambda q, b: hub.reinstate(_int(b.get("id")))),
        "/api/entries": guarded(lambda q, b: hub.entries(_int(q.get("emp_id")) or None, q.get("start", ""), q.get("end", ""), q.get("status", ""), _int(q.get("dept_id")), q.get("q", ""))),
        "/api/entry/add": guarded(lambda q, b: hub.add_entry(_int(b.get("emp_id")), b.get("clock_in", ""), b.get("clock_out", ""), _int(b.get("break_min")), b.get("note", ""), actor(q, b))),
        "/api/entry/edit": guarded(lambda q, b: hub.edit_entry(_int(b.get("id")), b.get("clock_in", ""), b.get("clock_out") or None, _int(b.get("break_min")), b.get("note", ""), actor(q, b))),
        "/api/entry/delete": guarded(lambda q, b: hub.delete_entry(_int(b.get("id")), actor(q, b))),
        "/api/entry/status": guarded(lambda q, b: hub.set_status([int(i) for i in b.get("ids", [])], b.get("status", "approved"), actor(q, b))),
        "/api/entry/approve-all": guarded(lambda q, b: hub.approve_all_pending(b.get("start", ""), b.get("end", ""), actor(q, b))),
        "/api/entry/audit": guarded(lambda q, b: hub.entry_audit(_int(q.get("id")))),
        "/api/schedule": guarded(lambda q, b: hub.schedule(week_start(q), _int(q.get("days"), 7) or 7, _int(q.get("dept_id")))),
        "/api/shift/save": guarded(lambda q, b: hub.save_shift(_int(b.get("emp_id")), b.get("day", ""), b.get("start", ""), b.get("end", ""), _int(b.get("role_id")) or None, _int(b.get("id")) or None, bool(b.get("published", True)), b.get("note", ""))),
        "/api/shift/delete": guarded(lambda q, b: hub.delete_shift(_int(b.get("id")))),
        "/api/schedule/publish": guarded(lambda q, b: hub.publish_week(b.get("start", ""))),
        "/api/schedule/copy": guarded(lambda q, b: hub.copy_week(b.get("from", ""), b.get("to", ""))),
        "/api/timeoff": guarded(lambda q, b: hub.requests(0, q.get("status", ""))),
        "/api/timeoff/decide": guarded(lambda q, b: hub.decide(_int(b.get("id")), bool(b.get("approve")), b.get("note", ""), actor(q, b))),
        "/api/timeoff/calendar": guarded(lambda q, b: hub.calendar(q.get("month") or hub.today()[:7])),
        "/api/timeoff/balance": guarded(lambda q, b: hub.set_balance(_int(b.get("emp_id")), _int(b.get("type_id")), float(b.get("hours", 0)))),
        "/api/timeoff/accrue": guarded(lambda q, b: hub.accrue(b.get("month") or hub.today()[:7])),
        "/api/periods": guarded(lambda q, b: hub.periods()),
        "/api/period/create": guarded(lambda q, b: hub.create_period(b.get("start", ""), b.get("end", ""), b.get("pay_day", ""), b.get("label", ""))),
        "/api/period/next": guarded(lambda q, b: hub.next_period()),
        "/api/period/reopen": guarded(lambda q, b: hub.reopen_period(_int(b.get("id")))),
        "/api/preview": guarded(lambda q, b: hub.preview(_int(q.get("period_id")))),
        "/api/runs": guarded(lambda q, b: hub.runs()),
        "/api/run": guarded(lambda q, b: hub.run_detail(_int(q.get("id")))),
        "/api/run/create": guarded(lambda q, b: hub.create_run(_int(b.get("period_id")), actor(q, b))),
        "/api/run/recalc": guarded(lambda q, b: hub.recalc_run(_int(b.get("id")))),
        "/api/run/approve": guarded(lambda q, b: hub.approve_run(_int(b.get("id")), actor(q, b))),
        "/api/run/pay": guarded(lambda q, b: hub.pay_run(_int(b.get("id")), actor(q, b))),
        "/api/run/delete": guarded(lambda q, b: hub.delete_run(_int(b.get("id")))),
        "/api/payslip": lambda q, b: hub.payslip(q.get("code", "")),
        "/api/adjustments": guarded(lambda q, b: hub.adjustments(_int(q.get("period_id")))),
        "/api/adjustment/add": guarded(lambda q, b: hub.add_adjustment(_int(b.get("emp_id")), _int(b.get("period_id")), b.get("kind", "bonus"), b.get("label", ""), _int(b.get("amount_cents")))),
        "/api/adjustment/delete": guarded(lambda q, b: hub.delete_adjustment(_int(b.get("id")))),
        "/api/plans": lambda q, b: hub.plans(),
        "/api/holidays": lambda q, b: hub.holidays(),
        "/api/holiday/save": guarded(lambda q, b: hub.save_holiday(b.get("day", ""), b.get("name", ""), bool(b.get("paid", True)))),
        "/api/holiday/delete": guarded(lambda q, b: hub.delete_holiday(b.get("day", ""))),
        "/api/announcements": lambda q, b: hub.announcements(),
        "/api/announcement/post": guarded(lambda q, b: hub.post_announcement(b.get("title", ""), b.get("body", ""), bool(b.get("pinned")))),
        "/api/activity": guarded(lambda q, b: hub.activity()),
        "/api/reports": guarded(report_range),
    }
    return routes
