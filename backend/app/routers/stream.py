"""Real-time endpoints: send log events in, get scored alerts out (REST + WebSocket)."""
import asyncio
from typing import Literal

import jwt
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from .. import database
from ..security import current_user, decode_token, require_admin
from ..services.hub import hub
from ..services.model import model_service
from ..services.store import store
from ..services.stream import engine

router = APIRouter(tags=["real-time"])


class StreamEvent(BaseModel):
    type: Literal["logon", "device", "file", "email", "http"]
    user: str
    timestamp: str = Field(description="ISO 8601 (2010-11-02T08:30:00) or CERT format (11/02/2010 08:30:00)")
    pc: str | None = None
    activity: str | None = Field(None, description="logon: Logon/Logoff, device: Connect/Disconnect")
    filename: str | None = None
    to: str | None = None
    cc: str | None = None
    bcc: str | None = None
    size: float | None = None
    attachments: float | None = None
    url: str | None = None


class EventBatch(BaseModel):
    events: list[StreamEvent] = Field(max_length=5000)


@router.post("/api/stream/events", dependencies=[Depends(current_user)])
async def ingest_events(batch: EventBatch):
    """Send log events. Each affected user is re-scored and any new alert is pushed to /ws/live."""
    if not model_service.ready:
        raise HTTPException(503, "Model files are not loaded on the server")
    result = await run_in_threadpool(engine.ingest, [e.model_dump() for e in batch.events])
    for alert in result["alerts"]:
        await hub.publish(alert)
    return result


@router.post("/api/stream/seed")
async def seed_history(before: str = Query(..., description="YYYY-MM-DD: history before this day is loaded"),
                       _: dict = Depends(require_admin)):
    """Load each user's past days (from features_v4.csv) so rolling baselines exist when streaming starts."""
    if store.features is None:
        raise HTTPException(503, "features_v4.csv is not loaded")
    try:
        cutoff = pd.Timestamp(before)
    except ValueError:
        raise HTTPException(422, "before must look like 2010-11-01")
    days = store.features.index.get_level_values("day")
    return await run_in_threadpool(engine.seed, store.features.loc[days < cutoff], cutoff)


@router.post("/api/stream/reset")
def reset_stream(clear_alerts: bool = True, _: dict = Depends(require_admin)):
    engine.reset()
    if clear_alerts:
        database.clear_live_alerts()
    return {"status": "reset", "alerts_cleared": clear_alerts}


@router.get("/api/live/status", dependencies=[Depends(current_user)])
def live_status():
    return {**engine.stats(), "websocket_subscribers": len(hub.subscribers)}


@router.get("/api/live/alerts", dependencies=[Depends(current_user)])
def live_alerts(limit: int = Query(50, ge=1, le=500), severity: str | None = Query(None, pattern="^(medium|high)$")):
    return {"items": database.recent_live_alerts(limit, severity)}


@router.websocket("/ws/live")
async def live_feed(ws: WebSocket, token: str = Query(...)):
    """Pushes each new alert the moment it is raised. Sends a heartbeat every 15 s when quiet."""
    try:
        decode_token(token)
    except jwt.PyJWTError:
        await ws.close(code=4401)
        return
    await ws.accept()
    queue = hub.subscribe()
    try:
        await ws.send_json({"type": "hello", "status": engine.stats()})
        while True:
            try:
                await ws.send_json(await asyncio.wait_for(queue.get(), timeout=15))
            except asyncio.TimeoutError:
                await ws.send_json({"type": "heartbeat"})
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        hub.unsubscribe(queue)
