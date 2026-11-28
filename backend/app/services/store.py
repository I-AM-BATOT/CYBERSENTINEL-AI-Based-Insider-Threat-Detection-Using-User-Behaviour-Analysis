"""In-memory analytics over the saved risk scores and feature table."""
import logging
from datetime import date

import numpy as np
import pandas as pd

from ..config import settings
from ..labels import label
from .model import model_service

log = logging.getLogger("cybersentinel.store")

ACTIVITY_COLS = ["logon_n", "logon_off", "usb_n", "file_n", "mail_n", "mail_ext", "web_job", "web_cloud"]
USER_SORTS = {"max_risk", "mean_risk", "high_days", "medium_days", "last_day", "user", "days"}
ALERT_SORTS = {"day", "risk_score", "user"}


def level_of(score: float) -> str:
    if score >= settings.high_threshold:
        return "high"
    if score >= settings.medium_threshold:
        return "medium"
    return "low"


def _levels(series: pd.Series) -> pd.Series:
    return pd.Series(np.select([series >= settings.high_threshold, series >= settings.medium_threshold],
                               ["high", "medium"], default="low"), index=series.index)


def _iso(ts) -> str:
    return pd.Timestamp(ts).date().isoformat()


def alert_id_of(user: str, day) -> str:
    return f"{user}|{_iso(day)}"


class DataStore:
    def __init__(self) -> None:
        # Empty frames keep their columns so every endpoint still works when no data files are present.
        self.scores = pd.DataFrame({"user": pd.Series(dtype="object"), "day": pd.Series(dtype="datetime64[ns]"),
                                    "label": pd.Series(dtype="int64"), "risk_score": pd.Series(dtype="float64"),
                                    "level": pd.Series(dtype="object")})
        self.alerts = self.scores.assign(alert_id=pd.Series(dtype="object"))
        self.users = pd.DataFrame({
            "user": pd.Series(dtype="object"), "max_risk": pd.Series(dtype="float64"),
            "mean_risk": pd.Series(dtype="float64"), "days": pd.Series(dtype="int64"),
            "high_days": pd.Series(dtype="int64"), "medium_days": pd.Series(dtype="int64"),
            "last_day": pd.Series(dtype="datetime64[ns]"), "ground_truth_insider": pd.Series(dtype="bool"),
            "risk_level": pd.Series(dtype="object")})
        self.features: pd.DataFrame | None = None
        self.loaded = False

    # ------------------------------------------------------------------ loading
    def load(self) -> None:
        if not settings.scores_file.exists():
            log.warning("%s not found - API will return empty data", settings.scores_file)
            return
        s = pd.read_csv(settings.scores_file, parse_dates=["day"])
        missing = {"user", "day", "risk_score"} - set(s.columns)
        if missing:
            raise ValueError(f"{settings.scores_file.name} is missing columns: {sorted(missing)}")
        if "label" not in s.columns:
            s["label"] = 0
        s["level"] = _levels(s["risk_score"])
        self.scores = s.sort_values(["user", "day"]).reset_index(drop=True)

        a = self.scores[self.scores["risk_score"] >= settings.medium_threshold].copy()
        a["alert_id"] = a["user"] + "|" + a["day"].dt.strftime("%Y-%m-%d")
        self.alerts = a.sort_values(["day", "risk_score"], ascending=[False, False]).reset_index(drop=True)

        g = self.scores.groupby("user")
        u = g.agg(max_risk=("risk_score", "max"), mean_risk=("risk_score", "mean"), days=("risk_score", "size"),
                  high_days=("level", lambda x: int((x == "high").sum())),
                  medium_days=("level", lambda x: int((x == "medium").sum())),
                  last_day=("day", "max"), ground_truth_insider=("label", "max")).reset_index()
        u["mean_risk"] = u["mean_risk"].round(2)
        u["risk_level"] = _levels(u["max_risk"])
        u["ground_truth_insider"] = u["ground_truth_insider"].astype(bool)
        self.users = u

        if settings.features_file.exists():
            f = pd.read_csv(settings.features_file, parse_dates=["day"])
            f = f.drop_duplicates(["user", "day"]).set_index(["user", "day"]).sort_index()
            self.features = f
        else:
            log.warning("%s not found - explanations and activity charts disabled", settings.features_file)
        self.loaded = True
        log.info("Loaded %d scored user-days, %d users, %d alerts", len(self.scores), len(u), len(self.alerts))

    # ------------------------------------------------------------------ helpers
    def _window(self, days: int | None) -> pd.DataFrame:
        if self.scores.empty or not days:
            return self.scores
        end = self.scores["day"].max()
        return self.scores[self.scores["day"] > end - pd.Timedelta(days=days)]

    def _alert_rows(self, df: pd.DataFrame) -> list[dict]:
        return [{"alert_id": r.alert_id, "user": r.user, "day": _iso(r.day),
                 "risk_score": float(r.risk_score), "severity": r.level} for r in df.itertuples()]

    def data_range(self) -> dict:
        if self.scores.empty:
            return {"start": None, "end": None}
        return {"start": _iso(self.scores["day"].min()), "end": _iso(self.scores["day"].max())}

    # ------------------------------------------------------------------ overview
    def overview(self, days: int = 90) -> dict:
        w = self._window(days)
        if w.empty:
            return {"kpis": {}, "trend": [], "distribution": {}, "top_users": [], "recent_alerts": [], "range": {}}
        alerts = w[w["risk_score"] >= settings.medium_threshold]
        high = w[w["level"] == "high"]
        kpis = {
            "users_monitored": int(w["user"].nunique()),
            "user_days_analyzed": int(len(w)),
            "high_alerts": int((w["level"] == "high").sum()),
            "medium_alerts": int((w["level"] == "medium").sum()),
            "users_with_high_alert": int(high["user"].nunique()),
            "average_risk_score": round(float(w["risk_score"].mean()), 2),
        }
        wk = w.assign(week=w["day"].dt.to_period("W").dt.start_time)
        trend = wk.groupby("week").agg(
            high=("level", lambda x: int((x == "high").sum())),
            medium=("level", lambda x: int((x == "medium").sum())),
            avg_risk=("risk_score", "mean")).reset_index()
        trend_out = [{"week": _iso(r.week), "high": r.high, "medium": r.medium,
                      "avg_risk": round(float(r.avg_risk), 2)} for r in trend.itertuples()]
        dist = w["level"].value_counts()
        distribution = {k: int(dist.get(k, 0)) for k in ("low", "medium", "high")}
        by_user = alerts.groupby("user").agg(max_risk=("risk_score", "max"), alert_days=("risk_score", "size"),
                                             last_alert=("day", "max")).reset_index()
        by_user = by_user.sort_values(["max_risk", "alert_days"], ascending=False).head(10)
        top_users = [{"user": r.user, "max_risk": float(r.max_risk), "alert_days": int(r.alert_days),
                      "last_alert": _iso(r.last_alert), "risk_level": level_of(r.max_risk)}
                     for r in by_user.itertuples()]
        recent = high.sort_values(["day", "risk_score"], ascending=False).head(8)
        recent = recent.assign(alert_id=recent["user"] + "|" + recent["day"].dt.strftime("%Y-%m-%d"))
        return {"range": {"start": _iso(w["day"].min()), "end": _iso(w["day"].max()), "days": days},
                "kpis": kpis, "trend": trend_out, "distribution": distribution,
                "top_users": top_users, "recent_alerts": self._alert_rows(recent)}

    def risk_histogram(self, bins: int = 20) -> list[dict]:
        if self.scores.empty:
            return []
        counts, edges = np.histogram(self.scores["risk_score"], bins=bins, range=(0, 100))
        return [{"from": float(edges[i]), "to": float(edges[i + 1]), "count": int(counts[i])} for i in range(bins)]

    # ------------------------------------------------------------------ users
    def list_users(self, search: str | None, level: str | None, sort: str, order: str,
                   page: int, page_size: int) -> dict:
        u = self.users
        if u.empty:
            return {"total": 0, "page": page, "page_size": page_size, "items": []}
        if search:
            u = u[u["user"].str.contains(search, case=False, regex=False)]
        if level:
            u = u[u["risk_level"] == level]
        sort = sort if sort in USER_SORTS else "max_risk"
        u = u.sort_values(sort, ascending=(order == "asc"), kind="stable")
        total = len(u)
        page_df = u.iloc[(page - 1) * page_size: page * page_size]
        items = [{"user": r.user, "max_risk": float(r.max_risk), "mean_risk": float(r.mean_risk),
                  "risk_level": r.risk_level, "days": int(r.days), "high_days": int(r.high_days),
                  "medium_days": int(r.medium_days), "last_day": _iso(r.last_day),
                  "ground_truth_insider": bool(r.ground_truth_insider)} for r in page_df.itertuples()]
        return {"total": total, "page": page, "page_size": page_size, "items": items}

    def user_detail(self, user: str) -> dict | None:
        row = self.users[self.users["user"] == user]
        if row.empty:
            return None
        r = row.iloc[0]
        hist = self.scores[self.scores["user"] == user]
        timeline = [{"day": _iso(x.day), "risk_score": float(x.risk_score), "severity": x.level,
                     "ground_truth_malicious_day": bool(x.label)} for x in hist.itertuples()]
        top = hist.sort_values("risk_score", ascending=False).head(10)
        top = top.assign(alert_id=top["user"] + "|" + top["day"].dt.strftime("%Y-%m-%d"))
        top = top[top["risk_score"] >= settings.medium_threshold]

        activity, drivers = [], []
        if self.features is not None and user in self.features.index.get_level_values(0):
            f = self.features.xs(user, level=0)
            cols = [c for c in ACTIVITY_COLS if c in f.columns]
            activity = [{"day": _iso(d), **{c: float(v[c]) for c in cols}} for d, v in f[cols].iterrows()]
            if model_service.ready and not hist.empty:
                days = hist.sort_values("risk_score", ascending=False).head(15)["day"]
                frame = f.loc[f.index.intersection(days)]
                if len(frame):
                    agg: dict[str, float] = {}
                    for exp in model_service.explain(frame, top_k=len(model_service.features)):
                        for item in exp:
                            agg[item["feature"]] = agg.get(item["feature"], 0.0) + item["impact"]
                    ranked = sorted(agg.items(), key=lambda kv: -abs(kv[1]))[:6]
                    drivers = [{"feature": k, "label": label(k), "impact": round(v / len(frame), 3)}
                               for k, v in ranked]
        return {
            "user": user, "risk_level": r.risk_level, "max_risk": float(r.max_risk),
            "mean_risk": float(r.mean_risk), "days": int(r.days), "high_days": int(r.high_days),
            "medium_days": int(r.medium_days), "first_day": _iso(hist["day"].min()),
            "last_day": _iso(r.last_day), "ground_truth_insider": bool(r.ground_truth_insider),
            "timeline": timeline, "activity": activity, "top_alerts": self._alert_rows(top),
            "risk_drivers": drivers,
        }

    # ------------------------------------------------------------------ alerts
    def filter_alerts(self, severity: str | None, user: str | None, date_from: date | None,
                      date_to: date | None, min_score: float | None, sort: str, order: str) -> pd.DataFrame:
        a = self.alerts
        if a.empty:
            return a
        if severity:
            a = a[a["level"] == severity]
        if user:
            a = a[a["user"].str.contains(user, case=False, regex=False)]
        if date_from:
            a = a[a["day"] >= pd.Timestamp(date_from)]
        if date_to:
            a = a[a["day"] <= pd.Timestamp(date_to)]
        if min_score is not None:
            a = a[a["risk_score"] >= min_score]
        sort = sort if sort in ALERT_SORTS else "day"
        return a.sort_values(sort, ascending=(order == "asc"), kind="stable")

    def alert_detail(self, alert_id: str) -> dict | None:
        try:
            user, day_s = alert_id.split("|")
            day = pd.Timestamp(day_s)
        except ValueError:
            return None
        hit = self.scores[(self.scores["user"] == user) & (self.scores["day"] == day)]
        if hit.empty:
            return None
        r = hit.iloc[0]
        out = {"alert_id": alert_id, "user": user, "day": _iso(day), "risk_score": float(r.risk_score),
               "severity": r.level, "ground_truth_malicious_day": bool(r.label),
               "explanation": [], "explanation_note": None}
        if self.features is not None and (user, day) in self.features.index and model_service.ready:
            row = self.features.loc[[(user, day)]]
            exp = model_service.explain(row, top_k=8)[0]
            user_rows = self.features.xs(user, level=0)
            for item in exp:
                item["user_average"] = round(float(user_rows[item["feature"]].mean()), 3)
            out["explanation"] = exp
            out["explanation_note"] = ("Contributions come from the final model trained on all users; "
                                       "the risk score itself is an out-of-fold score. Positive impact pushes risk up.")
        return out


store = DataStore()
