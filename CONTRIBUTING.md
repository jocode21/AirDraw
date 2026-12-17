# Contributing to AirDraw

Thanks for helping with the glove. Short version:

1. **Fork** this repo, clone your fork.
2. Make your change on a **new branch** (for example `fix/cursor-smoothing`).
3. Test it: run the app in simulation mode (`python3 main.py`), and with the real glove if your change touches hardware, receiver or firmware.
4. Open a **pull request** with a short note: what you changed, why, and how you tested it.

## Ground rules

- **Pins and packet format are locked** (see the wiring table and JSON format in the README). Firmware, app and report all depend on them. Change them only with a clear reason, stated in the pull request.
- **Simulation must never move the real cursor.** Real Windows control stays opt-in and hardware-only.
- **No invented numbers.** If something is not measured yet (range, accuracy, battery life), say so plainly.
- **Safety first with the battery:** single 3.7 V cell, TP4056 charging, never raw battery to the 3.3 V pin, never wear while charging.
- Keep words plain and simple in the app and docs.
