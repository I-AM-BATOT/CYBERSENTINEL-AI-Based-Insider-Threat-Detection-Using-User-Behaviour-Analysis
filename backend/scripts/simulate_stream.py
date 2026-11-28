"""Log forwarder for demos: replays real CERT user-days to the running API as a live event stream.

The API scores every event batch as it arrives and pushes alerts to the dashboard (/ws/live).
Events are reconstructed from your saved daily features (see app/services/replay.py), not the original raw logs.

    python scripts/simulate_stream.py                       # auto-picks an interesting 7-day window
    python scripts/simulate_stream.py --start 2010-10-18 --days 7 --users 25 --rate 150
"""
import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.services.replay import _COLS, events_from_features  # noqa: E402


def pick_window(scores: pd.DataFrame, days: int) -> pd.Timestamp:
    """Start of the window (with 30+ days of earlier history) that contains the most high-risk days."""
    earliest = scores["day"].min() + pd.Timedelta(days=30)
    hi = scores[scores["risk_score"] >= 70]
    best, best_n = earliest, -1
    for d in sorted(hi["day"].unique()):
        start = max(pd.Timestamp(d) - pd.Timedelta(days=2), earliest)
        n = int(((hi["day"] >= start) & (hi["day"] < start + pd.Timedelta(days=days))).sum())
        if n > best_n:
            best, best_n = start, n
    return best


def pick_users(scores: pd.DataFrame, start, end, n: int, seed: int) -> list[str]:
    w = scores[(scores["day"] >= start) & (scores["day"] < end)]
    peak = w.groupby("user")["risk_score"].max().sort_values(ascending=False)
    hot = list(peak[peak >= 30].index[: max(1, int(n * 0.6))])
    rest = [u for u in peak.index if u not in hot]
    rng = np.random.default_rng(seed)
    cold = list(rng.choice(rest, size=min(len(rest), n - len(hot)), replace=False)) if rest else []
    return hot + cold


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--username", default="admin")
    ap.add_argument("--password", default="admin123")
    ap.add_argument("--data-dir", default=str(ROOT / "data"))
    ap.add_argument("--start", default="auto", help="first day to stream (YYYY-MM-DD) or 'auto'")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--users", type=int, default=25, help="how many users to include")
    ap.add_argument("--rate", type=float, default=150, help="events per second")
    ap.add_argument("--interval", type=float, default=0.5, help="seconds between batches")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--no-reset", action="store_true", help="keep old live alerts")
    a = ap.parse_args()
    data = Path(a.data_dir)

    scores = pd.read_csv(data / "risk_scores_oof_v4.csv", parse_dates=["day"])
    start = pick_window(scores, a.days) if a.start == "auto" else pd.Timestamp(a.start)
    end = start + pd.Timedelta(days=a.days)
    users = pick_users(scores, start, end, a.users, a.seed)
    feats = pd.read_csv(data / "features_v4.csv", usecols=["user", "day"] + _COLS, parse_dates=["day"])
    events = events_from_features(feats, users=users, start=start, end=end)
    if not events:
        sys.exit("No events in that window - try another --start")
    print(f"Window {start.date()} to {(end - pd.Timedelta(days=1)).date()} | {len(users)} users | "
          f"{len(events):,} events | about {len(events) / a.rate:.0f} s at {a.rate:.0f} events/s")

    with httpx.Client(base_url=a.api, timeout=60) as c:
        r = c.post("/api/auth/login", data={"username": a.username, "password": a.password})
        r.raise_for_status()
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        if not a.no_reset:
            c.post("/api/stream/reset").raise_for_status()
        seeded = c.post("/api/stream/seed", params={"before": start.date().isoformat()})
        seeded.raise_for_status()
        print("History loaded:", seeded.json())
        print("Streaming... (watch the dashboard or /ws/live). Press Ctrl+C to stop.\n")

        batch = max(1, round(a.rate * a.interval))
        sent = raised = 0
        try:
            for i in range(0, len(events), batch):
                res = c.post("/api/stream/events", json={"events": events[i:i + batch]})
                res.raise_for_status()
                sent += batch
                for al in res.json()["alerts"]:
                    raised += 1
                    kind = "partial day" if al["partial_day"] else "day closed"
                    print(f"[{datetime.now():%H:%M:%S}] {al['severity'].upper():6s} {al['user']:8s} {al['day']}  "
                          f"risk {al['risk_score']:5.1f}  ({kind}) - {al['trigger']}")
                time.sleep(a.interval)
        except KeyboardInterrupt:
            print("\nStopped.")
        print(f"\nSent {min(sent, len(events)):,} events, {raised} alerts raised.")
        print("Status:", c.get("/api/live/status").json())


if __name__ == "__main__":
    main()
