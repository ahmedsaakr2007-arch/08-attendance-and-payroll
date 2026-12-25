# PayTime

Attendance and payroll for a small company: people clock in and out with a PIN on a shared screen, a manager can correct entries and approve them, and payroll turns the hours recorded in the period into a run with payslips. Rejected entries are left out; entries still waiting for approval are included in the calculation, and a run cannot be approved while anyone is still clocked in or an entry is waiting, at which point it recalculates before it is approved.

![My time history: every entry with its hours, late minutes, source and approval state](docs/screenshots/01-clock-in-out.png)

![The timesheet: each day beside the shift it was scheduled for, with the difference, the late minutes and the approval state](docs/screenshots/02-timesheet.png)

![A payroll run: regular and overtime hours, the hourly or annual rate, gross, deductions and net for every person](docs/screenshots/03-payroll-run.png)

![The kiosk at rest, cropped from the shipped build: the employee-code field is empty and shows its greyed placeholder, the keypad sits under the live clock, and the crop cuts off the demo-account hint below it. Nothing in the interface was painted out or altered.](docs/screenshots/04-kiosk-clock-in.png)

Overtime, the late grace, rounding, unpaid breaks, holiday and weekend multipliers and the social percentages are all set on the Settings screen, and the payroll maths reads them from there, so changing a rule changes the next run without touching code.

The app ships with a sample database that is made up: the people, shifts, time entries and payroll figures in the screenshots and in a fresh install are demo data, not a real company's records. A missing database is not an empty one: the next start recreates the file and fills it with the same demo data. To start with no records at all, point `APP_DB` at a filename that is new and unused, create the schema through the app's own method, then start with the variable aimed at that same file and open the address it prints. These are the exact commands, run in a bash shell on 64-bit Linux. This is a Linux example: the same three steps work in any shell that can set an environment variable, with a path that exists on that machine.

    export APP_DB=/tmp/paytime-fresh.db
    python -c "from data.database import Database; Database().init_schema()"
    python app.py --no-window

Because the file now exists, the app does not seed it. It starts on an empty schema: no employees, no settings, no admin account. Every screen answers that no employee exists and the kiosk answers that no code matches, so there is nothing to sign in as until a person is added.
---

## What was tested

Tested: `python app.py --no-window` on 64-bit Linux with Python 3.10.12, serving on `127.0.0.1` at a free port, driven in headless Chrome, plus the automated tests (`python -m pytest tests`).

Not tested: the pywebview window, the Edge or Chrome app-mode window, and any Windows run. No executable was built, so nothing here is evidence that the Windows path works.

## Desktop window

`python app.py` tries to open a desktop window, in this order: pywebview if it is installed, then Edge or Chrome in app mode, then the default browser as the last resort. **None of those three window paths has been run.** The only path tested is `python app.py --no-window` followed by opening the printed address in a browser.

1. **pywebview** - a real desktop window (WebView2 on Windows). Install it once with
   `pip install pywebview`. The app still runs without it.
2. **Microsoft Edge or Google Chrome in app mode** - a window with no tabs and no
   address bar, used when pywebview is not installed.
The server picks a free port every time, so all the projects can run at the same
time. Closing the window stops the server.

| Switch | What it does |
|---|---|
| `python app.py` | try to open a desktop window; the window paths are untested |
| `python app.py --browser` | use the default browser instead of a window |
| `python app.py --no-window` | serve only, open nothing (tests, servers) |
| `python app.py --check` | initialise the database if it is missing, print the number of API routes, and exit: a startup and route check, not a build, and it produces no artifact |

**This Windows build recipe is documented, not verified.** No executable was built or run for this package: the settings below are the intended path, not a tested one, and the desktop window itself was not exercised.

Building the .exe with auto-py-to-exe: **One File**, **Window Based**, Script
Location `app.py`, Additional Files `web` -> `web` and `data` -> `data`, an icon of your own
(this repository does not ship one), and in Advanced -> Hidden Imports add `webview`,
`webview.platforms.winforms`, `webview.platforms.edgechromium`, `clr` and
`clr_loader`. PyInstaller's bundled hooks then copy the WebView2 and .NET files
by themselves.

## Diagrams

The four design diagrams for the project, drawn before the build, are in `docs/`:

![Use case diagram](docs/01-use-case-diagram.png)
![Activity diagram](docs/02-activity-diagram.png)
![Sequence diagram](docs/03-sequence-diagram.png)
![Data flow diagram](docs/04-data-flow-diagram.png)
