from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import groupby
from threading import Lock
from typing import Any, Iterable

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.station_inventory_observations import (
    StationInventoryObservation,
)
from app.services.station_forecast_service import (
    REFERENCE_TOLERANCE,
    _as_utc,
    project_available_bikes_from_trend,
)


HISTORY_WINDOW = timedelta(days=7)
MINIMUM_HISTORY = timedelta(hours=24)
VALIDATION_WINDOW = timedelta(hours=6)
SAMPLE_INTERVAL = timedelta(minutes=30)
MODEL_REFRESH_INTERVAL = timedelta(hours=6)
MINIMUM_TRAINING_SAMPLES = 100
MINIMUM_VALIDATION_SAMPLES = 10
FEATURE_COUNT = 10


@dataclass(frozen=True)
class StationInventoryTrainingSamples:
    features: np.ndarray
    targets: np.ndarray
    timestamps: list[datetime]
    capacities: np.ndarray
    trend_predictions: np.ndarray
    persistence_predictions: np.ndarray


@dataclass(frozen=True)
class _CachedModel:
    estimator: HistGradientBoostingRegressor
    metadata: dict[str, Any]
    data_through: datetime


_MODEL_LOCK = Lock()
_CACHED_MODEL: _CachedModel | None = None
_LAST_ATTEMPT_LATEST: datetime | None = None
_LAST_ATTEMPT_METADATA: dict[str, Any] | None = None


def _feature_vector(
    current: StationInventoryObservation,
    previous: StationInventoryObservation,
) -> list[float]:
    current_at = _as_utc(current.recorded_at)
    hour = current_at.hour + current_at.minute / 60
    weekday = current_at.weekday()
    return [
        float(current.capacity),
        float(current.available_bikes),
        current.available_bikes / current.capacity,
        float(previous.available_bikes),
        float(current.available_bikes - previous.available_bikes),
        float(np.sin(2 * np.pi * hour / 24)),
        float(np.cos(2 * np.pi * hour / 24)),
        float(np.sin(2 * np.pi * weekday / 7)),
        float(np.cos(2 * np.pi * weekday / 7)),
        float(weekday >= 5),
    ]


def _nearest_observation(
    observations: list[StationInventoryObservation],
    timestamps: list[datetime],
    target: datetime,
    lower: int,
    upper: int,
) -> StationInventoryObservation | None:
    start = bisect_left(
        timestamps,
        target - REFERENCE_TOLERANCE,
        lower,
        upper,
    )
    end = bisect_right(
        timestamps,
        target + REFERENCE_TOLERANCE,
        start,
        upper,
    )
    return min(
        observations[start:end],
        key=lambda item: abs(_as_utc(item.recorded_at) - target),
        default=None,
    )


def build_station_inventory_training_samples(
    observations: Iterable[StationInventoryObservation],
) -> StationInventoryTrainingSamples:
    feature_rows: list[list[float]] = []
    targets: list[int] = []
    sample_times: list[datetime] = []
    capacities: list[int] = []
    trend_predictions: list[int] = []
    persistence_predictions: list[int] = []

    for _, grouped_observations in groupby(
        observations,
        key=lambda item: item.station_id,
    ):
        station_observations = list(grouped_observations)
        station_observations.sort(
            key=lambda item: _as_utc(item.recorded_at)
        )
        timestamps = [
            _as_utc(item.recorded_at)
            for item in station_observations
        ]
        last_sample_at: datetime | None = None

        for current_index, current in enumerate(station_observations):
            current_at = timestamps[current_index]
            if (
                last_sample_at is not None
                and current_at - last_sample_at < SAMPLE_INTERVAL
            ):
                continue
            if (
                current.station_status != "operational"
                or current.capacity <= 0
                or not 0 <= current.available_bikes <= current.capacity
            ):
                continue

            previous = _nearest_observation(
                station_observations,
                timestamps,
                current_at - timedelta(hours=1),
                0,
                current_index,
            )
            actual = _nearest_observation(
                station_observations,
                timestamps,
                current_at + timedelta(hours=1),
                current_index + 1,
                len(station_observations),
            )
            if (
                previous is None
                or actual is None
                or previous.station_status != "operational"
                or actual.station_status != "operational"
                or previous.capacity != current.capacity
                or actual.capacity != current.capacity
                or not 0 <= previous.available_bikes <= previous.capacity
                or not 0 <= actual.available_bikes <= actual.capacity
            ):
                continue

            target_time = current_at + timedelta(hours=1)
            trend_prediction = project_available_bikes_from_trend(
                current_bikes=current.available_bikes,
                previous_bikes=previous.available_bikes,
                current_at=current_at,
                previous_at=_as_utc(previous.recorded_at),
                target_time=target_time,
                capacity=current.capacity,
            )
            feature_rows.append(_feature_vector(current, previous))
            targets.append(actual.available_bikes)
            sample_times.append(current_at)
            capacities.append(current.capacity)
            trend_predictions.append(trend_prediction)
            persistence_predictions.append(current.available_bikes)
            last_sample_at = current_at

    return StationInventoryTrainingSamples(
        features=np.asarray(feature_rows, dtype=float).reshape(
            (-1, FEATURE_COUNT)
        ),
        targets=np.asarray(targets, dtype=float),
        timestamps=sample_times,
        capacities=np.asarray(capacities, dtype=int),
        trend_predictions=np.asarray(trend_predictions, dtype=float),
        persistence_predictions=np.asarray(
            persistence_predictions,
            dtype=float,
        ),
    )


def fit_station_inventory_model(
    samples: StationInventoryTrainingSamples,
    validation_start: datetime,
    history_span: timedelta,
    trained_at: datetime,
) -> tuple[HistGradientBoostingRegressor | None, dict[str, Any]]:
    validation_start = _as_utc(validation_start)
    validation_mask = np.asarray(
        [sample_time >= validation_start for sample_time in samples.timestamps],
        dtype=bool,
    )
    training_end = validation_start - timedelta(hours=1)
    training_mask = np.asarray(
        [sample_time < training_end for sample_time in samples.timestamps],
        dtype=bool,
    )
    training_count = int(np.count_nonzero(training_mask))
    validation_count = int(np.count_nonzero(validation_mask))

    metadata: dict[str, Any] = {
        "status": "insufficient_training_samples",
        "method": "hist_gradient_boosting",
        "history_span_hours": round(
            history_span.total_seconds() / 3600,
            2,
        ),
        "training_sample_count": training_count,
        "validation_sample_count": validation_count,
        "trained_at": None,
        "validation_mae_bikes": None,
        "trend_baseline_mae_bikes": None,
        "persistence_baseline_mae_bikes": None,
        "message": (
            "More complete station history is needed before the ML model "
            "can be trained and evaluated."
        ),
    }

    if (
        training_count < MINIMUM_TRAINING_SAMPLES
        or validation_count < MINIMUM_VALIDATION_SAMPLES
    ):
        return None, metadata

    estimator = HistGradientBoostingRegressor(
        learning_rate=0.08,
        max_iter=100,
        max_leaf_nodes=15,
        min_samples_leaf=10,
        l2_regularization=1.0,
        early_stopping=False,
        random_state=42,
    )
    estimator.fit(
        samples.features[training_mask],
        samples.targets[training_mask],
    )

    validation_predictions = np.clip(
        np.rint(estimator.predict(samples.features[validation_mask])),
        0,
        samples.capacities[validation_mask],
    )
    validation_targets = samples.targets[validation_mask]
    validation_mae = float(
        np.mean(np.abs(validation_predictions - validation_targets))
    )
    trend_mae = float(
        np.mean(
            np.abs(
                samples.trend_predictions[validation_mask]
                - validation_targets
            )
        )
    )
    persistence_mae = float(
        np.mean(
            np.abs(
                samples.persistence_predictions[validation_mask]
                - validation_targets
            )
        )
    )

    metadata.update(
        {
            "status": "ready",
            "training_sample_count": training_count,
            "validation_sample_count": validation_count,
            "trained_at": _as_utc(trained_at).isoformat(),
            "validation_mae_bikes": round(validation_mae, 3),
            "trend_baseline_mae_bikes": round(trend_mae, 3),
            "persistence_baseline_mae_bikes": round(
                persistence_mae,
                3,
            ),
            "message": (
                "Preliminary station-level ML model. Validation uses the "
                "most recent six hours and does not certify future accuracy."
            ),
        }
    )
    return estimator, metadata


def get_station_inventory_model(
    db: Session,
    generated_at: datetime,
) -> tuple[HistGradientBoostingRegressor | None, dict[str, Any]]:
    global _CACHED_MODEL, _LAST_ATTEMPT_LATEST, _LAST_ATTEMPT_METADATA

    generated_at = _as_utc(generated_at)
    observation_model = StationInventoryObservation
    earliest, latest = db.query(
        func.min(observation_model.recorded_at),
        func.max(observation_model.recorded_at),
    ).filter(
        observation_model.recorded_at <= generated_at,
    ).one()

    if earliest is None or latest is None:
        return None, {
            "status": "collecting_history",
            "method": "hist_gradient_boosting",
            "history_span_hours": 0,
            "minimum_history_hours": int(
                MINIMUM_HISTORY.total_seconds() / 3600
            ),
            "training_sample_count": 0,
            "validation_sample_count": 0,
            "message": "Waiting for station inventory history.",
        }

    earliest = _as_utc(earliest)
    latest = _as_utc(latest)
    history_span = latest - earliest

    with _MODEL_LOCK:
        if (
            _CACHED_MODEL is not None
            and latest - _CACHED_MODEL.data_through
            < MODEL_REFRESH_INTERVAL
        ):
            return _CACHED_MODEL.estimator, dict(_CACHED_MODEL.metadata)

        if history_span < MINIMUM_HISTORY:
            return None, {
                "status": "collecting_history",
                "method": "hist_gradient_boosting",
                "history_span_hours": round(
                    history_span.total_seconds() / 3600,
                    2,
                ),
                "minimum_history_hours": int(
                    MINIMUM_HISTORY.total_seconds() / 3600
                ),
                "training_sample_count": 0,
                "validation_sample_count": 0,
                "message": (
                    "Collect at least 24 hours of station history before "
                    "training the preliminary ML model."
                ),
            }

        if (
            _CACHED_MODEL is None
            and _LAST_ATTEMPT_LATEST is not None
            and latest - _LAST_ATTEMPT_LATEST < timedelta(hours=1)
            and _LAST_ATTEMPT_METADATA is not None
        ):
            return None, dict(_LAST_ATTEMPT_METADATA)

        query_start = max(latest - HISTORY_WINDOW, earliest)
        observations = (
            db.query(observation_model)
            .filter(
                observation_model.recorded_at >= query_start,
                observation_model.recorded_at <= latest,
            )
            .order_by(
                observation_model.station_id,
                observation_model.recorded_at,
                observation_model.id,
            )
            .yield_per(5000)
        )
        samples = build_station_inventory_training_samples(observations)
        estimator, metadata = fit_station_inventory_model(
            samples=samples,
            validation_start=latest - VALIDATION_WINDOW,
            history_span=min(history_span, HISTORY_WINDOW),
            trained_at=generated_at,
        )

        if estimator is None:
            _LAST_ATTEMPT_LATEST = latest
            _LAST_ATTEMPT_METADATA = dict(metadata)
            return None, metadata

        _CACHED_MODEL = _CachedModel(
            estimator=estimator,
            metadata=dict(metadata),
            data_through=latest,
        )
        _LAST_ATTEMPT_LATEST = latest
        _LAST_ATTEMPT_METADATA = dict(metadata)
        return estimator, metadata


def predict_station_inventory_bikes(
    estimator: HistGradientBoostingRegressor,
    latest_observations: list[StationInventoryObservation],
    recent_observations: list[StationInventoryObservation],
) -> dict[str, int]:
    history_by_station: dict[
        str,
        list[StationInventoryObservation],
    ] = {}
    for observation in recent_observations:
        history_by_station.setdefault(observation.station_id, []).append(
            observation
        )

    station_ids: list[str] = []
    feature_rows: list[list[float]] = []
    capacities: list[int] = []

    for current in latest_observations:
        current_at = _as_utc(current.recorded_at)
        station_history = history_by_station.get(current.station_id, [])
        station_history.sort(key=lambda item: _as_utc(item.recorded_at))
        timestamps = [_as_utc(item.recorded_at) for item in station_history]
        previous = _nearest_observation(
            station_history,
            timestamps,
            current_at - timedelta(hours=1),
            0,
            bisect_left(timestamps, current_at),
        )
        if (
            previous is None
            or current.station_status != "operational"
            or previous.station_status != "operational"
            or current.capacity <= 0
            or previous.capacity != current.capacity
            or not 0 <= current.available_bikes <= current.capacity
            or not 0 <= previous.available_bikes <= previous.capacity
        ):
            continue

        station_ids.append(current.station_id)
        feature_rows.append(_feature_vector(current, previous))
        capacities.append(current.capacity)

    if not feature_rows:
        return {}

    predictions = np.clip(
        np.rint(estimator.predict(np.asarray(feature_rows, dtype=float))),
        0,
        np.asarray(capacities, dtype=int),
    )
    return {
        station_id: int(prediction)
        for station_id, prediction in zip(station_ids, predictions)
    }
