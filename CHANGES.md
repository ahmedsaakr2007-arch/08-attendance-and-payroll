# Changes - PayTime

## The kiosk could not clock anyone in (18 December)

**What was wrong.** The shared kiosk types digits on its keypad, but every employee code
carries a letter (E1001, E1002) and the kiosk looked the code up exactly as typed. Typing
1001 for E1001 answered "No employee with that code" for every person in the company, so
the one screen built for a tablet by the door could not clock anyone in or out.

**What changed.**

- The kiosk matches the employee code with or without its leading letter, on the server:
  `UPPER(code) = ? OR UPPER(code) = 'E' || ?`. The keypad keeps typing digits, which is
  what a shop floor needs, and a full code typed on a keyboard still works.
- Two tests in `tests/test_hub.py` (`KioskTests`) call the kiosk route the way the page
  does: digits only, and the full code. Both fail without the change above.

**Proof.**

    python3 -m pytest tests -q
    57 passed

and the real page: typing 1002 and the PIN on the kiosk now answers "Clocked out: Omar
Khaled" instead of the error.
