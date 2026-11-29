"""Register employees to be monitored and simulate their activity through the real-time engine."""
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import database
from ..security import current_user, require_admin
from ..services import scenarios
from ..services.hub import hub
from ..services.replay import _COLS, events_for_row
from ..services.model import model_service
from ..services.store import store
from ..services.stream import engine

router = APIRouter(prefix="/api/employees", tags=["employees"], dependencies=[Depends(current_user)])


class NewEmployee(BaseModel):
    employee_id: str = Field(pattern=r"^[A-Za-z0-9_-]{3,20}$")
    full_name: str = Field(min_length=2, max_length=80)
    department: str = Field("General", max_length=60)


class Simulate(BaseModel):
    scenario: Literal["normal", "usb_exfiltration", "email_leak", "job_hunting"]
    days: int = Field(1, ge=1, le=20)


def _clock_start() -> str:
    return (pd.Timestamp.today().normalize() - pd.Timedelta(days=16)).date().isoformat()


@router.post("", status_code=201)
def create_employee(body: NewEmployee, user: dict = Depends(current_user)):
    known = set(store.users["user"]) if not store.users.empty else set()
    if database.get_employee(body.employee_id) or body.employee_id in known:
        raise HTTPException(409, f"Employee ID {body.employee_id} already exists")
    database.add_employee(body.employee_id, body.full_name, body.department, user["username"], _clock_start())
    return database.get_employee(body.employee_id)


@router.get("")
def list_employees():
    items = []
    for e in database.list_employees():
        latest = engine.latest.get(e["employee_id"])
        items.append({**e, "latest": {k: v for k, v in latest.items() if k != "vector"} if latest else None})
    return {"items": items}


_cases: dict[str, dict] = {}  # employee_id -> {"case": source user, "next": attack row index, "day": next day}


def _case_rows(source: str):
    """(normal days before the attack, first attack days) of a recorded insider, from the saved features."""
    if store.features is None or source not in store.features.index.get_level_values(0):
        return None
    f = store.features.xs(source, level=0).sort_index()
    hits = np.flatnonzero(f["label"].to_numpy() == 1)
    if not len(hits):
        return None
    first = int(hits[0])
    return f.iloc[max(0, first - 30):first], f.iloc[first:first + 10]


@router.get("/cases")
def list_cases():
    """Recorded insider cases from the dataset that can be replayed for a demo employee."""
    if store.features is None:
        return {"items": []}
    cand = store.users[store.users["ground_truth_insider"]].sort_values("max_risk", ascending=False).head(25)
    out = []
    for r in cand.itertuples():
        rows = _case_rows(r.user)
        if rows and len(rows[0]) >= 20 and len(rows[1]) >= 5:
            out.append({"case": r.user, "peak_risk": float(r.max_risk), "baseline_days": len(rows[0]), "attack_days": len(rows[1])})
        if len(out) == 5:
            break
    return {"items": out}


@router.get("/{employee_id}")
def employee_detail(employee_id: str):
    emp = database.get_employee(employee_id)
    if emp is None:
        raise HTTPException(404, "Employee not found")
    view = engine.user_view(employee_id) or {"timeline": [], "latest": None, "explanation": []}
    alerts = [a for a in database.recent_live_alerts(300) if a["user"] == employee_id][:10]
    keys = ("alert_id", "day", "risk_score", "severity", "trigger", "detected_at")
    return {**emp, **view, "alerts": [{k: a[k] for k in keys} for a in alerts]}


@router.post("/{employee_id}/simulate")
async def simulate(employee_id: str, body: Simulate):
    """Generate simulated activity for this employee, score it, and push any alerts to the live feed."""
    emp = database.get_employee(employee_id)
    if emp is None:
        raise HTTPException(404, "Employee not found")
    if not model_service.ready:
        raise HTTPException(503, "Model files are not loaded on the server")
    day = pd.Timestamp(emp["sim_next"] if employee_id in engine.users else _clock_start())
    alerts: list[dict] = []
    for _ in range(body.days):
        while day.day_of_week >= 5:
            day += pd.Timedelta(days=1)
        res = await run_in_threadpool(engine.ingest, scenarios.day_events(employee_id, day, body.scenario))
        alerts += res["alerts"] + await run_in_threadpool(engine.finalize, employee_id)
        day += pd.Timedelta(days=1)
    database.set_sim_next(employee_id, day.date().isoformat())
    for a in alerts:
        await hub.publish(a)
    return {"alerts": alerts, "next_simulated_day": day.date().isoformat()}


@router.delete("/{employee_id}")
def delete_employee(employee_id: str, _: dict = Depends(require_admin)):
    engine.forget(employee_id)
    database.delete_employee(employee_id)
    return {"status": "deleted"}


class CaseStep(BaseModel):
    action: Literal["baseline", "attack"]
    case: str | None = None
    days: int = Field(3, ge=1, le=10)


async def _replay(employee_id: str, rows: pd.DataFrame, day: pd.Timestamp):
    alerts: list[dict] = []
    for rec in rows[_COLS].to_dict("records"):
        while day.day_of_week >= 5:
            day += pd.Timedelta(days=1)
        events = events_for_row(employee_id, day, rec)
        if events:
            alerts += (await run_in_threadpool(engine.ingest, events))["alerts"]
        alerts += await run_in_threadpool(engine.finalize, employee_id)
        day += pd.Timedelta(days=1)
    return alerts, day


@router.post("/{employee_id}/case")
async def replay_case(employee_id: str, body: CaseStep):
    """Replay a recorded insider's normal weeks (baseline) or attack days for this demo employee."""
    if database.get_employee(employee_id) is None:
        raise HTTPException(404, "Employee not found")
    if not model_service.ready or store.features is None:
        raise HTTPException(503, "Model and feature files must be loaded on the server")
    if body.action == "baseline":
        rows = _case_rows(body.case or "")
        if rows is None:
            raise HTTPException(404, "Case not found")
        engine.forget(employee_id)
        start = pd.Timestamp.today().normalize() - pd.Timedelta(days=int(len(rows[0]) * 1.4) + 2)
        alerts, day = await _replay(employee_id, rows[0], start)
        _cases[employee_id] = {"case": body.case, "next": 0, "day": day}
        replayed = len(rows[0])
    else:
        st = _cases.get(employee_id)
        if not st or employee_id not in engine.users:
            raise HTTPException(409, "Build the baseline first (step 1)")
        part = _case_rows(st["case"])[1].iloc[st["next"]: st["next"] + body.days]
        if part.empty:
            raise HTTPException(409, "All attack days of this case have been replayed")
        alerts, st["day"] = await _replay(employee_id, part, st["day"])
        st["next"] += len(part)
        replayed = len(part)
    for a in alerts:
        await hub.publish(a)
    return {"alerts": alerts, "replayed_days": replayed}
