"""Live Monitor: streams a simulated company's activity through the real-time engine, with no terminal needed.

The activity is recorded CERT behavior (rebuilt from the saved daily features) replayed in real time for a
small group of employees, so the model responds the way it did on the real data. Dates are shifted by whole
weeks so the stream looks current (weekdays stay the same).
"""
import asyncio

import numpy as np
import pandas as pd
from fastapi.concurrency import run_in_threadpool

from .. import database
from .hub import hub
from .model import model_service
from .replay import events_from_features
from .store import store
from .stream import engine

JOB = ("monster", "indeed", "linkedin", "careerbuilder", "simplyhired")
CLOUD = ("dropbox", "wikileaks", "mediafire", "box.com")


def describe(e: dict) -> str:
    t = e["type"]
    if t == "logon":
        return "Logged on"
    if t == "device":
        return "Connected a USB drive"
    if t == "file":
        return f"Accessed file {e.get('filename', '')}"
    if t == "email":
        rec = f"{e.get('to', '')};{e.get('cc', '')};{e.get('bcc', '')}"
        ext = rec.count("@") - rec.count("@dtaa.com")
        return f"Sent an email to {ext} outside address{'es' if ext != 1 else ''}" if ext else "Sent an internal email"
    url = str(e.get("url", ""))
    return "Visited a job site" if any(j in url for j in JOB) else "Visited a file-sharing site" if any(c in url for c in CLOUD) else "Browsed the web"


def _pick_window(scores: pd.DataFrame, days: int) -> pd.Timestamp:
    earliest = scores["day"].min() + pd.Timedelta(days=30)
    hi = scores[scores["risk_score"] >= 70]
    best, best_n = earliest, -1
    for d in sorted(hi["day"].unique()):
        s = max(pd.Timestamp(d) - pd.Timedelta(days=2), earliest)
        n = int(((hi["day"] >= s) & (hi["day"] < s + pd.Timedelta(days=days))).sum())
        if n > best_n:
            best, best_n = s, n
    return best


def _pick_users(scores: pd.DataFrame, start, end, n: int) -> list[str]:
    w = scores[(scores["day"] >= start) & (scores["day"] < end)]
    peak = w.groupby("user")["risk_score"].max().sort_values(ascending=False)
    hot = list(peak[peak >= 30].index[: max(1, int(n * 0.4))])
    rest = [u for u in peak.index if u not in hot]
    cold = list(np.random.default_rng(1).choice(rest, size=min(len(rest), n - len(hot)), replace=False)) if rest else []
    return hot + cold


class Monitor:
    def __init__(self) -> None:
        self.task: asyncio.Task | None = None
        self.users: list[str] = []
        self.sent = self.total = 0
        self.rate = 8.0
        self.state = "stopped"
        self.error = ""

    def status(self) -> dict:
        return {"state": self.state, "users": self.users, "sent": self.sent, "total": self.total,
                "rate": self.rate, "error": self.error}

    async def start(self, users: int, days: int, rate: float) -> None:
        await self.stop()
        if store.features is None or not model_service.ready or store.scores.empty:
            raise RuntimeError("Model, scores and features must be loaded on the server")
        start = _pick_window(store.scores, days)
        end = start + pd.Timedelta(days=days)
        picked = _pick_users(store.scores, start, end, users)
        df = store.features[store.features.index.get_level_values(0).isin(picked)].reset_index()
        events = events_from_features(df, users=picked, start=start, end=end)
        if not events:
            raise RuntimeError("No activity found in the chosen window")
        shift = pd.Timedelta(days=max(0, (pd.Timestamp.today().normalize() - start).days // 7 * 7))
        for e in events:
            e["timestamp"] = (pd.Timestamp(e["timestamp"]) + shift).isoformat()
        history = store.features.loc[store.features.index.get_level_values("day") < start]
        await run_in_threadpool(engine.seed, history, start)
        database.clear_live_alerts()
        self.users, self.sent, self.total, self.rate, self.error = picked, 0, len(events), rate, ""
        self.state = "running"
        self.task = asyncio.create_task(self._run(events))
        await hub.publish({"type": "monitor", **self.status()})

    async def stop(self) -> None:
        if self.task and not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        self.task = None
        if self.state == "running":
            self.state = "stopped"

    async def _run(self, events: list[dict]) -> None:
        step = max(1, int(self.rate // 3))  # one event at a time when slow, small bursts when fast
        try:
            for i in range(0, len(events), step):
                chunk = events[i:i + step]
                res = await run_in_threadpool(engine.ingest, chunk)
                for e in chunk:
                    hour = pd.Timestamp(e["timestamp"]).hour
                    await hub.publish({"type": "event", "user": e["user"], "ts": e["timestamp"], "text": describe(e),
                                       "off": hour < 7 or hour >= 18})
                for u in {e["user"] for e in chunk}:
                    lat = engine.latest.get(u)
                    if lat:
                        await hub.publish({"type": "risk", "user": u, "score": lat["score"], "level": lat["level"], "day": lat["day"]})
                for a in res["alerts"]:
                    await hub.publish(a)
                self.sent += len(chunk)
                await asyncio.sleep(step / self.rate)
            self.state = "finished"
        except asyncio.CancelledError:
            self.state = "stopped"
            raise
        except Exception as exc:  # report the problem to the page instead of dying silently
            self.state, self.error = "error", str(exc)
        finally:
            await hub.publish({"type": "monitor", **self.status()})


monitor = Monitor()
