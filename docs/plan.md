# Plan (PayTime, attendance and payroll)

## Users
| User | What they do |
| --- | --- |
| Employee | Clocks in and out, adds a break, sees hours and shifts, asks for time off, opens payslips, joins benefit plans |
| Admin or manager | Watches who is in, approves timesheets, plans the schedule, decides time off, runs payroll, reads reports |
| Kiosk | A shared tablet where staff clock with an employee code and PIN |

## Look
Modelled on Gusto. Guava #F45D48 is the brand colour, kale #0A8080 carries product actions, with kale tints #E0F2F5 and #8DD3D4, ginger #FFF2DF warms the welcome page, and the Salt greys (#222525 to #FBFAFA) hold the text and surfaces. Layout: a left sidebar with a who-switch, KPI cards with a coloured top edge, tabs and chips, a live board, a week grid for shifts, a printable payslip and a dark kiosk. Light backgrounds always carry dark text and dark backgrounds light text.

## Rules (R1-R20)
See README section 3. Enforced in logic/core.py, timeclock.py, timeoff.py, payroll.py and people.py, covered by tests/test_hub.py.

## Data (24 tables)
meta, settings, departments, locations, job_roles, employees, shifts, time_entries, time_entry_audit, time_off_types, time_off_balances, time_off_requests, holidays, pay_periods, payroll_runs, payslips, payslip_lines, adjustments, benefit_plans, enrollments, tax_brackets, announcements, notifications, activity_log.

## Demo data
First run builds 32 employees in 7 departments and 2 locations, about 2,000 time entries, 2,450 shifts, 40 time off requests, 6 payroll runs (5 paid, 1 draft), benefit plans, holidays and announcements.

## Pages
Admin: Dashboard, Who is in, People, Person, Timesheets, Schedule, Time off, Payroll, Run detail, Payslip, Reports, Benefits, Holidays, Activity, Settings. Employee: Home with the big clock, My time, My pay, Payslip, Time off, My schedule, My profile. Plus the Kiosk.
