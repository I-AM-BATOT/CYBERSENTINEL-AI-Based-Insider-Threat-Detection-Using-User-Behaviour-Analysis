"""Simulated real-time alert feed over WebSocket (replays real high-risk alerts from the dataset)."""
import asyncio
import random
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from ..security import decode_token
from ..services.store import store

router = APIRouter(tags=["live"])


@router.websocket("/ws/alerts")
async def live_alerts(ws: WebSocket, token: str = Query(...), interval: float = Query(3.0, ge=0.05, le=60),
                      limit: int = Query(0, ge=0, description="Stop after this many messages (0 = unlimited)")):
    try:
        decode_token(token)
    except jwt.PyJWTError:
        await ws.close(code=4401)
        return
    await ws.accept()
    pool = store.alerts[store.alerts["level"] == "high"].sort_values("day")
    if pool.empty:
        await ws.send_json({"type": "info", "message": "No high-risk alerts available to replay"})
        await ws.close()
        return
    rows = list(pool.itertuples())
    i = random.randrange(len(rows))
    sent = 0
    try:
        while True:
            r = rows[i % len(rows)]
            await ws.send_json({"type": "alert", "simulated": True, "alert_id": r.alert_id, "user": r.user,
                                "day": r.day.date().isoformat(), "risk_score": float(r.risk_score),
                                "severity": r.level, "emitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            i += 1
            sent += 1
            if limit and sent >= limit:
                await ws.close()
                return
            await asyncio.sleep(interval)
    except WebSocketDisconnect:
        return
