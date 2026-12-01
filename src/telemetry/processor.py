"""Processes, validates, and enriches drone telemetry records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from config.settings import Settings, get_settings
from src.database.models import TelemetryRecord
from src.database.repository import SecurityRepository
from src.vision.schemas import TelemetrySchema


@dataclass(frozen=True)
class TelemetryContext:
    """Enriched telemetry context derived from raw drone sensor readings."""

    record_id: int
    session_id: str
    frame_id: Optional[str]
    timestamp: datetime
    location: str
    altitude_m: float
    altitude_status: str  # NORMAL | BELOW_MIN | ABOVE_MAX
    is_night_hours: bool
    is_restricted_zone: bool
    is_high_priority_location: bool


class TelemetryProcessor:
    """Validates telemetry inputs, enriches operational context, and persists to DB."""

    def __init__(
        self,
        repository: SecurityRepository,
        settings: Optional[Settings] = None,
    ) -> None:
        self.repository = repository
        self.settings = settings or get_settings()

    def evaluate_context(self, telemetry: TelemetrySchema, record_id: int = 0) -> TelemetryContext:
        """Compute altitude health, night-hour status, and zone classification."""
        hour = telemetry.timestamp.hour
        start_h = self.settings.night_start_hour
        end_h = self.settings.night_end_hour
        if start_h > end_h:
            is_night = hour >= start_h or hour <= end_h
        else:
            is_night = start_h <= hour <= end_h

        alt = telemetry.altitude_m
        if alt < self.settings.min_altitude_meters:
            alt_status = "BELOW_MIN"
        elif alt > self.settings.max_altitude_meters:
            alt_status = "ABOVE_MAX"
        else:
            alt_status = "NORMAL"

        loc_lower = telemetry.location.strip().lower()
        is_restricted = any(
            zone.lower() in loc_lower for zone in self.settings.restricted_zones
        )
        is_high_priority = any(
            hp.lower() in loc_lower for hp in self.settings.high_priority_locations
        )

        return TelemetryContext(
            record_id=record_id,
            session_id=telemetry.session_id,
            frame_id=telemetry.frame_id,
            timestamp=telemetry.timestamp,
            location=telemetry.location,
            altitude_m=alt,
            altitude_status=alt_status,
            is_night_hours=is_night,
            is_restricted_zone=is_restricted,
            is_high_priority_location=is_high_priority,
        )

    def process_and_store(self, raw_payload: dict | TelemetrySchema) -> tuple[TelemetryRecord, TelemetryContext]:
        """Validate telemetry payload, save to database, and return enriched context."""
        validated = (
            raw_payload
            if isinstance(raw_payload, TelemetrySchema)
            else TelemetrySchema.model_validate(raw_payload)
        )
        record = self.repository.save_telemetry(validated)
        ctx = self.evaluate_context(validated, record_id=record.id)
        return record, ctx
