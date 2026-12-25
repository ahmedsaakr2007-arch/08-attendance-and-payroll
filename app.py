"""PayTime - attendance and payroll (entry point).

    python app.py           try a desktop window, fall back to a browser (untested paths)
    python app.py --browser open it in the default browser instead
    python app.py --check   initialise the database if needed, print the route count, exit
"""

from __future__ import annotations

import os
import sys

from data.database import Database
from data.seed import seed
from logic.hub import PayTimeHub


def get_hub() -> PayTimeHub:
    db = Database()
    if not os.path.exists(db.path):        # first run: build and fill the database
        print("Empty database - loading sample data (a few seconds) ...")
        seed(db.path)
    db.connect()
    hub = PayTimeHub(db)
    return hub


def main() -> int:
    hub = get_hub()
    from ui.api import build_routes
    from ui.server import make_server
    routes = build_routes(hub)
    if "--check" in sys.argv:
        print("App built OK:", len(routes), "actions")
        return 0
    from ui.desktop import run
    return run("PayTime", lambda port: make_server(routes, "127.0.0.1", port))


if __name__ == "__main__":
    raise SystemExit(main())
