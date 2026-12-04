from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.gbfs_service import gbfs_service
from app.services.redistribution_service import recommend_redistribution

from app.routes.forecasts import ForecastRequest
from app.services.demand_service import predict_demand
from app.services.forecast_redistribution_service import (
    recommend_forecast_redistribution,
)
from app.services.station_forecast_redistribution_service import (
    recommend_station_forecast_redistribution,
)
from app.services.station_forecast_service import (
    get_station_inventory_forecast,
)


router = APIRouter(
    prefix="/api/redistribution",
    tags=["Redistribution"],
)


@router.get("")
def get_redistribution_recommendations():
    """Generate redistribution recommendations from the latest GBFS station data."""
    try:
        latest_data = gbfs_service.fetch_latest()

        if not isinstance(latest_data, dict):
            raise HTTPException(
                status_code=503,
                detail="Station data is currently unavailable.",
            )

        stations = latest_data.get("stations", [])

        if not stations:
            return {
                "status": "no_data",
                "message": "No station data is available for redistribution.",
                "source": latest_data.get("source"),
                "stale": latest_data.get("stale", False),
                "recommendations": [],
                "total_bikes_to_transfer": 0,
                "unmatched_surplus_stations": [],
                "unmatched_shortage_stations": [],
                "skipped_station_ids": [],
            }

        result = recommend_redistribution(stations)

        return {
            "status": "success",
            "message": "Redistribution recommendations generated.",
            "source": latest_data.get("source"),
            "fetch_status": latest_data.get("fetch_status"),
            "stale": latest_data.get("stale", False),
            "last_successful_fetch": latest_data.get("last_successful_fetch"),
            "station_count": len(stations),
            **result,
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Failed to generate redistribution recommendations: {exc}",
        ) from exc


@router.post("/forecast")
def get_forecast_informed_redistribution(payload: ForecastRequest):
    """Generate transfer suggestions informed by the system-wide forecast."""
    try:
        forecast = predict_demand(payload.model_dump())
        latest_data = gbfs_service.fetch_latest()

        if not isinstance(latest_data, dict):
            raise HTTPException(
                status_code=503,
                detail="Station data is currently unavailable.",
            )

        stations = latest_data.get("stations", [])

        if not stations:
            return {
                "status": "no_data",
                "message": "No station data is available for redistribution.",
                "forecast": forecast,
                "forecast_scope": "system-wide, not station-specific",
                "recommendations": [],
                "total_bikes_to_transfer": 0,
                "unmatched_surplus_stations": [],
                "unmatched_shortage_stations": [],
                "skipped_station_ids": [],
            }

        result = recommend_forecast_redistribution(
            stations=stations,
            is_peak_hour=forecast["is_peak_hour"],
        )

        return {
            "status": "success",
            "message": (
                "Forecast-informed redistribution suggestions generated. "
                "No station inventory has been changed."
            ),
            "source": latest_data.get("source"),
            "fetch_status": latest_data.get("fetch_status"),
            "stale": latest_data.get("stale", False),
            "last_successful_fetch": latest_data.get(
                "last_successful_fetch"
            ),
            "station_count": len(stations),
            "forecast": forecast,
            "forecast_scope": "system-wide, not station-specific",
            "forecast_signal_used": {
                "is_peak_hour": forecast["is_peak_hour"],
                "target_bike_percentage": (
                    result["target_bike_percentage"]
                ),
            },
            **result,
        }

    except HTTPException:
        raise
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="The trained forecasting model is unavailable.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid forecast input: {exc}",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=(
                "Failed to generate forecast-informed redistribution "
                f"suggestions: {exc}"
            ),
        ) from exc


@router.get("/forecast/stations")
def get_station_forecast_redistribution(
    db: Session = Depends(get_db),
):
    """Suggest transfers using projected one-hour station inventories."""
    forecast = get_station_inventory_forecast(db)
    forecast_stations = forecast.get("stations", [])
    forecastable_count = forecast.get("forecastable_station_count", 0)

    if not forecastable_count:
        result = recommend_station_forecast_redistribution(
            forecasts=forecast_stations,
            live_stations=[],
        )
        return {
            "status": "insufficient_history",
            "message": (
                "No station has enough fresh history for a transfer plan."
            ),
            "forecast": {
                "method": forecast["method"],
                "horizon_minutes": forecast["horizon_minutes"],
                "generated_at": forecast["generated_at"],
                "forecast_for": forecast["forecast_for"],
            },
            **result,
        }

    latest_data = gbfs_service.fetch_latest()
    if (
        not isinstance(latest_data, dict)
        or latest_data.get("fetch_status") != "ok"
        or latest_data.get("stale") is not False
        or not latest_data.get("stations")
    ):
        raise HTTPException(
            status_code=503,
            detail=(
                "Fresh station locations and operational status are "
                "required to generate a forecast transfer plan."
            ),
        )

    result = recommend_station_forecast_redistribution(
        forecasts=forecast_stations,
        live_stations=latest_data["stations"],
    )
    return {
        "status": (
            "success"
            if result["eligible_station_count"]
            else "no_eligible_stations"
        ),
        "message": (
            "Forecast-based transfer suggestions generated. "
            "No station inventory has been changed."
            if result["eligible_station_count"]
            else "No forecasted stations were eligible for transfers."
        ),
        "source": latest_data.get("source"),
        "stale": latest_data.get("stale", True),
        "forecast": {
            "method": forecast["method"],
            "horizon_minutes": forecast["horizon_minutes"],
            "generated_at": forecast["generated_at"],
            "forecast_for": forecast["forecast_for"],
        },
        **result,
    }
