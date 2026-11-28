import csv
import io

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from ..security import current_user
from ..services.store import store

router = APIRouter(prefix="/api/export", tags=["reports"], dependencies=[Depends(current_user)])


@router.get("/users.csv")
def export_users():
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["user", "risk_level", "max_risk", "mean_risk", "days", "high_days", "medium_days", "last_day"])
    for r in store.users.sort_values("max_risk", ascending=False).itertuples():
        w.writerow([r.user, r.risk_level, r.max_risk, r.mean_risk, r.days, r.high_days, r.medium_days,
                    r.last_day.date().isoformat()])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=cybersentinel_users.csv"})
