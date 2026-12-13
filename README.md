# PayTime

Attendance and payroll for a small company: people clock in and out with a PIN on a shared screen, a manager fixes and approves the week, and payroll turns the approved hours into a run with payslips.

![Clock in and out: the button, the running hours this week and the shift for today](docs/screenshots/01-clock-in-out.png)

![The timesheet: each day beside the shift it was scheduled for, with the difference, the late minutes and the approval state](docs/screenshots/02-timesheet.png)

![A payroll run: regular and overtime hours, the hourly or annual rate, gross, deductions and net for every person](docs/screenshots/03-payroll-run.png)

Overtime, the late grace, rounding, unpaid breaks, holiday and weekend multipliers and the social percentages are all set on the Settings screen, and the payroll maths reads them from there, so changing a rule changes the next run without touching code.

The app ships with a sample database that is made up: the people, shifts, time entries and payroll figures in the screenshots and in a fresh install are demo data, not a real company's records. Delete the database file to start from an empty one.
---

## Desktop window

`python app.py` opens the app in a window of its own, never in a browser tab:

1. **pywebview** - a real desktop window (WebView2 on Windows). Install it once with
   `pip install pywebview`. The app still runs without it.
2. **Microsoft Edge or Google Chrome in app mode** - a window with no tabs and no
   address bar, used when pywebview is not installed.
3. **Your default browser** - the last resort, so the app always opens.

The server picks a free port every time, so all the projects can run at the same
time. Closing the window stops the server.

| Switch | What it does |
|---|---|
| `python app.py` | open the app window (the normal way) |
| `python app.py --browser` | use the default browser instead of a window |
| `python app.py --no-window` | serve only, open nothing (tests, servers) |
| `python app.py --check` | build everything and exit |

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

## Licence

MIT, in [LICENSE](LICENSE).
