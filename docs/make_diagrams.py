"""Regenerate the four PayTime diagrams (needs Graphviz `dot` and matplotlib).

    python docs/make_diagrams.py
"""

from __future__ import annotations

import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "DejaVu Sans"
HEAD = f'bgcolor="white"; node [fontname="{FONT}", fontsize=11]; edge [fontname="{FONT}", fontsize=9, color="#54657a"];'

USE_CASE = f"""digraph usecase {{ rankdir=LR; {HEAD}
  emp [label="Employee", shape=box, style="rounded,filled", fillcolor="#E0F2F5"];
  adm [label="Admin or manager", shape=box, style="rounded,filled", fillcolor="#FFF3EF"];
  kio [label="Kiosk", shape=box, style="rounded,filled", fillcolor="#E6E6E6"];
  node [shape=ellipse, style=filled, fillcolor="white", color="#0A8080"];
  a1 [label="Clock in and out, add a break"]; a2 [label="See hours and shifts"]; a3 [label="Ask for time off"]; a4 [label="Open payslips"]; a5 [label="Join benefit plans"];
  node [color="#F45D48"];
  b1 [label="Watch who is in"]; b2 [label="Approve timesheets"]; b3 [label="Plan and publish the schedule"]; b4 [label="Decide time off"]; b5 [label="Run, approve and pay payroll"]; b6 [label="Reports, benefits, holidays"];
  c1 [label="Clock with code and PIN"];
  emp -> a1; emp -> a2; emp -> a3; emp -> a4; emp -> a5; adm -> b1; adm -> b2; adm -> b3; adm -> b4; adm -> b5; adm -> b6; kio -> c1;
}}"""

DATA_FLOW = f"""digraph dfd {{ rankdir=LR; {HEAD}
  user [label="Employee, admin or kiosk", shape=box];
  web [label="Browser app\\n(HTML, CSS, JS)", shape=ellipse, style=filled, fillcolor="#E0F2F5"];
  api [label="JSON API\\n(68 routes)", shape=ellipse, style=filled, fillcolor="#FFF3EF"];
  hub [label="PayTimeHub\\nrules R1-R20", shape=ellipse, style=filled, fillcolor="#FFF2DF"];
  db [label="SQLite\\n24 tables", shape=cylinder, style=filled, fillcolor="#E6E1D0"];
  user -> web [label="clicks"]; web -> api [label="fetch"]; api -> hub [label="call"]; hub -> db [label="SQL"]; db -> hub; hub -> api; api -> web [label="JSON"];
}}"""

ACTIVITY = f"""digraph act {{ rankdir=TB; {HEAD} node [shape=box, style="rounded,filled", fillcolor="white", color="#0A8080"];
  subgraph cluster_u {{ label="Admin"; style=filled; fillcolor="#E0F2F5"; a1 [label="Approve time entries"]; a2 [label="Preview the pay period"]; a3 [label="Create the run"]; a4 [label="Approve, then pay"]; }}
  subgraph cluster_s {{ label="System"; style=filled; fillcolor="#FFF3EF"; b1 [label="R4-R6: regular, overtime, double time, holiday"]; b2 [label="R14-R17: tax, social, benefits"]; b3 [label="R10: no pending entries"]; b4 [label="R9, R19: lock hours, paid run is read-only"]; }}
  a1 -> b1 -> a2 -> b2 -> a3 -> b3 -> a4 -> b4;
}}"""

def render_dot(name: str, src: str) -> None:
    path = os.path.join(HERE, name + ".dot")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src)
    subprocess.run(["dot", "-Tpng", "-Gdpi=130", path, "-o", os.path.join(HERE, name + ".png")], check=True)


def sequence() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    actors = ["Admin", "Browser", "API", "PayTimeHub", "SQLite"]
    msgs = [(0, 1, "press Create payroll run"), (1, 2, "POST /api/run/create"), (2, 3, "create_run()"), (3, 4, "read time_entries, shifts, plans"), (4, 3, "rows"), (3, 3, "split hours, tax, deductions"), (3, 4, "INSERT runs, payslips, lines"), (3, 2, "run id"), (2, 1, "JSON"), (0, 1, "Approve, then Pay"), (1, 2, "POST /api/run/pay"), (3, 4, "lock hours, mark paid"), (1, 0, "payslips for everyone")]
    fig, ax = plt.subplots(figsize=(11, 7))
    for i, a in enumerate(actors):
        ax.text(i, 0.3, a, ha="center", fontsize=11, bbox=dict(boxstyle="round", fc="#E4E6FF", ec="#545BFE"))
        ax.plot([i, i], [0, -len(msgs) - 0.5], color="#9ca3af", lw=1, ls="--")
    for n, (a, b, t) in enumerate(msgs):
        y = -n - 0.5
        ax.annotate("", xy=(b, y), xytext=(a, y), arrowprops=dict(arrowstyle="->", color="#545BFE"))
        ax.text((a + b) / 2, y + 0.1, t, ha="center", fontsize=9)
    ax.set_xlim(-0.5, 4.5)
    ax.set_ylim(-len(msgs) - 1, 1)
    ax.axis("off")
    fig.savefig(os.path.join(HERE, "03-sequence-diagram.png"), dpi=130, bbox_inches="tight")


if __name__ == "__main__":
    render_dot("01-use-case-diagram", USE_CASE)
    render_dot("02-activity-diagram", ACTIVITY)
    render_dot("04-data-flow-diagram", DATA_FLOW)
    sequence()
