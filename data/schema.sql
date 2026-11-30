-- PayTime: attendance and payroll. Money is stored in cents, times as local 'YYYY-MM-DDTHH:MM'.
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, color TEXT NOT NULL DEFAULT '#0A8080', budget_cents INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, city TEXT NOT NULL, timezone TEXT NOT NULL DEFAULT 'UTC');
CREATE TABLE IF NOT EXISTS job_roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL UNIQUE, dept_id INTEGER NOT NULL REFERENCES departments(id), color TEXT NOT NULL DEFAULT '#F45D48');

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    phone TEXT NOT NULL DEFAULT '',
    pin TEXT NOT NULL,
    dept_id INTEGER NOT NULL REFERENCES departments(id),
    role_id INTEGER NOT NULL REFERENCES job_roles(id),
    location_id INTEGER NOT NULL REFERENCES locations(id),
    manager_id INTEGER REFERENCES employees(id),
    is_admin INTEGER NOT NULL DEFAULT 0 CHECK (is_admin IN (0, 1)),
    pay_type TEXT NOT NULL CHECK (pay_type IN ('hourly', 'salary')),
    rate_cents INTEGER NOT NULL CHECK (rate_cents > 0),      -- hourly: per hour; salary: per year
    hired TEXT NOT NULL,
    terminated TEXT,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'on_leave', 'terminated')),
    emergency_contact TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS shifts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    day TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
    role_id INTEGER REFERENCES job_roles(id), location_id INTEGER REFERENCES locations(id),
    published INTEGER NOT NULL DEFAULT 1, note TEXT NOT NULL DEFAULT '',
    CHECK (end > start));

CREATE TABLE IF NOT EXISTS time_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    clock_in TEXT NOT NULL,
    clock_out TEXT,
    break_min INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'web' CHECK (source IN ('web', 'kiosk', 'mobile', 'manual')),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    shift_id INTEGER REFERENCES shifts(id) ON DELETE SET NULL,
    late_min INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    approved_by INTEGER REFERENCES employees(id),
    CHECK (clock_out IS NULL OR clock_out > clock_in));
CREATE INDEX IF NOT EXISTS ix_te_emp_day ON time_entries(emp_id, day);

CREATE TABLE IF NOT EXISTS time_entry_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT, entry_id INTEGER NOT NULL REFERENCES time_entries(id) ON DELETE CASCADE,
    at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');

CREATE TABLE IF NOT EXISTS time_off_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, color TEXT NOT NULL, paid INTEGER NOT NULL DEFAULT 1,
    accrual_hours_month REAL NOT NULL DEFAULT 0, max_balance_hours REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS time_off_balances (
    emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, type_id INTEGER NOT NULL REFERENCES time_off_types(id),
    hours REAL NOT NULL DEFAULT 0, PRIMARY KEY (emp_id, type_id));
CREATE TABLE IF NOT EXISTS time_off_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, type_id INTEGER NOT NULL REFERENCES time_off_types(id),
    start_day TEXT NOT NULL, end_day TEXT NOT NULL, hours REAL NOT NULL, reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'denied', 'cancelled')),
    requested_at TEXT NOT NULL, decided_by INTEGER REFERENCES employees(id), decided_at TEXT, decision_note TEXT NOT NULL DEFAULT '',
    CHECK (end_day >= start_day));
CREATE TABLE IF NOT EXISTS holidays (
    day TEXT PRIMARY KEY, name TEXT NOT NULL, paid INTEGER NOT NULL DEFAULT 1);

CREATE TABLE IF NOT EXISTS pay_periods (
    id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT NOT NULL, start_day TEXT NOT NULL, end_day TEXT NOT NULL, pay_day TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'approved', 'paid')), UNIQUE (start_day, end_day));
CREATE TABLE IF NOT EXISTS payroll_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, period_id INTEGER NOT NULL REFERENCES pay_periods(id),
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'paid')),
    created_at TEXT NOT NULL, approved_at TEXT, paid_at TEXT, created_by TEXT NOT NULL DEFAULT 'Admin',
    gross_cents INTEGER NOT NULL DEFAULT 0, deductions_cents INTEGER NOT NULL DEFAULT 0, net_cents INTEGER NOT NULL DEFAULT 0, employer_cost_cents INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS payslips (
    id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER NOT NULL REFERENCES payroll_runs(id) ON DELETE CASCADE,
    emp_id INTEGER NOT NULL REFERENCES employees(id), code TEXT NOT NULL UNIQUE,
    regular_hours REAL NOT NULL DEFAULT 0, ot_hours REAL NOT NULL DEFAULT 0, dt_hours REAL NOT NULL DEFAULT 0, holiday_hours REAL NOT NULL DEFAULT 0, pto_hours REAL NOT NULL DEFAULT 0,
    gross_cents INTEGER NOT NULL DEFAULT 0, pretax_cents INTEGER NOT NULL DEFAULT 0, tax_cents INTEGER NOT NULL DEFAULT 0, social_cents INTEGER NOT NULL DEFAULT 0,
    other_deductions_cents INTEGER NOT NULL DEFAULT 0, net_cents INTEGER NOT NULL DEFAULT 0, employer_cents INTEGER NOT NULL DEFAULT 0,
    UNIQUE (run_id, emp_id));
CREATE TABLE IF NOT EXISTS payslip_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT, payslip_id INTEGER NOT NULL REFERENCES payslips(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('earning', 'pretax', 'tax', 'deduction', 'employer')), label TEXT NOT NULL,
    qty REAL NOT NULL DEFAULT 0, rate_cents INTEGER NOT NULL DEFAULT 0, amount_cents INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, period_id INTEGER NOT NULL REFERENCES pay_periods(id),
    kind TEXT NOT NULL CHECK (kind IN ('bonus', 'reimbursement', 'deduction', 'advance')), label TEXT NOT NULL, amount_cents INTEGER NOT NULL CHECK (amount_cents > 0), created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS benefit_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, kind TEXT NOT NULL CHECK (kind IN ('health', 'dental', 'retirement', 'transit')),
    employee_cents INTEGER NOT NULL DEFAULT 0, employer_cents INTEGER NOT NULL DEFAULT 0, pretax INTEGER NOT NULL DEFAULT 1, pct REAL NOT NULL DEFAULT 0, match_pct REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS enrollments (
    emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, plan_id INTEGER NOT NULL REFERENCES benefit_plans(id), pct REAL NOT NULL DEFAULT 0, since TEXT NOT NULL,
    PRIMARY KEY (emp_id, plan_id));
CREATE TABLE IF NOT EXISTS tax_brackets (
    id INTEGER PRIMARY KEY AUTOINCREMENT, from_cents INTEGER NOT NULL, rate_pct REAL NOT NULL);

CREATE TABLE IF NOT EXISTS announcements (
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, body TEXT NOT NULL, posted_at TEXT NOT NULL, pinned INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, at TEXT NOT NULL, text TEXT NOT NULL, link TEXT NOT NULL DEFAULT '', seen INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
