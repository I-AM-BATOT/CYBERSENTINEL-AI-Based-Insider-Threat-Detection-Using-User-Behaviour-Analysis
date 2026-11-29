"""Real-time engine: log events in -> per-user running features -> model score -> alerts out.

For every user it keeps today's running totals plus a short history of finished days, so the model's
"compared to this person's own last 14 days" features can be recomputed after every event batch.
Finished days produce exactly the same 32 features as app/services/pipeline.py (checked in tests).

Important limit: the model was trained on COMPLETE days. A score computed mid-day uses partial totals, so
it tends to be lower than the end-of-day score; alerts therefore fire when the running score crosses a
level and again if it later escalates (partial_day tells you which kind of score it is).
"""
import re
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .. import database
from . import pipeline
from .model import model_service
from .store import level_of

JOB = re.compile(pipeline.JOB_RE)
CLOUD = re.compile(pipeline.CLOUD_RE)
DOMAIN = re.compile(r"https?://(?:www\.)?([^/]+)")
BASE = pipeline.SAFE_BASE
RANK = {"low": 0, "medium": 1, "high": 2}
NAMES = {0: "low", 1: "medium", 2: "high"}
HISTORY, WINDOW, MIN_PERIODS = 30, 14, 5


def _off(hour: int) -> int:
    return int(hour < 7 or hour >= 18)


@dataclass
class DayAcc:
    day: pd.Timestamp
    logon_n: int = 0
    logon_off: int = 0
    pcs: set = field(default_factory=set)
    first_hour: int | None = None
    last_hour: int | None = None
    usb_n: int = 0
    usb_off: int = 0
    file_n: int = 0
    file_off: int = 0
    file_exe: int = 0
    mail_n: int = 0
    mail_bytes: float = 0.0
    mail_attach: float = 0.0
    mail_ext: int = 0
    mail_off: int = 0
    web_off: int = 0
    web_job: int = 0
    web_cloud: int = 0

    def raw(self) -> dict:
        return {
            "logon_n": self.logon_n, "logon_off": self.logon_off, "pcs_used": len(self.pcs),
            "first_hour": self.first_hour or 0, "last_hour": self.last_hour or 0,
            "usb_n": self.usb_n, "usb_off": self.usb_off, "file_n": self.file_n, "file_off": self.file_off,
            "file_exe": self.file_exe, "mail_n": self.mail_n, "mail_bytes": self.mail_bytes,
            "mail_attach": self.mail_attach, "mail_ext": self.mail_ext, "mail_off": self.mail_off,
            "is_weekend": int(self.day.day_of_week >= 5),
            "web_off": self.web_off, "web_job": self.web_job, "web_cloud": self.web_cloud,
        }


@dataclass
class UserState:
    acc: DayAcc | None = None
    history: deque = field(default_factory=lambda: deque(maxlen=HISTORY))
    usb_flags: deque = field(default_factory=lambda: deque(maxlen=30))
    usb_ever: bool = False
    last_desc: str = ""


def _num(v) -> float:
    try:
        f = float(v)
        return 0.0 if f != f else f
    except (TypeError, ValueError):
        return 0.0


def _str(v) -> str:
    return "" if v is None or (isinstance(v, float) and v != v) else str(v)


class StreamEngine:
    def __init__(self, record_closed: bool = False) -> None:
        self.lock = threading.RLock()
        self.record_closed = record_closed
        self.closed_log: list[tuple] = []
        self._reset_state()

    def _reset_state(self) -> None:
        self.users: dict[str, UserState] = {}
        self.alerted: dict[tuple, int] = {}
        self.events_received = self.events_counted = self.alerts_raised = self.late_events = 0
        self.last_event_time: str | None = None
        self.seeded_until: str | None = None
        self.closed_log = []
        self.day_scores: dict[str, dict] = {}
        self.latest: dict[str, dict] = {}

    def reset(self) -> None:
        with self.lock:
            self._reset_state()

    def stats(self) -> dict:
        return {"users_tracked": len(self.users), "events_received": self.events_received,
                "events_counted": self.events_counted, "late_events_ignored": self.late_events,
                "alerts_raised": self.alerts_raised, "last_event_time": self.last_event_time,
                "seeded_until": self.seeded_until}

    # ----------------------------------------------------------------- seeding
    def seed(self, features: pd.DataFrame, before) -> dict:
        """Give every user the history of finished days before `before` (from the saved feature table)."""
        before = pd.Timestamp(before)
        f = features.reset_index() if "user" not in features.columns else features
        f = f[f["day"] < before]
        with self.lock:
            self._reset_state()
            for user, g in f.groupby("user"):
                g = g.sort_values("day")
                st = UserState()
                for row in g[BASE].to_numpy(float)[-HISTORY:]:
                    st.history.append(row)
                flags = (g["usb_n"].to_numpy() > 0).astype(int)
                for fl in flags[-30:]:
                    st.usb_flags.append(int(fl))
                st.usb_ever = bool(flags.any())
                self.users[user] = st
            self.seeded_until = before.date().isoformat()
            return {"users_seeded": len(self.users), "history_before": self.seeded_until}

    # ----------------------------------------------------------------- features
    def _vector(self, st: UserState, acc: DayAcc) -> dict:
        v = acc.raw()
        v["usb_days_30"] = float(sum(st.usb_flags))
        v["usb_first_time"] = int(v["usb_n"] > 0 and not st.usb_ever)
        hist = list(st.history)[-WINDOW:]
        mu = sd = None
        if len(hist) >= MIN_PERIODS:
            arr = np.vstack(hist)
            mu, sd = arr.mean(axis=0), arr.std(axis=0, ddof=1)
        for i, c in enumerate(BASE):
            v[c + "_s14"] = 0.0 if mu is None else float(np.clip((v[c] - mu[i]) / max(sd[i], 1.0), -10, 10))
        return v

    def _close(self, user: str, st: UserState) -> tuple[dict, pd.Timestamp]:
        acc = st.acc
        vec = self._vector(st, acc)
        st.history.append(np.array([vec[c] for c in BASE], dtype=float))
        st.usb_flags.append(int(vec["usb_n"] > 0))
        st.usb_ever = st.usb_ever or vec["usb_n"] > 0
        if self.record_closed:
            self.closed_log.append((user, acc.day, vec))
        st.acc = None
        return vec, acc.day

    # ----------------------------------------------------------------- events
    @staticmethod
    def _apply(acc: DayAcc, ev: dict, hour: int) -> str | None:
        """Update today's totals. Returns a short description, or None if the event type is not counted."""
        kind = ev["type"]
        if kind == "logon":
            if _str(ev.get("activity")).lower() != "logon":
                return None
            acc.logon_n += 1
            acc.logon_off += _off(hour)
            if _str(ev.get("pc")):
                acc.pcs.add(_str(ev.get("pc")))
            acc.first_hour = hour if acc.first_hour is None else min(acc.first_hour, hour)
            acc.last_hour = hour if acc.last_hour is None else max(acc.last_hour, hour)
            return "Logon"
        if kind == "device":
            if _str(ev.get("activity")).lower() != "connect":
                return None
            acc.usb_n += 1
            acc.usb_off += _off(hour)
            return "USB device connected"
        if kind == "file":
            acc.file_n += 1
            acc.file_off += _off(hour)
            name = _str(ev.get("filename"))
            acc.file_exe += int(name.lower().endswith(".exe"))
            return f"File activity ({name})" if name else "File activity"
        if kind == "email":
            recipients = ";".join([_str(ev.get("to")), _str(ev.get("cc")), _str(ev.get("bcc"))])
            ext = recipients.count("@") - recipients.count("@dtaa.com")
            acc.mail_n += 1
            acc.mail_bytes += _num(ev.get("size"))
            acc.mail_attach += _num(ev.get("attachments"))
            acc.mail_ext += ext
            acc.mail_off += _off(hour)
            return f"Email sent ({ext} external recipient{'s' if ext != 1 else ''})"
        if kind == "http":
            m = DOMAIN.search(_str(ev.get("url")))
            dom = m.group(1).lower() if m else ""
            acc.web_off += _off(hour)
            if JOB.search(dom):
                acc.web_job += 1
                return "Web visit (job site)"
            if CLOUD.search(dom):
                acc.web_cloud += 1
                return "Web visit (file-sharing site)"
            return "Web visit"
        return None

    def ingest(self, events: list[dict]) -> dict:
        if not model_service.ready:
            raise RuntimeError("Model not loaded")
        with self.lock:
            return self._ingest(events)

    def _ingest(self, events: list[dict]) -> dict:
        self.events_received += len(events)
        stamps = pd.to_datetime([e.get("timestamp") for e in events], errors="coerce", format="mixed")
        order = sorted((i for i in range(len(events)) if not pd.isna(stamps[i])), key=lambda i: stamps[i])
        invalid = len(events) - len(order)
        counted = ignored = late = 0
        closed: list[tuple] = []      # (user, day, vector)
        touched: dict[str, str] = {}  # user -> description of the latest event
        for i in order:
            ev, ts = events[i], stamps[i]
            user = _str(ev.get("user"))
            if not user:
                invalid += 1
                continue
            st = self.users.setdefault(user, UserState())
            day = ts.normalize()
            if st.acc is not None and day < st.acc.day:
                late += 1
                continue
            acc = st.acc if (st.acc is not None and day == st.acc.day) else DayAcc(day)
            desc = self._apply(acc, ev, int(ts.hour))
            if desc is None:
                ignored += 1
                continue
            if st.acc is not None and day > st.acc.day:
                vec, closed_day = self._close(user, st)
                closed.append((user, closed_day, vec))
            st.acc = acc
            st.last_desc = desc
            touched[user] = desc
            counted += 1
            self.last_event_time = ts.isoformat()
        self.events_counted += counted
        self.late_events += late

        rows = [(u, d, v, False, "End-of-day summary") for u, d, v in closed]
        for user in touched:
            st = self.users[user]
            if st.acc is not None:
                rows.append((user, st.acc.day, self._vector(st, st.acc), True, touched[user]))
        alerts = self._alerts_for(rows) if rows else []
        return {"events_received": len(events), "events_counted": counted, "events_ignored": ignored,
                "late_events_ignored": late, "invalid_events": invalid, "rows_scored": len(rows),
                "alerts": alerts}

    def finalize(self, user: str) -> list[dict]:
        """End the user's running day (like midnight) and score the finished day."""
        with self.lock:
            st = self.users.get(user)
            if st is None or st.acc is None:
                return []
            vec, day = self._close(user, st)
            return self._alerts_for([(user, day, vec, False, "End-of-day summary")])

    def forget(self, user: str) -> None:
        with self.lock:
            for d in (self.users, self.day_scores, self.latest):
                d.pop(user, None)

    def user_view(self, user: str) -> dict | None:
        with self.lock:
            if user not in self.users:
                return None
            latest = self.latest.get(user)
            expl = []
            if latest:
                expl = model_service.explain(pd.DataFrame([latest["vector"]])[model_service.features], top_k=6)[0]
            return {"timeline": [{"day": d, **v} for d, v in sorted(self.day_scores.get(user, {}).items())],
                    "latest": {k: v for k, v in latest.items() if k != "vector"} if latest else None,
                    "explanation": expl}

    def _alerts_for(self, rows: list[tuple]) -> list[dict]:
        frame = pd.DataFrame([r[2] for r in rows])[model_service.features]
        scores = model_service.score(frame)
        for (user, day, vec, partial, desc), sc in zip(rows, scores):
            lv, key = level_of(float(sc)), day.date().isoformat()
            self.day_scores.setdefault(user, {})[key] = {"score": float(sc), "level": lv, "partial": partial}
            self.latest[user] = {"day": key, "score": float(sc), "level": lv, "partial": partial, "trigger": desc, "vector": vec}
        pick, meta = [], []
        for idx, (user, day, _vec, partial, desc) in enumerate(rows):
            level = level_of(float(scores[idx]))
            key = (user, day)
            prev = self.alerted.get(key, 0)
            if RANK[level] > prev:
                self.alerted[key] = RANK[level]
                pick.append(idx)
                meta.append((level, prev))
            if not partial:  # finished day: forget it so memory stays small
                self.alerted.pop(key, None)
        if not pick:
            return []
        explanations = model_service.explain(frame.iloc[pick], top_k=5)
        out = []
        for n, idx in enumerate(pick):
            user, day, _vec, partial, desc = rows[idx]
            level, prev = meta[n]
            payload = {
                "type": "alert", "alert_id": f"{user}|{day.date().isoformat()}", "user": user,
                "day": day.date().isoformat(), "risk_score": float(scores[idx]), "severity": level,
                "partial_day": partial, "trigger": desc,
                "escalated_from": NAMES[prev] if prev else None,
                "detected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "explanation": explanations[n],
            }
            payload["id"] = database.insert_live_alert(payload)
            out.append(payload)
        self.alerts_raised += len(out)
        return out


engine = StreamEngine()
