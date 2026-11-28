"""Checks how your REAL model scores the demo attack scenarios (no server, database or login needed).

    python scripts\\try_scenarios.py
Shows the risk score after each simulated attack day, following a 14-day normal baseline.
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.services import scenarios  # noqa: E402
from app.services.model import model_service  # noqa: E402
from app.services.stream import StreamEngine  # noqa: E402

model_service.load()
if not model_service.ready:
    sys.exit("Model files not found in the data folder.")

for kind in ("usb_exfiltration", "email_leak", "job_hunting"):
    eng, user, day = StreamEngine(), "TRY001", pd.Timestamp("2026-10-01")

    def run(scenario, n):
        global day
        out = []
        for _ in range(n):
            while day.dayofweek >= 5:
                day += pd.Timedelta(days=1)
            eng.ingest(scenarios.day_events(user, day, scenario))
            eng.finalize(user)
            out.append(eng.latest[user]["score"])
            day += pd.Timedelta(days=1)
        return out

    base = run("normal", 14)
    attack = run(kind, 8)
    print(f"{kind:17s} baseline last day {base[-1]:5.1f} | attack days 1-8: " + "  ".join(f"{s:5.1f}" for s in attack))
print("\nScore of 30+ is Medium, 70+ is High.")
