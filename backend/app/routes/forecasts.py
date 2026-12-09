from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.services.demand_service import predict_demand

router = APIRouter(prefix="/api/forecast", tags=["Forecasting"])
FORECAST_TIME_ZONE = ZoneInfo("Asia/Dhaka")


class ForecastRequest(BaseModel):
    datetime: datetime
    season: int = Field(ge=1, le=6)
    holiday: int = Field(ge=0, le=1)
    workingday: int = Field(ge=0, le=1)
    weather: int = Field(ge=1, le=6)
    temp: float = Field(ge=-30, le=57)
    atemp: float = Field(ge=-37, le=63)
    humidity: float = Field(ge=0, le=100)
    windspeed: float = Field(ge=0, le=60)

    @field_validator("datetime")
    @classmethod
    def datetime_must_not_be_in_the_past(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            value = value.replace(tzinfo=FORECAST_TIME_ZONE)
        else:
            value = value.astimezone(FORECAST_TIME_ZONE)

        selected_minute = value.replace(second=0, microsecond=0)
        current_minute = datetime.now(FORECAST_TIME_ZONE).replace(
            second=0,
            microsecond=0,
        )
        if selected_minute < current_minute:
            raise ValueError("Forecast date and time must be now or in the future.")

        return value


@router.post("")
def create_forecast(payload: ForecastRequest):
    try:
        return predict_demand(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="The trained forecasting model is unavailable.",
        ) from exc
