from sqlalchemy import Column, DateTime, Index, Integer, String
from sqlalchemy.sql import func

from app.database import Base


class StationInventoryObservation(Base):
    __tablename__ = "station_inventory_observations"
    __table_args__ = (
        Index(
            "ix_station_inventory_station_recorded",
            "station_id",
            "recorded_at",
        ),
        Index(
            "ix_station_inventory_recorded_at",
            "recorded_at",
        ),
    )

    id = Column(Integer, primary_key=True)
    station_id = Column(String, nullable=False)
    station_name = Column(String, nullable=False)
    capacity = Column(Integer, nullable=False)
    available_bikes = Column(Integer, nullable=False)
    available_docks = Column(Integer, nullable=True)
    station_status = Column(String, nullable=False)
    source_timestamp = Column(Integer, nullable=True)
    recorded_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
