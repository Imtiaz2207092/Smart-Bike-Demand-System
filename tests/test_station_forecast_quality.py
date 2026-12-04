from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.station_inventory_observations import (
    StationInventoryObservation,
)
from app.routes.station_forecasts import get_station_forecast_evaluation
from app.services.station_forecast_quality_service import (
    get_station_forecast_quality,
)


def create_session():
    engine = create_engine("sqlite:///:memory:")
    StationInventoryObservation.__table__.create(engine)
    session = sessionmaker(bind=engine)()
    return engine, session


def add_observation(session, station_id, bikes, recorded_at, capacity=100):
    session.add(
        StationInventoryObservation(
            station_id=station_id,
            station_name=f"Station {station_id}",
            capacity=capacity,
            available_bikes=bikes,
            available_docks=capacity - bikes,
            station_status="operational",
            recorded_at=recorded_at,
        )
    )


def test_quality_backtests_trend_against_later_inventory():
    engine, session = create_session()
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    add_observation(session, "A", 5, start)
    add_observation(session, "A", 10, start + timedelta(hours=1))
    add_observation(session, "A", 15, start + timedelta(hours=2))
    session.commit()

    result = get_station_forecast_quality(
        session,
        generated_at=start + timedelta(hours=2),
    )

    assert result["status"] == "preliminary"
    assert result["sample_count"] == 1
    assert result["station_count"] == 1
    assert result["metrics"]["trend_mae_bikes"] == 0
    assert result["metrics"]["persistence_mae_bikes"] == 5
    assert result["metrics"]["status_accuracy"] == 1

    session.close()
    engine.dispose()


def test_quality_reports_insufficient_history_without_future_observations():
    engine, session = create_session()
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    add_observation(session, "A", 5, start)
    add_observation(session, "A", 10, start + timedelta(hours=1))
    session.commit()

    result = get_station_forecast_quality(
        session,
        generated_at=start + timedelta(hours=1),
    )

    assert result["status"] == "insufficient_history"
    assert result["sample_count"] == 0
    assert result["metrics"] is None

    session.close()
    engine.dispose()


def test_quality_route_reports_insufficient_history():
    engine, session = create_session()

    result = get_station_forecast_evaluation(session)

    assert result["status"] == "insufficient_history"
    assert result["sample_count"] == 0

    session.close()
    engine.dispose()


def test_quality_reports_shortage_and_surplus_detection_metrics():
    engine, session = create_session()
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    add_observation(session, "short", 40, start)
    add_observation(session, "short", 20, start + timedelta(hours=1))
    add_observation(session, "short", 5, start + timedelta(hours=2))
    add_observation(session, "surplus", 60, start)
    add_observation(session, "surplus", 80, start + timedelta(hours=1))
    add_observation(session, "surplus", 95, start + timedelta(hours=2))
    session.commit()

    result = get_station_forecast_quality(
        session,
        generated_at=start + timedelta(hours=2),
    )

    assert result["sample_count"] == 2
    assert result["metrics"]["shortage"]["recall"] == 1
    assert result["metrics"]["shortage"]["precision"] == 1
    assert result["metrics"]["surplus"]["recall"] == 1
    assert result["metrics"]["surplus"]["precision"] == 1

    session.close()
    engine.dispose()
