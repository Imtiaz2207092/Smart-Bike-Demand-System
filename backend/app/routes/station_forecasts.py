from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.station_forecast_service import (
    get_station_inventory_forecast,
)


router = APIRouter(
    prefix="/stations",
    tags=["Station Forecasts"],
)


@router.get("/forecast")
def get_station_forecasts(db: Session = Depends(get_db)):
    """Return one-hour inventory and shortage/surplus forecasts per station."""
    return get_station_inventory_forecast(db)
