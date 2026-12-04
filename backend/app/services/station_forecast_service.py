from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.models.station_inventory_observations import (
    StationInventoryObservation,
)
from app.services.station_status_service import classify_station_status


FORECAST_HORIZON = timedelta(hours=1)
MAX_CURRENT_AGE = timedelta(minutes=15)
REFERENCE_TOLERANCE = timedelta(minutes=10)
HISTORY_LOOKBACK = timedelta(minutes=90)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def project_available_bikes_from_trend(
    current_bikes: int,
    previous_bikes: int,
    current_at: datetime,
    previous_at: datetime,
    target_time: datetime,
    capacity: int,
) -> int:
    elapsed_seconds = (
        _as_utc(current_at) - _as_utc(previous_at)
    ).total_seconds()
    forecast_seconds = (
        _as_utc(target_time) - _as_utc(current_at)
    ).total_seconds()
    if elapsed_seconds <= 0 or forecast_seconds < 0 or capacity <= 0:
        raise ValueError("Invalid timestamps or station capacity for projection.")

    projected = round(
        current_bikes
        + (current_bikes - previous_bikes)
        * forecast_seconds
        / elapsed_seconds
    )
    return min(capacity, max(0, projected))


def build_station_forecasts(
    latest_observations: list[StationInventoryObservation],
    recent_observations: list[StationInventoryObservation],
    generated_at: datetime,
    ml_predictions: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    generated_at = _as_utc(generated_at)
    history_by_station: dict[str, list[StationInventoryObservation]] = {}
    for observation in recent_observations:
        history_by_station.setdefault(observation.station_id, []).append(
            observation
        )

    forecasts = []
    for current in latest_observations:
        current_at = _as_utc(current.recorded_at)
        station_forecast = {
            "station_id": current.station_id,
            "station_name": current.station_name,
            "capacity": current.capacity,
            "current_available_bikes": current.available_bikes,
            "current_status": classify_station_status(
                current.available_bikes,
                current.capacity,
            ),
            "observed_at": current_at.isoformat(),
            "predicted_net_change": None,
            "projected_available_bikes": None,
            "projected_status": None,
            "forecast_method": None,
            "forecast_status": "insufficient_history",
        }

        observation_age = generated_at - current_at
        if observation_age < timedelta(0):
            station_forecast["forecast_status"] = "invalid_timestamp"
            forecasts.append(station_forecast)
            continue
        if observation_age > MAX_CURRENT_AGE:
            station_forecast["forecast_status"] = "stale_data"
            forecasts.append(station_forecast)
            continue
        if current.station_status != "operational":
            station_forecast["forecast_status"] = "not_operational"
            forecasts.append(station_forecast)
            continue
        if current.capacity <= 0 or current.available_bikes < 0:
            station_forecast["forecast_status"] = "invalid_inventory"
            forecasts.append(station_forecast)
            continue

        reference_time = current_at - FORECAST_HORIZON
        eligible_history = [
            observation
            for observation in history_by_station.get(current.station_id, [])
            if _as_utc(observation.recorded_at) < current_at
            and abs(_as_utc(observation.recorded_at) - reference_time)
            <= REFERENCE_TOLERANCE
        ]
        if not eligible_history:
            forecasts.append(station_forecast)
            continue

        previous = min(
            eligible_history,
            key=lambda observation: abs(
                _as_utc(observation.recorded_at) - reference_time
            ),
        )
        previous_at = _as_utc(previous.recorded_at)
        ml_prediction = (
            ml_predictions.get(current.station_id)
            if ml_predictions is not None
            else None
        )
        if ml_prediction is not None:
            projected = min(current.capacity, max(0, ml_prediction))
            forecast_method = "station_inventory_ml"
        else:
            target_time = generated_at + FORECAST_HORIZON
            projected = project_available_bikes_from_trend(
                current_bikes=current.available_bikes,
                previous_bikes=previous.available_bikes,
                current_at=current_at,
                previous_at=previous_at,
                target_time=target_time,
                capacity=current.capacity,
            )
            forecast_method = "recent_net_inventory_trend"

        station_forecast.update(
            {
                "predicted_net_change": projected - current.available_bikes,
                "projected_available_bikes": projected,
                "projected_status": classify_station_status(
                    projected,
                    current.capacity,
                ),
                "forecast_method": forecast_method,
                "forecast_status": "forecasted",
            }
        )
        forecasts.append(station_forecast)

    return forecasts


def get_station_inventory_forecast(
    db: Session,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    from app.services.station_inventory_ml_service import (
        get_station_inventory_model,
        predict_station_inventory_bikes,
    )

    generated_at = _as_utc(generated_at or datetime.now(timezone.utc))
    observation_model = StationInventoryObservation

    latest_times = (
        db.query(
            observation_model.station_id.label("station_id"),
            func.max(observation_model.recorded_at).label("recorded_at"),
        )
        .group_by(observation_model.station_id)
        .subquery()
    )
    latest_observations = (
        db.query(observation_model)
        .join(
            latest_times,
            and_(
                observation_model.station_id == latest_times.c.station_id,
                observation_model.recorded_at == latest_times.c.recorded_at,
            ),
        )
        .all()
    )
    recent_observations = (
        db.query(observation_model)
        .filter(
            observation_model.recorded_at
            >= generated_at - HISTORY_LOOKBACK,
            observation_model.recorded_at <= generated_at,
        )
        .order_by(
            observation_model.station_id,
            observation_model.recorded_at,
        )
        .all()
    )

    model, model_metadata = get_station_inventory_model(db, generated_at)
    ml_predictions = (
        predict_station_inventory_bikes(
            model,
            latest_observations,
            recent_observations,
        )
        if model is not None
        else None
    )
    stations = build_station_forecasts(
        latest_observations,
        recent_observations,
        generated_at,
        ml_predictions=ml_predictions,
    )
    forecastable_count = sum(
        station["forecast_status"] == "forecasted"
        for station in stations
    )
    ml_forecast_count = sum(
        station["forecast_method"] == "station_inventory_ml"
        for station in stations
    )
    return {
        "status": "success" if forecastable_count else "insufficient_history",
        "method": (
            "station_inventory_ml"
            if ml_forecast_count
            else "recent_net_inventory_trend"
        ),
        "horizon_minutes": int(FORECAST_HORIZON.total_seconds() / 60),
        "generated_at": generated_at.isoformat(),
        "forecast_for": (generated_at + FORECAST_HORIZON).isoformat(),
        "model": model_metadata,
        "station_count": len(stations),
        "forecastable_station_count": forecastable_count,
        "ml_forecast_count": ml_forecast_count,
        "stations": stations,
    }
