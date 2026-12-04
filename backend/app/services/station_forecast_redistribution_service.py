from __future__ import annotations

from math import isfinite
from typing import Any

from app.services.forecast_redistribution_service import (
    DONOR_THRESHOLD_PERCENTAGE,
    RECIPIENT_THRESHOLD_PERCENTAGE,
)
from app.services.redistribution_service import (
    TARGET_BIKE_PERCENTAGE,
    calculate_distance_km,
)
from app.services.station_status_service import classify_station_status


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(value)
    )


def recommend_station_forecast_redistribution(
    forecasts: list[dict[str, Any]],
    live_stations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Suggest distance-aware transfers from projected station inventories."""
    live_by_id = {
        station.get("station_id"): station
        for station in live_stations
        if isinstance(station, dict) and station.get("station_id") is not None
    }

    donors = []
    recipients = []
    skipped_stations = []
    projected_shortage_count = 0
    projected_surplus_count = 0
    eligible_station_count = 0
    forecastable_station_count = sum(
        forecast.get("forecast_status") == "forecasted"
        for forecast in forecasts
    )

    for forecast in forecasts:
        station_id = forecast.get("station_id")
        if forecast.get("forecast_status") != "forecasted":
            skipped_stations.append({
                "station_id": station_id,
                "reason": forecast.get("forecast_status") or "no_forecast",
            })
            continue

        live_station = live_by_id.get(station_id)
        if live_station is None:
            skipped_stations.append({
                "station_id": station_id,
                "reason": "missing_live_station",
            })
            continue
        if live_station.get("station_status") != "operational":
            skipped_stations.append({
                "station_id": station_id,
                "reason": "not_operational",
            })
            continue

        capacity = forecast.get("capacity")
        projected_bikes = forecast.get("projected_available_bikes")
        live_capacity = live_station.get("capacity")
        latitude = live_station.get("latitude")
        longitude = live_station.get("longitude")
        valid_numbers = (
            _is_number(capacity)
            and capacity > 0
            and _is_number(projected_bikes)
            and 0 <= projected_bikes <= capacity
            and _is_number(live_capacity)
            and live_capacity == capacity
            and _is_number(latitude)
            and -90 <= latitude <= 90
            and _is_number(longitude)
            and -180 <= longitude <= 180
        )
        if not valid_numbers:
            skipped_stations.append({
                "station_id": station_id,
                "reason": "invalid_or_changed_station_data",
            })
            continue

        projected_status = classify_station_status(
            projected_bikes,
            capacity,
        )
        if forecast.get("projected_status") != projected_status:
            skipped_stations.append({
                "station_id": station_id,
                "reason": "inconsistent_forecast_status",
            })
            continue

        eligible_station_count += 1
        if projected_status == "shortage":
            projected_shortage_count += 1
        elif projected_status == "surplus":
            projected_surplus_count += 1

        target_bikes = round(
            capacity * TARGET_BIKE_PERCENTAGE / 100
        )
        normalized = {
            "station_id": station_id,
            "station_name": live_station.get("station_name")
            or forecast.get("station_name")
            or f"Station {station_id}",
            "latitude": latitude,
            "longitude": longitude,
            "projected_bikes": int(projected_bikes),
            "target_bikes": target_bikes,
        }

        if (
            projected_status == "surplus"
            and projected_bikes / capacity * 100
            >= DONOR_THRESHOLD_PERCENTAGE
        ):
            transferable = max(
                0,
                int(projected_bikes) - target_bikes,
            )
            if transferable:
                donors.append({
                    **normalized,
                    "remaining": transferable,
                })
        elif (
            projected_status == "shortage"
            and projected_bikes / capacity * 100
            <= RECIPIENT_THRESHOLD_PERCENTAGE
        ):
            needed = min(
                max(0, target_bikes - int(projected_bikes)),
                int(capacity - projected_bikes),
            )
            if needed:
                recipients.append({
                    **normalized,
                    "remaining": needed,
                })

    recommendations = []
    while donors and recipients:
        candidates = [
            (
                calculate_distance_km(
                    donor["latitude"],
                    donor["longitude"],
                    recipient["latitude"],
                    recipient["longitude"],
                ),
                donor,
                recipient,
            )
            for donor in donors
            for recipient in recipients
        ]
        distance, donor, recipient = min(
            candidates,
            key=lambda candidate: candidate[0],
        )
        quantity = min(
            donor["remaining"],
            recipient["remaining"],
        )
        recommendations.append({
            "from_station_id": donor["station_id"],
            "from_station_name": donor["station_name"],
            "from_projected_bikes": donor["projected_bikes"],
            "to_station_id": recipient["station_id"],
            "to_station_name": recipient["station_name"],
            "to_projected_bikes": recipient["projected_bikes"],
            "bikes_to_transfer": quantity,
            "distance_km": round(distance, 2),
        })

        donor["remaining"] -= quantity
        recipient["remaining"] -= quantity
        if donor["remaining"] == 0:
            donors.remove(donor)
        if recipient["remaining"] == 0:
            recipients.remove(recipient)

    return {
        "target_bike_percentage": TARGET_BIKE_PERCENTAGE,
        "thresholds": {
            "donor_at_or_above_percentage":
                DONOR_THRESHOLD_PERCENTAGE,
            "recipient_at_or_below_percentage":
                RECIPIENT_THRESHOLD_PERCENTAGE,
        },
        "forecastable_station_count": forecastable_station_count,
        "eligible_station_count": eligible_station_count,
        "projected_shortage_station_count": projected_shortage_count,
        "projected_surplus_station_count": projected_surplus_count,
        "recommendations": recommendations,
        "total_bikes_to_transfer": sum(
            item["bikes_to_transfer"]
            for item in recommendations
        ),
        "unmatched_surplus_stations": [
            {
                "station_id": donor["station_id"],
                "station_name": donor["station_name"],
                "remaining_bikes": donor["remaining"],
            }
            for donor in donors
        ],
        "unmatched_shortage_stations": [
            {
                "station_id": recipient["station_id"],
                "station_name": recipient["station_name"],
                "remaining_bikes_needed": recipient["remaining"],
            }
            for recipient in recipients
        ],
        "skipped_stations": skipped_stations,
    }
