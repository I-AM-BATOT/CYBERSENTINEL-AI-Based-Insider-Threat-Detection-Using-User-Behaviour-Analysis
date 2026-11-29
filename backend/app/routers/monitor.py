from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..security import current_user
from ..services.monitor import monitor
from ..services.stream import engine

router = APIRouter(prefix="/api/monitor", tags=["monitor"], dependencies=[Depends(current_user)])


class StartBody(BaseModel):
    users: int = Field(20, ge=5, le=60)
    days: int = Field(7, ge=2, le=20)
    rate: float = Field(2, ge=0.5, le=60, description="events per second")


@router.post("/start")
async def start(body: StartBody):
    try:
        await monitor.start(body.users, body.days, body.rate)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))
    return monitor.status()


@router.post("/stop")
async def stop():
    await monitor.stop()
    return monitor.status()


@router.get("/status")
def status():
    return monitor.status()


@router.get("/board")
def board():
    rows = []
    for u in monitor.users:
        lat = engine.latest.get(u)
        if lat:
            rows.append({"user": u, "score": lat["score"], "level": lat["level"], "day": lat["day"]})
    return {"items": rows}
