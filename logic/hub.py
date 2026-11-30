"""PayTimeHub: the one object the UI tier talks to. It joins time clock, time off, payroll and people logic."""

from logic.people import People


class PayTimeHub(People):
    pass
