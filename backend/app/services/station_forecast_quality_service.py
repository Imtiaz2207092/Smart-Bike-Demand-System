from __future__ import annotations

from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
from itertools import groupby
from typing import Any, Iterable

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.station_inventory_observations import (
    StationInventoryObservation,
)
from app.services.station_forecast_service import (
    FORECAST_HORIZON,
    REFERENCE_TOLERANCE,
    _as_utc,
    project_available_bikes_from_trend,
)
from app.services.station_status_service import classify_station_status


EVALUATION_WINDOW = timedelta(days=7)
MINIMUM_REVIEW_HISTORY = timedelta(days=7)
MINIMUM_REVIEW_SAMPLES = 100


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
    candidates = observations[start:end]
    return min(
        candidates,
        key=lambda item: abs(_as_utc(item.recorded_at) - target),
        default=None,
    )


def _class_metrics(
    counts: dict[str, dict[str, int]],
    label: str,
) -> dict[str, float | int | None]:
    values = counts[label]
    true_positive = values["true_positive"]
    false_positive = values["false_positive"]
    false_negative = values["false_negative"]
    precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive
        else None
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if true_positive + false_negative
        else None
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None
        and recall is not None
        and precision + recall
        else None
    )
    return {
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "precision": round(precision, 4) if precision is not None else None,
        "recall": round(recall, 4) if recall is not None else None,
        "f1": round(f1, 4) if f1 is not None else None,
    }


def evaluate_station_forecast_history(
    observations: Iterable[StationInventoryObservation],
    evaluation_start: datetime,
    evaluation_end: datetime,
    generated_at: datetime,
    history_span: timedelta,
) -> dict[str, Any]:
    evaluation_start = _as_utc(evaluation_start)
    evaluation_end = _as_utc(evaluation_end)
    generated_at = _as_utc(generated_at)

    sample_count = 0
    stations_with_samples = 0
    trend_absolute_error = 0
    persistence_absolute_error = 0
    correct_status_predictions = 0
    class_counts = {
        label: {
            "true_positive": 0,
            "false_positive": 0,
            "false_negative": 0,
        }
        for label in ("shortage", "surplus")
    }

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
        last_evaluated_at = None
        station_sample_count = 0

        for current_index, current in enumerate(station_observations):
            current_at = timestamps[current_index]
            if not evaluation_start <= current_at <= evaluation_end:
                continue
            if (
                last_evaluated_at is not None
                and current_at - last_evaluated_at < FORECAST_HORIZON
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
                current_at - FORECAST_HORIZON,
                0,
                current_index,
            )
            actual = _nearest_observation(
                station_observations,
                timestamps,
                current_at + FORECAST_HORIZON,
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

            prediction = project_available_bikes_from_trend(
                current_bikes=current.available_bikes,
                previous_bikes=previous.available_bikes,
                current_at=current_at,
                previous_at=_as_utc(previous.recorded_at),
                target_time=current_at + FORECAST_HORIZON,
                capacity=current.capacity,
            )
            actual_status = classify_station_status(
                actual.available_bikes,
                actual.capacity,
            )
            predicted_status = classify_station_status(
                prediction,
                current.capacity,
            )

            trend_absolute_error += abs(
                prediction - actual.available_bikes
            )
            persistence_absolute_error += abs(
                current.available_bikes - actual.available_bikes
            )
            correct_status_predictions += predicted_status == actual_status
            for label, metrics in class_counts.items():
                if predicted_status == label and actual_status == label:
                    metrics["true_positive"] += 1
                elif predicted_status == label:
                    metrics["false_positive"] += 1
                elif actual_status == label:
                    metrics["false_negative"] += 1

            sample_count += 1
            station_sample_count += 1
            last_evaluated_at = current_at

        stations_with_samples += station_sample_count > 0

    if sample_count == 0:
        status = "insufficient_history"
        message = (
            "No complete prior/current/one-hour-later station observations "
            "are available for backtesting."
        )
        metrics = None
    else:
        status = (
            "reviewable"
            if history_span >= MINIMUM_REVIEW_HISTORY
            and sample_count >= MINIMUM_REVIEW_SAMPLES
            else "preliminary"
        )
        message = (
            "Preliminary trend-baseline metrics; collect at least seven "
            "days of history and 100 evaluation samples for review."
            if status == "preliminary"
            else "Backtest metrics are ready for review; they do not certify "
            "future performance."
        )
        trend_mae = trend_absolute_error / sample_count
        persistence_mae = persistence_absolute_error / sample_count
        metrics = {
            "trend_mae_bikes": round(trend_mae, 3),
            "persistence_mae_bikes": round(persistence_mae, 3),
            "trend_mae_improvement_percent": (
                round(
                    (persistence_mae - trend_mae)
                    / persistence_mae
                    * 100,
                    2,
                )
                if persistence_mae
                else None
            ),
            "status_accuracy": round(
                correct_status_predictions / sample_count,
                4,
            ),
            "shortage": _class_metrics(class_counts, "shortage"),
            "surplus": _class_metrics(class_counts, "surplus"),
        }

    return {
        "status": status,
        "message": message,
        "method": "recent_net_inventory_trend",
        "evaluation_window_days": int(
            EVALUATION_WINDOW.total_seconds() / 86400
        ),
        "history_span_hours": round(
            history_span.total_seconds() / 3600,
            2,
        ),
        "evaluation_start": evaluation_start.isoformat(),
        "evaluation_end": evaluation_end.isoformat(),
        "sample_count": sample_count,
        "station_count": stations_with_samples,
        "metrics": metrics,
        "generated_at": generated_at.isoformat(),
    }


def get_station_forecast_quality(
    db: Session,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    generated_at = _as_utc(generated_at or datetime.now(timezone.utc))
    observation_model = StationInventoryObservation

    earliest, latest = db.query(
        func.min(observation_model.recorded_at),
        func.max(observation_model.recorded_at),
    ).filter(
        observation_model.recorded_at <= generated_at,
    ).one()
    if earliest is None or latest is None:
        return evaluate_station_forecast_history(
            observations=[],
            evaluation_start=generated_at - EVALUATION_WINDOW,
            evaluation_end=generated_at - FORECAST_HORIZON,
            generated_at=generated_at,
            history_span=timedelta(0),
        )

    earliest = _as_utc(earliest)
    latest = _as_utc(latest)
    history_span = latest - earliest
    evaluation_start = generated_at - EVALUATION_WINDOW
    evaluation_end = generated_at - FORECAST_HORIZON
    query_start = (
        evaluation_start - FORECAST_HORIZON - REFERENCE_TOLERANCE
    )
    observations = (
        db.query(observation_model)
        .filter(
            observation_model.recorded_at >= query_start,
            observation_model.recorded_at <= generated_at,
        )
        .order_by(
            observation_model.station_id,
            observation_model.recorded_at,
            observation_model.id,
        )
        .yield_per(5000)
    )

    return evaluate_station_forecast_history(
        observations=observations,
        evaluation_start=evaluation_start,
        evaluation_end=evaluation_end,
        generated_at=generated_at,
        history_span=history_span,
    )
