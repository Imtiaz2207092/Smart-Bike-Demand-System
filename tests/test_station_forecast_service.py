from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.station_inventory_observations import (
    StationInventoryObservation,
)
from app.services.station_forecast_service import (
    build_station_forecasts,
    get_station_inventory_forecast,
)


def observation(station_id, bikes, recorded_at, **overrides):
    values = {
        "station_id": station_id,
        "station_name": f"Station {station_id}",
        "capacity": 20,
        "available_bikes": bikes,
        "station_status": "operational",
        "recorded_at": recorded_at,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_forecast_projects_recent_trend_and_classifies_status():
    generated_at = datetime(2026, 12, 5, 12, 5, tzinfo=timezone.utc)
    current_at = generated_at
    previous_at = current_at - timedelta(hours=1)
    previous = observation("A", 4, previous_at)
    current = observation("A", 10, current_at)

    forecasts = build_station_forecasts(
        [current],
        [previous, current],
        generated_at,
    )

    assert len(forecasts) == 1
    assert forecasts[0]["predicted_net_change"] == 6
    assert forecasts[0]["projected_available_bikes"] == 16
    assert forecasts[0]["projected_status"] == "surplus"
    assert forecasts[0]["forecast_status"] == "forecasted"


def test_forecast_reports_insufficient_history_without_a_one_hour_baseline():
    generated_at = datetime(2026, 12, 5, 12, 5, tzinfo=timezone.utc)
    current = observation(
        "A",
        8,
        generated_at - timedelta(minutes=5),
    )

    forecasts = build_station_forecasts([current], [current], generated_at)

    assert forecasts[0]["forecast_status"] == "insufficient_history"
    assert forecasts[0]["projected_available_bikes"] is None
    assert forecasts[0]["projected_status"] is None


def test_forecast_clamps_projection_to_station_capacity():
    generated_at = datetime(2026, 12, 5, 12, 5, tzinfo=timezone.utc)
    current_at = generated_at - timedelta(minutes=5)
    previous = observation("A", 10, current_at - timedelta(hours=1))
    current = observation("A", 18, current_at)

    forecasts = build_station_forecasts(
        [current],
        [previous, current],
        generated_at,
    )

    assert forecasts[0]["projected_available_bikes"] == 20
    assert forecasts[0]["projected_status"] == "surplus"


def test_forecast_uses_ml_prediction_when_available():
    generated_at = datetime(2026, 12, 5, 12, 5, tzinfo=timezone.utc)
    current_at = generated_at - timedelta(minutes=5)
    previous = observation("A", 10, current_at - timedelta(hours=1))
    current = observation("A", 12, current_at)

    forecasts = build_station_forecasts(
        [current],
        [previous, current],
        generated_at,
        ml_predictions={"A": 3},
    )

    assert forecasts[0]["projected_available_bikes"] == 3
    assert forecasts[0]["predicted_net_change"] == -9
    assert forecasts[0]["forecast_method"] == "station_inventory_ml"


def test_forecast_service_reads_station_history_from_database():
    engine = create_engine("sqlite:///:memory:")
    StationInventoryObservation.__table__.create(engine)
    session = sessionmaker(bind=engine)()
    generated_at = datetime(2026, 12, 5, 12, 5, tzinfo=timezone.utc)

    session.add_all([
        StationInventoryObservation(
            station_id="A",
            station_name="Station A",
            capacity=20,
            available_bikes=4,
            available_docks=16,
            station_status="operational",
            recorded_at=generated_at - timedelta(hours=1),
        ),
        StationInventoryObservation(
            station_id="A",
            station_name="Station A",
            capacity=20,
            available_bikes=10,
            available_docks=10,
            station_status="operational",
            recorded_at=generated_at,
        ),
    ])
    session.commit()

    result = get_station_inventory_forecast(session, generated_at)

    assert result["status"] == "success"
    assert result["forecastable_station_count"] == 1
    assert result["method"] == "recent_net_inventory_trend"
    assert result["model"]["status"] == "collecting_history"
    assert result["stations"][0]["projected_available_bikes"] == 16
    assert (
        result["stations"][0]["forecast_method"]
        == "recent_net_inventory_trend"
    )

    session.close()
    engine.dispose()
