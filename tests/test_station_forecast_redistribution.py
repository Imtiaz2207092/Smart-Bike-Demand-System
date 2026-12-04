import pytest
from fastapi import HTTPException

from app.routes import redistribution as redistribution_routes
from app.services.station_forecast_redistribution_service import (
    recommend_station_forecast_redistribution,
)


def forecast(station_id, bikes, capacity, status="forecasted"):
    projected_status = (
        "surplus"
        if bikes / capacity >= 0.8
        else "shortage"
        if bikes / capacity <= 0.2
        else "balanced"
    )
    return {
        "station_id": station_id,
        "station_name": f"Forecast {station_id}",
        "capacity": capacity,
        "projected_available_bikes": bikes,
        "projected_status": projected_status,
        "forecast_status": status,
    }


def live_station(station_id, capacity, latitude, longitude, status="operational"):
    return {
        "station_id": station_id,
        "station_name": f"Live {station_id}",
        "capacity": capacity,
        "latitude": latitude,
        "longitude": longitude,
        "station_status": status,
    }


def test_recommends_nearby_transfer_from_projected_surplus_to_shortage():
    result = recommend_station_forecast_redistribution(
        forecasts=[
            forecast("donor", 45, 50),
            forecast("recipient", 5, 40),
        ],
        live_stations=[
            live_station("donor", 50, 38.90, -77.00),
            live_station("recipient", 40, 38.91, -77.00),
        ],
    )

    assert result["forecastable_station_count"] == 2
    assert result["eligible_station_count"] == 2
    assert result["projected_surplus_station_count"] == 1
    assert result["projected_shortage_station_count"] == 1
    assert result["total_bikes_to_transfer"] == 15
    assert result["recommendations"][0]["from_station_id"] == "donor"
    assert result["recommendations"][0]["to_station_id"] == "recipient"
    assert result["recommendations"][0]["bikes_to_transfer"] == 15
    assert result["recommendations"][0]["from_station_name"] == "Live donor"


def test_pairs_nearest_recipient_first():
    result = recommend_station_forecast_redistribution(
        forecasts=[
            forecast("donor", 45, 50),
            forecast("near", 5, 40),
            forecast("far", 4, 40),
        ],
        live_stations=[
            live_station("donor", 50, 38.90, -77.00),
            live_station("near", 40, 38.91, -77.00),
            live_station("far", 40, 39.10, -77.00),
        ],
    )

    assert result["recommendations"][0]["to_station_id"] == "near"
    assert result["recommendations"][0]["bikes_to_transfer"] == 15
    assert result["unmatched_shortage_stations"][0]["station_id"] == "far"


def test_skips_unforecastable_nonoperational_and_mismatched_stations():
    result = recommend_station_forecast_redistribution(
        forecasts=[
            forecast("no-history", 5, 40, status="insufficient_history"),
            forecast("closed", 45, 50),
            forecast("changed-capacity", 5, 40),
        ],
        live_stations=[
            live_station("closed", 50, 38.90, -77.00, status="not_renting"),
            live_station("changed-capacity", 50, 38.91, -77.00),
        ],
    )

    assert result["forecastable_station_count"] == 2
    assert result["eligible_station_count"] == 0
    assert result["recommendations"] == []
    assert {item["reason"] for item in result["skipped_stations"]} == {
        "insufficient_history",
        "not_operational",
        "invalid_or_changed_station_data",
    }


def test_forecast_redistribution_endpoint_returns_plan_metadata(monkeypatch):
    forecast_data = {
        "status": "success",
        "method": "recent_net_inventory_trend",
        "horizon_minutes": 60,
        "generated_at": "2026-12-05T12:00:00+00:00",
        "forecast_for": "2026-12-05T13:00:00+00:00",
        "forecastable_station_count": 2,
        "stations": [
            forecast("donor", 45, 50),
            forecast("recipient", 5, 40),
        ],
    }
    monkeypatch.setattr(
        redistribution_routes,
        "get_station_inventory_forecast",
        lambda db: forecast_data,
    )
    monkeypatch.setattr(
        redistribution_routes.gbfs_service,
        "fetch_latest",
        lambda: {
            "fetch_status": "ok",
            "stale": False,
            "source": "capital_bikeshare_gbfs",
            "stations": [
                live_station("donor", 50, 38.90, -77.00),
                live_station("recipient", 40, 38.91, -77.00),
            ],
        },
    )

    result = redistribution_routes.get_station_forecast_redistribution(db=None)

    assert result["status"] == "success"
    assert result["forecast"]["forecast_for"] == "2026-12-05T13:00:00+00:00"
    assert result["total_bikes_to_transfer"] == 15
    assert result["recommendations"][0]["to_station_id"] == "recipient"


def test_forecast_redistribution_endpoint_rejects_stale_location_feed(
    monkeypatch,
):
    monkeypatch.setattr(
        redistribution_routes,
        "get_station_inventory_forecast",
        lambda db: {
            "status": "success",
            "method": "recent_net_inventory_trend",
            "horizon_minutes": 60,
            "generated_at": "2026-12-05T12:00:00+00:00",
            "forecast_for": "2026-12-05T13:00:00+00:00",
            "forecastable_station_count": 1,
            "stations": [forecast("donor", 45, 50)],
        },
    )
    monkeypatch.setattr(
        redistribution_routes.gbfs_service,
        "fetch_latest",
        lambda: {
            "fetch_status": "error",
            "stale": True,
            "stations": [],
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        redistribution_routes.get_station_forecast_redistribution(db=None)

    assert exc_info.value.status_code == 503
