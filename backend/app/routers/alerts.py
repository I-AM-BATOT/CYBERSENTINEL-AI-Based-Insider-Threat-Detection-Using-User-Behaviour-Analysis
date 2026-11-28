import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .. import database
from ..security import current_user
from ..services.store import store

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


class StatusUpdate(BaseModel):
    status: str
    note: str | None = None


def _decorate(rows, statuses):
    out = []
    for r in rows:
        st = statuses.get(r["alert_id"])
        out.append({**r, "status": st["status"] if st else "open", "note": st["note"] if st else None})
    return out


def _query(severity, user, date_from, date_to, min_score, sort, order, status):
    df = store.filter_alerts(severity, user, date_from, date_to, min_score, sort, order)
    statuses = database.all_statuses()
    if status:
        df = df[[statuses.get(i, {"status": "open"})["status"] == status for i in df["alert_id"]]]
    return df, statuses


@router.get("")
def list_alerts(severity: str | None = Query(None, pattern="^(medium|high)$"), user: str | None = None,
                date_from: date | None = None, date_to: date | None = None, min_score: float | None = None,
                status: str | None = Query(None, pattern="^(open|investigating|resolved|false_positive)$"),
                sort: str = "day", order: str = Query("desc", pattern="^(asc|desc)$"),
                page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
                _: dict = Depends(current_user)):
    df, statuses = _query(severity, user, date_from, date_to, min_score, sort, order, status)
    page_df = df.iloc[(page - 1) * page_size: page * page_size]
    rows = [{"alert_id": r.alert_id, "user": r.user, "day": r.day.date().isoformat(),
             "risk_score": float(r.risk_score), "severity": r.level} for r in page_df.itertuples()]
    counts = df["level"].value_counts()
    return {"total": int(len(df)), "page": page, "page_size": page_size,
            "counts": {"high": int(counts.get("high", 0)), "medium": int(counts.get("medium", 0))},
            "items": _decorate(rows, statuses)}


@router.get("/export.csv")
def export_alerts(severity: str | None = Query(None, pattern="^(medium|high)$"), user: str | None = None,
                  date_from: date | None = None, date_to: date | None = None, min_score: float | None = None,
                  status: str | None = None, _: dict = Depends(current_user)):
    df, statuses = _query(severity, user, date_from, date_to, min_score, "day", "desc", status)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["alert_id", "user", "day", "risk_score", "severity", "status", "note"])
    for r in df.itertuples():
        st = statuses.get(r.alert_id, {})
        w.writerow([r.alert_id, r.user, r.day.date().isoformat(), r.risk_score, r.level,
                    st.get("status", "open"), st.get("note") or ""])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=cybersentinel_alerts.csv"})


@router.get("/{alert_id}")
def alert_detail(alert_id: str, _: dict = Depends(current_user)):
    detail = store.alert_detail(alert_id)
    if detail is None:
        live = database.latest_live_alert(alert_id)  # an alert raised by the real-time engine
        if live is None:
            raise HTTPException(404, "Alert not found")
        detail = {k: live[k] for k in ("alert_id", "user", "day", "risk_score", "severity", "explanation",
                                       "trigger", "partial_day", "detected_at")}
        detail["source"] = "live"
    st = database.get_status(alert_id)
    detail.update({"status": st["status"] if st else "open", "note": st["note"] if st else None,
                   "updated_by": st["updated_by"] if st else None, "updated_at": st["updated_at"] if st else None})
    return detail


@router.patch("/{alert_id}/status")
def update_status(alert_id: str, body: StatusUpdate, user: dict = Depends(current_user)):
    if body.status not in database.VALID_STATUSES:
        raise HTTPException(422, f"status must be one of {database.VALID_STATUSES}")
    if store.alert_detail(alert_id) is None and database.latest_live_alert(alert_id) is None:
        raise HTTPException(404, "Alert not found")
    return database.set_status(alert_id, body.status, body.note, user["username"])
