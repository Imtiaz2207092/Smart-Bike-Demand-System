from contextlib import asynccontextmanager
import logging
from threading import Event, Thread

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import Base, engine
from app.models import (
    Station,
    StationInventoryObservation,
    StationSnapshot,
)
from app.routes.stations import router as station_router
from app.routes.snapshots import router as snapshot_router
from app.routes.status import router as status_router
from app.routes.models import router as model_router
from app.routes.redistribution import router as redistribution_router
from app.routes.forecasts import router as forecast_router
from app.routes.station_forecasts import router as station_forecast_router
from app.services.station_snapshot_collector import (
    run_station_snapshot_collector,
)


Base.metadata.create_all(bind=engine)
# create_all does not add indexes when the observation table already exists.
for index in StationInventoryObservation.__table__.indexes:
    index.create(bind=engine, checkfirst=True)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = Event()
    collector = Thread(
        target=run_station_snapshot_collector,
        args=(stop_event,),
        name="station-snapshot-collector",
        daemon=True,
    )
    collector.start()
    try:
        yield
    finally:
        stop_event.set()
        collector.join(timeout=65)
        if collector.is_alive():
            logger.warning("Station snapshot collector did not stop before timeout.")


app = FastAPI(
    title="Smart Bicycle Demand Forecasting & Redistribution System",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(status_router)
app.include_router(station_router)
app.include_router(snapshot_router)
app.include_router(model_router)
app.include_router(redistribution_router)
app.include_router(forecast_router)
app.include_router(station_forecast_router)


@app.get("/")
def root():
    return {
        "message": "Smart Bicycle Backend API",
        "status": "running"
    }


@app.get("/api/health")
def api_health():
    return {
        "status": "ok",
        "service": "smart-bike-backend",
        "message": "Backend is running.",
    }