import numpy as np
import pandas as pd
import pytest

from app.services import pipeline
from app.services.model import model_service
from app.services.replay import events_for_row, events_from_features
from app.services.stream import StreamEngine

FMT = "%m/%d/%Y %H:%M:%S"


def random_raw_logs(seed=3, n_users=8, n_days=70):
    """Messy logs: several logons per day, several PCs, off-hours events, logoffs, days with only some sources."""
    rng = np.random.default_rng(seed)
    logon, device, files, email, http = [], [], [], [], []
    days = [d for d in pd.date_range("2010-03-01", periods=n_days) if d.dayofweek < 6]
    for u in range(n_users):
        user = f"R{u:03d}"
        for d in days:
            if rng.random() < 0.1:
                continue
            ts = lambda: (d + pd.Timedelta(hours=int(rng.integers(0, 24)), minutes=int(rng.integers(0, 60)))).strftime(FMT)
            for _ in range(int(rng.integers(0, 5))):
                logon.append((ts(), user, f"PC-{rng.integers(0, 3)}", rng.choice(["Logon", "Logoff"])))
            for _ in range(int(rng.integers(0, 3)) if rng.random() < 0.3 else 0):
                device.append((ts(), user, "PC-0", rng.choice(["Connect", "Disconnect"])))
            for _ in range(int(rng.integers(0, 4))):
                files.append((ts(), user, f"{rng.integers(0, 999)}.{rng.choice(['doc', 'exe', 'pdf'])}"))
            for _ in range(int(rng.integers(0, 6))):
                to = ";".join(["a@dtaa.com"] + [f"x{k}@gmail.com" for k in range(int(rng.integers(0, 3)))])
                email.append((ts(), user, "PC-0", to, "", "", int(rng.integers(1000, 90000)), int(rng.integers(0, 4))))
            for _ in range(int(rng.integers(0, 8))):
                http.append((ts(), user, "PC-0", str(rng.choice(["http://www.monster.com/a", "http://www.dropbox.com/b",
                                                                "http://www.news.com/c", "http://indeed.com/z"]))))
    return (pd.DataFrame(logon, columns=["date", "user", "pc", "activity"]),
            pd.DataFrame(device, columns=["date", "user", "pc", "activity"]),
            pd.DataFrame(files, columns=["date", "user", "filename"]),
            pd.DataFrame(email, columns=["date", "user", "pc", "to", "cc", "bcc", "size", "attachments"]),
            pd.DataFrame(http, columns=["date", "user", "pc", "url"]))


def raw_to_events(logon, device, files, email, http):
    ev = []
    for r in logon.itertuples():
        ev.append({"type": "logon", "user": r.user, "timestamp": r.date, "pc": r.pc, "activity": r.activity})
    for r in device.itertuples():
        ev.append({"type": "device", "user": r.user, "timestamp": r.date, "activity": r.activity})
    for r in files.itertuples():
        ev.append({"type": "file", "user": r.user, "timestamp": r.date, "filename": r.filename})
    for r in email.itertuples():
        ev.append({"type": "email", "user": r.user, "timestamp": r.date, "to": r.to, "cc": r.cc or "", "bcc": r.bcc or "",
                   "size": r.size, "attachments": r.attachments})
    for r in http.itertuples():
        ev.append({"type": "http", "user": r.user, "timestamp": r.date, "url": r.url})
    return ev


def closed_frame(engine):
    rows = [{"user": u, "day": d, **v} for u, d, v in engine.closed_log]
    return pd.DataFrame(rows).set_index(["user", "day"]).sort_index()


def run_in_chunks(engine, events, size=400):
    ordered = sorted(events, key=lambda e: pd.to_datetime(e["timestamp"], format="mixed"))
    for i in range(0, len(ordered), size):
        engine.ingest(ordered[i:i + size])


def assert_same(closed, reference):
    ref = reference.set_index(["user", "day"]).sort_index()
    common = closed.index.intersection(ref.index)
    assert len(common) > 100, "too few finished days compared"
    assert set(closed.index) <= set(ref.index), "engine produced a day the batch pipeline has no row for"
    np.testing.assert_allclose(closed.loc[common, pipeline.FINAL_FEATURES].to_numpy(float),
                               ref.loc[common, pipeline.FINAL_FEATURES].to_numpy(float), rtol=1e-6, atol=1e-6)


def test_engine_matches_batch_pipeline_on_messy_logs(client):
    raw = random_raw_logs()
    batch = pipeline.build_features(*raw)
    eng = StreamEngine(record_closed=True)
    run_in_chunks(eng, raw_to_events(*raw))
    assert_same(closed_frame(eng), batch)


def test_events_rebuilt_from_features_reproduce_the_features(client):
    batch = pipeline.build_features(*random_raw_logs(seed=11))
    eng = StreamEngine(record_closed=True)
    run_in_chunks(eng, events_from_features(batch))
    assert_same(closed_frame(eng), batch)


def test_seeding_gives_the_same_baselines(client):
    batch = pipeline.build_features(*random_raw_logs(seed=5))
    cutoff = batch["day"].sort_values().iloc[len(batch) // 2]
    eng = StreamEngine(record_closed=True)
    eng.seed(batch.set_index(["user", "day"]).sort_index(), cutoff)
    run_in_chunks(eng, events_from_features(batch[batch["day"] >= cutoff]))
    closed = closed_frame(eng)
    assert (closed.index.get_level_values("day") >= cutoff).all()
    assert_same(closed, batch)


def test_late_and_ignored_events(client):
    eng = StreamEngine()
    base = {"user": "Z1", "pc": "PC-1"}
    out = eng.ingest([{**base, "type": "logon", "activity": "Logon", "timestamp": "2010-05-03T09:00:00"},
                      {**base, "type": "logon", "activity": "Logoff", "timestamp": "2010-05-03T17:00:00"},
                      {**base, "type": "logon", "activity": "Logon", "timestamp": "2010-05-04T09:00:00"},
                      {**base, "type": "logon", "activity": "Logon", "timestamp": "2010-05-03T10:00:00"},
                      {**base, "type": "logon", "activity": "Logon", "timestamp": "not a date"}])
    # inside one batch events are sorted by time, so the 10:00 logon on 3 May is NOT late; the Logoff is ignored
    assert out["events_counted"] == 3 and out["events_ignored"] == 1
    assert out["late_events_ignored"] == 0 and out["invalid_events"] == 1
    later = eng.ingest([{**base, "type": "logon", "activity": "Logon", "timestamp": "2010-05-03T12:00:00"}])
    assert later["late_events_ignored"] == 1


def test_alert_severity_only_escalates(client, data_dir):
    feats = pd.read_csv(data_dir / "features_v4.csv", parse_dates=["day"])
    score = model_service.score(feats)
    top = feats.assign(score=score).sort_values("score", ascending=False).iloc[0]
    day_rows = feats[(feats["user"] == top["user"]) & (feats["day"] == top["day"])]
    eng = StreamEngine()
    eng.seed(feats.set_index(["user", "day"]).sort_index(), top["day"])
    events = events_from_features(day_rows)
    seen = []
    for i in range(0, len(events), 3):          # tiny batches -> the running score is re-checked often
        seen += eng.ingest(events[i:i + 3])["alerts"]
    ranks = [{"medium": 1, "high": 2}[a["severity"]] for a in seen]
    assert seen and ranks == sorted(ranks) and len(set(ranks)) == len(ranks)
    assert all(a["alert_id"] == f"{top['user']}|{top['day'].date()}" for a in seen)


def test_live_pipeline_end_to_end(client, auth, data_dir):
    feats = pd.read_csv(data_dir / "features_v4.csv", parse_dates=["day"])
    top = feats.assign(score=model_service.score(feats)).sort_values("score", ascending=False).iloc[0]
    assert top["score"] >= 30, "demo data should contain a clearly risky day"
    alert_id = f"{top['user']}|{top['day'].date()}"

    assert client.post("/api/stream/events", json={"events": []}).status_code == 401
    assert client.post("/api/stream/reset", headers=auth).status_code == 200
    seeded = client.post(f"/api/stream/seed?before={top['day'].date()}", headers=auth).json()
    assert seeded["users_seeded"] > 0

    day_rows = feats[(feats["user"] == top["user"]) & (feats["day"] == top["day"])]
    events = events_from_features(day_rows)
    token = auth["Authorization"].split()[1]
    with client.websocket_connect(f"/ws/live?token={token}") as ws:
        assert ws.receive_json()["type"] == "hello"
        r = client.post("/api/stream/events", json={"events": events}, headers=auth)
        assert r.status_code == 200 and r.json()["alerts"]
        msg = ws.receive_json()
        assert msg["type"] == "alert" and msg["alert_id"] == alert_id and msg["explanation"]

    live = client.get("/api/live/alerts", headers=auth).json()["items"]
    assert any(a["alert_id"] == alert_id for a in live)
    assert client.get("/api/live/status", headers=auth).json()["alerts_raised"] >= 1
    assert client.get(f"/api/alerts/{alert_id}", headers=auth).status_code == 200
    ok = client.patch(f"/api/alerts/{alert_id}/status", json={"status": "investigating"}, headers=auth)
    assert ok.status_code == 200


def test_live_websocket_rejects_bad_token(client):
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/live?token=bad"):
            pass
