from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.routes.forecasts import ForecastRequest


FORECAST_TIME_ZONE = ZoneInfo("Asia/Dhaka")


def future_datetime():
    return (
        datetime.now(FORECAST_TIME_ZONE) + timedelta(days=1)
    ).replace(
        second=0,
        microsecond=0,
        tzinfo=None,
    ).isoformat(timespec="minutes")


def forecast_payload(**overrides):
    return {
        "datetime": future_datetime(),
        "season": 4,
        "holiday": 0,
        "workingday": 1,
        "weather": 1,
        "temp": 20.5,
        "atemp": 24.24,
        "humidity": 60,
        "windspeed": 13,
        **overrides,
    }


def test_forecast_request_accepts_training_data_scale_values():
    request = ForecastRequest.model_validate(forecast_payload())

    assert request.temp == 20.5
    assert request.atemp == 24.24
    assert request.windspeed == 13


def test_forecast_request_accepts_training_data_upper_bounds():
    request = ForecastRequest.model_validate(
        forecast_payload(temp=56, atemp=60, windspeed=60)
    )

    assert request.temp == 56
    assert request.atemp == 60
    assert request.windspeed == 60


@pytest.mark.parametrize(
    ("field", "value"),
    [("temp", 56.1), ("atemp", 60.1), ("windspeed", 60.01)],
)
def test_forecast_request_rejects_values_above_dataset_scale(field, value):
    with pytest.raises(ValidationError):
        ForecastRequest.model_validate(forecast_payload(**{field: value}))


def test_forecast_request_rejects_past_datetime():
    past_datetime = (
        datetime.now(FORECAST_TIME_ZONE) - timedelta(days=1)
    ).replace(second=0, microsecond=0).isoformat(timespec="minutes")

    with pytest.raises(ValidationError, match="must be now or in the future"):
        ForecastRequest.model_validate(
            forecast_payload(datetime=past_datetime)
        )


def test_forecast_request_accepts_naive_datetime_as_dhaka_local_time():
    request = ForecastRequest.model_validate(forecast_payload())

    assert request.datetime.utcoffset() == timedelta(hours=6)
