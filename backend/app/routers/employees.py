"""Register employees to be monitored and simulate their activity through the real-time engine."""
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import database
from ..security import current_user, require_admin
from ..services import scenarios
from ..services.hub import hub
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
        while day.dayofweek >= 5:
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
