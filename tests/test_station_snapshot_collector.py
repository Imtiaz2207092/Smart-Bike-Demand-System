from datetime import datetime, timezone

from app.services.station_snapshot_collector import (
    collect_station_observations,
)


class FakeSession:
    def __init__(self):
        self.observations = []
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def add_all(self, observations):
        self.observations.extend(observations)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


def test_collect_persists_fresh_valid_station_observations():
    session = FakeSession()
    timestamp = datetime(2026, 12, 5, tzinfo=timezone.utc)
    snapshot = {
        "fetch_status": "ok",
        "stale": False,
        "stations": [
            {
                "station_id": "station-1",
                "station_name": "Test Station",
                "capacity": 20,
                "available_bikes": 8,
                "available_docks": 12,
                "station_status": "operational",
                "source_timestamp": 1796432400,
            },
            {
                "station_id": "station-2",
                "capacity": 10,
                "available_bikes": 11,
            },
        ],
    }

    count = collect_station_observations(
        fetch_snapshot=lambda: snapshot,
        session_factory=lambda: session,
        recorded_at=timestamp,
    )

    assert count == 1
    assert session.committed is True
    assert session.closed is True
    observation = session.observations[0]
    assert observation.station_id == "station-1"
    assert observation.available_bikes == 8
    assert observation.recorded_at == timestamp


def test_collect_skips_stale_snapshots_without_opening_database():
    session_factory_called = False

    def session_factory():
        nonlocal session_factory_called
        session_factory_called = True
        return FakeSession()

    count = collect_station_observations(
        fetch_snapshot=lambda: {
            "fetch_status": "error",
            "stale": True,
            "stations": [{"station_id": "station-1"}],
        },
        session_factory=session_factory,
    )

    assert count == 0
    assert session_factory_called is False
