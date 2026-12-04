from __future__ import annotations

import logging
from datetime import datetime, timezone
from threading import Event
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.station_inventory_observations import (
    StationInventoryObservation,
)
from app.services.gbfs_service import gbfs_service


COLLECTION_INTERVAL_SECONDS = 300
logger = logging.getLogger(__name__)


def _is_integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def collect_station_observations(
    fetch_snapshot: Callable[[], dict[str, Any]] | None = None,
    session_factory: Callable[[], Session] | None = None,
    recorded_at: datetime | None = None,
) -> int:
    """Fetch and persist one fresh GBFS station inventory snapshot."""
    snapshot = (fetch_snapshot or gbfs_service.fetch_latest)()
    if (
        not isinstance(snapshot, dict)
        or snapshot.get("fetch_status") != "ok"
        or snapshot.get("stale") is not False
    ):
        logger.warning("Skipping station history collection: GBFS data is stale or unavailable.")
        return 0

    stations = snapshot.get("stations")
    if not isinstance(stations, list):
        logger.warning("Skipping station history collection: GBFS returned no station list.")
        return 0

    collected_at = recorded_at or datetime.now(timezone.utc)
    observations = []
    skipped_count = 0

    for station in stations:
        if not isinstance(station, dict):
            skipped_count += 1
            continue

        station_id = station.get("station_id")
        capacity = station.get("capacity")
        available_bikes = station.get("available_bikes")
        available_docks = station.get("available_docks")

        if (
            not isinstance(station_id, str)
            or not station_id
            or not _is_integer(capacity)
            or capacity <= 0
            or not _is_integer(available_bikes)
            or not 0 <= available_bikes <= capacity
            or (
                available_docks is not None
                and (
                    not _is_integer(available_docks)
                    or available_docks < 0
                )
            )
        ):
            skipped_count += 1
            continue

        source_timestamp = station.get("source_timestamp")
        observations.append(
            StationInventoryObservation(
                station_id=station_id,
                station_name=str(
                    station.get("station_name") or f"Station {station_id}"
                ),
                capacity=capacity,
                available_bikes=available_bikes,
                available_docks=available_docks,
                station_status=str(station.get("station_status") or "unknown"),
                source_timestamp=(
                    source_timestamp
                    if _is_integer(source_timestamp)
                    else None
                ),
                recorded_at=collected_at,
            )
        )

    if skipped_count:
        logger.warning(
            "Skipped %s invalid station records while collecting GBFS history.",
            skipped_count,
        )
    if not observations:
        logger.warning("No valid station records were available to persist.")
        return 0

    db = (session_factory or SessionLocal)()
    try:
        db.add_all(observations)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    logger.info("Persisted %s station inventory observations.", len(observations))
    return len(observations)


def run_station_snapshot_collector(stop_event: Event) -> None:
    """Collect immediately, then repeat until the application shuts down."""
    while not stop_event.is_set():
        try:
            collect_station_observations()
        except Exception:
            logger.exception("Station inventory collection failed.")

        if stop_event.wait(COLLECTION_INTERVAL_SECONDS):
            break
