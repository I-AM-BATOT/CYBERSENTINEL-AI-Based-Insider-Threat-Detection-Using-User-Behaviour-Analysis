"""After running simulate_stream.py: which users got live alerts, and are they known insiders (CERT answer key)?

    python scripts\\check_live_alerts.py
"""
import argparse
from collections import defaultdict

import httpx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--username", default="admin")
    ap.add_argument("--password", default="admin123")
    a = ap.parse_args()

    with httpx.Client(base_url=a.api, timeout=60) as c:
        r = c.post("/api/auth/login", data={"username": a.username, "password": a.password})
        r.raise_for_status()
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        items = c.get("/api/live/alerts", params={"limit": 500}).json()["items"]
        if not items:
            raise SystemExit("No live alerts found. Run scripts\\simulate_stream.py first.")
        per_user = defaultdict(list)
        for al in items:
            per_user[al["user"]].append(al)
        rows = []
        for user, als in per_user.items():
            detail = c.get(f"/api/users/{user}")
            known = bool(detail.json().get("ground_truth_insider")) if detail.status_code == 200 else None
            rows.append((user, known, len(als), max(x["risk_score"] for x in als),
                         sorted({x["day"] for x in als})[0], sorted({x["day"] for x in als})[-1]))

    rows.sort(key=lambda r: (-(r[1] is True), -r[3]))
    print(f"{'user':10s} {'known insider':14s} {'alerts':>6s} {'max risk':>9s}  alert days")
    for user, known, n, mx, d0, d1 in rows:
        label = {True: "YES", False: "no", None: "?"}[known]
        print(f"{user:10s} {label:14s} {n:6d} {mx:9.1f}  {d0} to {d1}")
    yes = sum(1 for r in rows if r[1] is True)
    print(f"\nUsers alerted: {len(rows)} | known insiders: {yes} | not in the answer key: {len(rows) - yes}")
    print("'no' means the CERT answer key lists no attack for that user (they may still be risky, but by the labels they are false alarms).")


if __name__ == "__main__":
    main()
