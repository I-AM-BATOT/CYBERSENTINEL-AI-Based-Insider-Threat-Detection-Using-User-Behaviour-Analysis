import json
from pathlib import Path

from fastapi import APIRouter, Depends, Query

from ..security import current_user
from ..services.model import model_service
from ..services.store import store

router = APIRouter(prefix="/api", tags=["dashboard"], dependencies=[Depends(current_user)])
_PERF = Path(__file__).resolve().parent.parent / "static" / "model_performance.json"


@router.get("/overview")
def overview(days: int = Query(90, ge=7, le=800, description="Look-back window ending at the last date in the data")):
    return store.overview(days)


@router.get("/analytics/risk-distribution")
def risk_distribution(bins: int = Query(20, ge=5, le=50)):
    return {"bins": store.risk_histogram(bins)}


@router.get("/model/performance")
def model_performance():
    return json.loads(_PERF.read_text(encoding="utf-8"))
