import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from . import database
from .config import settings
from .routers import alerts, auth, employees, export, live, monitor, overview, scoring, stream, users
from .services.model import model_service
from .services.store import store
from .services.stream import engine

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    model_service.load()
    store.load()
    yield


app = FastAPI(title="CyberSentinel API", version="1.0.0", lifespan=lifespan,
              description="AI-based insider threat detection using User Behavior Analytics.")

app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, overview.router, users.router, alerts.router, scoring.router, export.router, live.router, stream.router, employees.router, monitor.router):
    app.include_router(r)


@app.get("/api/health", tags=["system"])
def health():
    return {"status": "ok", "model_loaded": model_service.ready, "data_loaded": store.loaded,
            "features_loaded": store.features is not None, "user_days": int(len(store.scores)),
            "alerts": int(len(store.alerts)), "data_range": store.data_range(),
            "thresholds": {"high": settings.high_threshold, "medium": settings.medium_threshold},
            "stream": engine.stats()}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")
