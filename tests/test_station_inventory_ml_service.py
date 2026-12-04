from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.station_inventory_observations import (
    StationInventoryObservation,
)
from app.services import station_inventory_ml_service
from app.services.station_forecast_service import (
    get_station_inventory_forecast,
)
from app.services.station_inventory_ml_service import (
    build_station_inventory_training_samples,
    fit_station_inventory_model,
    predict_station_inventory_bikes,
)


def observation(station_id, bikes, recorded_at, capacity=20):
    return SimpleNamespace(
        station_id=station_id,
        capacity=capacity,
        available_bikes=bikes,
        station_status="operational",
        recorded_at=recorded_at,
    )


def make_history(start, hours=96):
    observations = []
    for step in range(hours * 2 + 1):
        recorded_at = start + timedelta(minutes=30 * step)
        bikes = 10 + round(
            3 * np.sin(2 * np.pi * step / 48)
        )
        observations.append(
            observation("A", bikes, recorded_at)
        )
    return observations


def test_training_samples_pair_current_inventory_with_later_observation():
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    history = make_history(start, hours=4)

    samples = build_station_inventory_training_samples(history)

    assert samples.features.shape[0] > 0
    assert samples.features.shape[1] == 10
    assert samples.targets.shape[0] == samples.features.shape[0]
    assert samples.timestamps[0] == start + timedelta(hours=1)


def test_model_trains_and_reports_time_ordered_validation_metrics():
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    history = make_history(start)
    latest = history[-1].recorded_at
    samples = build_station_inventory_training_samples(history)

    model, metadata = fit_station_inventory_model(
        samples,
        validation_start=latest - timedelta(hours=6),
        history_span=timedelta(hours=96),
        trained_at=latest,
    )

    assert model is not None
    assert metadata["status"] == "ready"
    assert metadata["training_sample_count"] >= 100
    assert metadata["validation_sample_count"] >= 10
    assert metadata["validation_mae_bikes"] is not None
    assert metadata["trend_baseline_mae_bikes"] is not None

    predictions = predict_station_inventory_bikes(
        model,
        [history[-1]],
        history[-4:],
    )

    assert set(predictions) == {"A"}
    assert 0 <= predictions["A"] <= history[-1].capacity


def test_forecast_endpoint_uses_trained_model_when_history_is_ready(monkeypatch):
    monkeypatch.setattr(station_inventory_ml_service, "_CACHED_MODEL", None)
    monkeypatch.setattr(
        station_inventory_ml_service,
        "_LAST_ATTEMPT_LATEST",
        None,
    )
    monkeypatch.setattr(
        station_inventory_ml_service,
        "_LAST_ATTEMPT_METADATA",
        None,
    )

    engine = create_engine("sqlite:///:memory:")
    StationInventoryObservation.__table__.create(engine)
    session = sessionmaker(bind=engine)()
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    history = make_history(start)
    session.add_all(
        [
            StationInventoryObservation(
                station_id=item.station_id,
                station_name="Station A",
                capacity=item.capacity,
                available_bikes=item.available_bikes,
                available_docks=item.capacity - item.available_bikes,
                station_status=item.station_status,
                recorded_at=item.recorded_at,
            )
            for item in history
        ]
    )
    session.commit()

    result = get_station_inventory_forecast(
        session,
        generated_at=history[-1].recorded_at,
    )

    assert result["method"] == "station_inventory_ml"
    assert result["model"]["status"] == "ready"
    assert result["ml_forecast_count"] == 1
    assert (
        result["stations"][0]["forecast_method"]
        == "station_inventory_ml"
    )

    session.close()
    engine.dispose()
