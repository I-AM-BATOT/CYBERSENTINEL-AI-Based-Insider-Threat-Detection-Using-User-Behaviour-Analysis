"""Generate clearly-labelled DEMO data so the backend can run without the real Colab files.

It simulates CERT-format raw logs, builds features with the same pipeline the API uses, trains a small
XGBoost model and writes the four files the API expects (plus sample raw logs in data/demo_raw/).
THIS IS NOT REAL DATA - never report its numbers.

    python scripts/make_demo_data.py            # writes into ./data
    python scripts/make_demo_data.py --out /tmp/demo --users 80 --days 200
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.services.pipeline import FINAL_FEATURES, build_features  # noqa: E402

FMT = "%m/%d/%Y %H:%M:%S"


def simulate(n_users: int, n_days: int, seed: int):
    rng = np.random.default_rng(seed)
    users = [f"DEMO{i:04d}" for i in range(n_users)]
    insiders = set(rng.choice(users, size=max(3, n_users // 10), replace=False))
    start = pd.Timestamp("2010-02-01")
    days = [d for d in pd.date_range(start, periods=n_days) if d.day_of_week < 5]
    windows = {}
    for u in insiders:
        s = int(rng.integers(len(days) // 2, len(days) - 12))
        windows[u] = (days[s], days[s + int(rng.integers(5, 12))])
    usb_users = set(rng.choice(users, size=n_users // 8, replace=False))

    logon, device, files, email, http = [], [], [], [], []
    for u in users:
        pc = f"PC-{rng.integers(1000, 9999)}"
        for d in days:
            if rng.random() < 0.04:
                continue
            attack = u in windows and windows[u][0] <= d <= windows[u][1]
            hour = int(rng.integers(7, 10)) if not (attack and rng.random() < 0.6) else int(rng.choice([19, 21, 23, 5]))
            t = lambda h, extra=0: (d + pd.Timedelta(hours=h, minutes=int(rng.integers(0, 59)), seconds=extra)).strftime(FMT)
            logon.append((t(hour), u, pc, "Logon"))
            logon.append((t(min(hour + 8, 23)), u, pc, "Logoff"))
            if attack or (u in usb_users and rng.random() < 0.08):
                for _ in range(int(rng.integers(2, 5)) if attack else 1):
                    device.append((t(hour + 1), u, pc, "Connect"))
                    device.append((t(hour + 1, 30), u, pc, "Disconnect"))
            for _ in range(int(rng.integers(0, 6) + (rng.integers(8, 20) if attack else 0))):
                files.append((t(hour + 2), u, pc, f"{rng.integers(0, 99999):05d}.{rng.choice(['doc', 'pdf', 'txt', 'exe'], p=[.4, .3, .25, .05])}"))
            for _ in range(int(rng.integers(6, 14) + (rng.integers(5, 12) if attack else 0))):
                ext = attack and rng.random() < 0.5
                to = "someone@gmail.com" if ext or rng.random() < 0.1 else "colleague@dtaa.com"
                email.append((t(rng.integers(8, 17)), u, pc, to, "", "", f"{u}@dtaa.com",
                              int(rng.integers(20000, 60000) * (3 if attack else 1)),
                              int(rng.integers(0, 3) + (rng.integers(2, 5) if attack else 0))))
            for _ in range(int(rng.integers(40, 120))):
                http.append((t(rng.integers(8, 17)), u, pc, "http://www.news.com/page"))
            if attack:
                for _ in range(int(rng.integers(6, 15))):
                    http.append((t(hour), u, pc, f"http://www.{rng.choice(['monster', 'indeed', 'dropbox', 'wikileaks'])}.com/x"))
    mk = lambda rows, cols: pd.DataFrame(rows, columns=cols).rename(columns={"t": "date"})
    return (users, windows,
            mk(logon, ["date", "user", "pc", "activity"]), mk(device, ["date", "user", "pc", "activity"]),
            mk(files, ["date", "user", "pc", "filename"]),
            mk(email, ["date", "user", "pc", "to", "cc", "bcc", "from", "size", "attachments"]),
            mk(http, ["date", "user", "pc", "url"]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "data"))
    ap.add_argument("--users", type=int, default=60)
    ap.add_argument("--days", type=int, default=160)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    out = Path(a.out)
    (out / "demo_raw").mkdir(parents=True, exist_ok=True)

    users, windows, logon, device, files, email, http = simulate(a.users, a.days, a.seed)
    for name, df in (("logon", logon), ("device", device), ("file", files), ("email", email), ("http", http)):
        df.to_csv(out / "demo_raw" / f"{name}.csv", index=False)

    feat = build_features(logon, device, files, email, http)
    feat["label"] = 0
    for u, (s, e) in windows.items():
        feat.loc[(feat["user"] == u) & (feat["day"] >= s) & (feat["day"] <= e), "label"] = 1

    from sklearn.model_selection import StratifiedGroupKFold
    from xgboost import XGBClassifier

    def make(spw):
        return XGBClassifier(n_estimators=120, max_depth=4, learning_rate=0.1, subsample=0.8,
                             scale_pos_weight=spw, eval_metric="aucpr", n_jobs=-1, random_state=42)

    X, y = feat[FINAL_FEATURES], feat["label"]
    oof = np.zeros(len(feat))
    for tr, te in StratifiedGroupKFold(n_splits=4, shuffle=True, random_state=42).split(X, y, feat["user"]):
        m = make((y.iloc[tr] == 0).sum() / max((y.iloc[tr] == 1).sum(), 1)).fit(X.iloc[tr], y.iloc[tr])
        oof[te] = m.predict_proba(X.iloc[te])[:, 1]
    final = make((y == 0).sum() / max((y == 1).sum(), 1)).fit(X, y)

    final.save_model(str(out / "xgb_final_v4.json"))
    (out / "final_features_v4.json").write_text(json.dumps(FINAL_FEATURES))
    feat[["user", "day", "label"] + FINAL_FEATURES].to_csv(out / "features_v4.csv", index=False)
    pd.DataFrame({"user": feat["user"], "day": feat["day"], "label": feat["label"],
                  "risk_score": (oof * 100).round(1)}).to_csv(out / "risk_scores_oof_v4.csv", index=False)
    print(f"DEMO data written to {out}  ({len(feat)} user-days, {int(y.sum())} malicious, {len(windows)} insiders)")
    print("Reminder: this is synthetic demo data, not your CERT results.")


if __name__ == "__main__":
    main()
