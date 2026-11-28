"""Score new data: either a ready feature table, or raw CERT-style log files."""
import io

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from ..config import settings
from ..security import current_user
from ..services import pipeline
from ..services.model import model_service
from ..services.store import level_of

router = APIRouter(prefix="/api/score", tags=["scoring"], dependencies=[Depends(current_user)])


def _need_model():
    if not model_service.ready:
        raise HTTPException(503, "Model files are not loaded on the server")


async def _read_csv(upload: UploadFile, usecols=None) -> pd.DataFrame:
    raw = await upload.read()
    if len(raw) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"{upload.filename} is larger than {settings.max_upload_mb} MB")
    try:
        return pd.read_csv(io.BytesIO(raw), usecols=usecols)
    except Exception as exc:  # malformed CSV
        raise HTTPException(422, f"Could not read {upload.filename} as CSV: {exc}")


def _respond(frame: pd.DataFrame, limit: int, explain_top: int, extra: dict) -> dict:
    scores = model_service.score(frame)
    out = frame[[c for c in ("user", "day") if c in frame.columns]].copy()
    if "day" in out:
        out["day"] = pd.to_datetime(out["day"]).dt.date.astype(str)
    out["risk_score"] = scores
    out["severity"] = [level_of(s) for s in scores]
    order = out["risk_score"].sort_values(ascending=False).index
    top_idx = list(order[:limit])
    explanations = model_service.explain(frame.loc[top_idx[:explain_top]], top_k=5) if explain_top else []
    items = out.loc[top_idx].to_dict("records")
    for i, exp in enumerate(explanations):
        items[i]["why"] = exp
    counts = out["severity"].value_counts()
    return {**extra, "rows_scored": int(len(out)),
            "summary": {"high": int(counts.get("high", 0)), "medium": int(counts.get("medium", 0)),
                        "low": int(counts.get("low", 0)), "max_risk": float(scores.max()) if len(scores) else 0.0},
            "items": items}


@router.post("/features")
async def score_feature_table(file: UploadFile = File(..., description="CSV with the model's feature columns"),
                              limit: int = Query(100, ge=1, le=1000), explain_top: int = Query(10, ge=0, le=50)):
    _need_model()
    frame = await _read_csv(file)
    missing = model_service.missing_columns(frame.columns)
    if missing:
        raise HTTPException(422, {"error": "Feature columns missing", "missing": missing})
    frame = frame.reset_index(drop=True)
    return _respond(frame, limit, explain_top, {"source": "feature_table"})


@router.post("/raw-logs")
async def score_raw_logs(logon: UploadFile = File(...), device: UploadFile | None = File(None),
                         file: UploadFile | None = File(None), email: UploadFile | None = File(None),
                         http: UploadFile | None = File(None), limit: int = Query(100, ge=1, le=1000),
                         explain_top: int = Query(10, ge=0, le=50)):
    """CERT-format CSVs (same columns as logon.csv, device.csv, file.csv, email.csv, http.csv)."""
    _need_model()
    frames = {}
    for name, up in (("logon", logon), ("device", device), ("file", file), ("email", email), ("http", http)):
        if up is None:
            continue
        needed = set(pipeline.REQUIRED_COLUMNS[name])
        frames[name] = await _read_csv(up, usecols=lambda c, n=needed: c in n)
    try:
        feat = pipeline.build_features(**frames)
    except pipeline.PipelineError as exc:
        raise HTTPException(422, str(exc))
    if feat.empty:
        raise HTTPException(422, "No usable rows found in the uploaded logs")
    feat = feat.reset_index(drop=True)
    return _respond(feat, limit, explain_top,
                    {"source": "raw_logs", "files_used": sorted(frames), "users": int(feat["user"].nunique()),
                     "note": "Rolling features need about 5+ prior active days per user to be meaningful."})
