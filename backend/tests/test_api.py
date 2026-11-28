import io

import numpy as np
import pandas as pd

from app.services import pipeline


def test_health(client):
    h = client.get("/api/health").json()
    assert h["model_loaded"] and h["data_loaded"] and h["features_loaded"]
    assert h["alerts"] > 0


def test_auth_required_and_login(client):
    assert client.get("/api/overview").status_code == 401
    bad = client.post("/api/auth/login", data={"username": "admin", "password": "nope"})
    assert bad.status_code == 401
    ok = client.post("/api/auth/login", data={"username": "analyst", "password": "analyst-pass"})
    assert ok.status_code == 200 and ok.json()["user"]["role"] == "analyst"


def test_me(client, auth):
    assert client.get("/api/auth/me", headers=auth).json()["username"] == "admin"


def test_overview(client, auth):
    o = client.get("/api/overview?days=90", headers=auth).json()
    assert o["kpis"]["users_monitored"] > 0
    assert set(o["distribution"]) == {"low", "medium", "high"}
    assert o["trend"] and o["top_users"]
    assert all(a["severity"] == "high" for a in o["recent_alerts"])


def test_users_list_filter_detail(client, auth):
    r = client.get("/api/users?page_size=5&sort=max_risk&order=desc", headers=auth).json()
    assert r["total"] == 40 and len(r["items"]) == 5
    assert r["items"][0]["max_risk"] >= r["items"][-1]["max_risk"]
    top = r["items"][0]["user"]
    assert client.get(f"/api/users?search={top[-3:]}", headers=auth).json()["total"] >= 1
    hi = client.get("/api/users?level=high", headers=auth).json()
    assert all(i["risk_level"] == "high" for i in hi["items"])
    d = client.get(f"/api/users/{top}", headers=auth).json()
    assert d["timeline"] and d["activity"] and d["risk_drivers"]
    assert client.get("/api/users/NOPE", headers=auth).status_code == 404


def test_alerts_list_detail_status_export(client, auth):
    r = client.get("/api/alerts?severity=high&page_size=3", headers=auth).json()
    assert r["total"] > 0 and r["counts"]["high"] == r["total"]
    aid = r["items"][0]["alert_id"]
    d = client.get(f"/api/alerts/{aid}", headers=auth).json()
    assert d["explanation"] and d["status"] == "open"
    assert {"feature", "label", "impact", "value", "user_average"} <= set(d["explanation"][0])

    p = client.patch(f"/api/alerts/{aid}/status", json={"status": "investigating", "note": "checking"}, headers=auth)
    assert p.status_code == 200
    assert client.get(f"/api/alerts/{aid}", headers=auth).json()["status"] == "investigating"
    only = client.get("/api/alerts?status=investigating", headers=auth).json()
    assert only["total"] == 1
    assert client.patch(f"/api/alerts/{aid}/status", json={"status": "bogus"}, headers=auth).status_code == 422
    assert client.patch("/api/alerts/X|2010-01-01/status", json={"status": "open"}, headers=auth).status_code == 404

    csv = client.get("/api/alerts/export.csv?severity=high", headers=auth)
    assert csv.status_code == 200 and csv.text.startswith("alert_id,user,day")
    assert client.get("/api/export/users.csv", headers=auth).text.startswith("user,risk_level")


def test_model_performance_and_histogram(client, auth):
    m = client.get("/api/model/performance", headers=auth).json()
    assert m["models"][2]["name"] == "XGBoost"
    h = client.get("/api/analytics/risk-distribution", headers=auth).json()
    assert sum(b["count"] for b in h["bins"]) == client.get("/api/health").json()["user_days"]


def test_score_feature_table(client, auth, data_dir):
    feats = pd.read_csv(data_dir / "features_v4.csv").head(60)
    buf = io.BytesIO(feats.to_csv(index=False).encode())
    r = client.post("/api/score/features?explain_top=3", headers=auth, files={"file": ("f.csv", buf, "text/csv")})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["rows_scored"] == 60 and "why" in j["items"][0]
    bad = client.post("/api/score/features", headers=auth,
                      files={"file": ("f.csv", io.BytesIO(b"a,b\n1,2\n"), "text/csv")})
    assert bad.status_code == 422 and bad.json()["detail"]["missing"]


def test_pipeline_matches_feature_table(data_dir):
    """Raw logs for a few users rebuild exactly the features that were used for training."""
    raw = data_dir / "demo_raw"
    feats = pd.read_csv(data_dir / "features_v4.csv", parse_dates=["day"])
    users = sorted(feats["user"].unique())[:3]
    sub = {n: pd.read_csv(raw / f"{n}.csv") for n in ["logon", "device", "file", "email", "http"]}
    sub = {n: d[d["user"].isin(users)] for n, d in sub.items()}
    rebuilt = pipeline.build_features(**sub).set_index(["user", "day"]).sort_index()
    ref = feats[feats["user"].isin(users)].set_index(["user", "day"]).sort_index()
    assert list(rebuilt.index) == list(ref.index)
    np.testing.assert_allclose(rebuilt[pipeline.FINAL_FEATURES].to_numpy(float),
                               ref[pipeline.FINAL_FEATURES].to_numpy(float), rtol=1e-6)


def test_score_raw_logs_endpoint(client, auth, data_dir):
    raw = data_dir / "demo_raw"
    feats = pd.read_csv(data_dir / "features_v4.csv")
    users = set(sorted(feats["user"].unique())[:2])
    files = {}
    for n in ["logon", "device", "email"]:
        d = pd.read_csv(raw / f"{n}.csv")
        files[n] = (f"{n}.csv", io.BytesIO(d[d["user"].isin(users)].to_csv(index=False).encode()), "text/csv")
    r = client.post("/api/score/raw-logs", headers=auth, files=files)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["users"] == 2 and j["files_used"] == ["device", "email", "logon"] and j["rows_scored"] > 0
    bad = client.post("/api/score/raw-logs", headers=auth,
                      files={"logon": ("l.csv", io.BytesIO(b"x,y\n1,2\n"), "text/csv")})
    assert bad.status_code == 422


def test_websocket_feed(client, auth):
    token = auth["Authorization"].split()[1]
    with client.websocket_connect(f"/ws/alerts?token={token}&interval=0.05&limit=2") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "alert" and msg["severity"] == "high" and msg["simulated"] is True
