"""Unit tests for simulated drone telemetry, sample frames, and telemetry processor."""

from __future__ import annotations

from datetime import datetime

import pytest
from pydantic import ValidationError

from src.database.repository import SecurityRepository
from src.simulator.generator import DroneDataSimulator
from src.telemetry.processor import TelemetryProcessor
from src.vision.schemas import TelemetrySchema


def test_load_default_simulated_frames():
    sim = DroneDataSimulator()
    items = sim.load_default_sample_frames()
    assert len(items) == 8
    assert all(item.is_simulated for item in items)
    assert items[0].frame_id == "frame_001"
    assert "Blue Ford F150" in items[0].description


def test_telemetry_enrichment_night_and_altitude(db_manager, test_settings):
    repo = SecurityRepository(db_manager)
    repo.create_session(name="Telemetry Test", session_id="sess_tel_1")
    processor = TelemetryProcessor(repo, test_settings)

    payload = TelemetrySchema(
        session_id="sess_tel_1",
        frame_id="frame_001",
        timestamp=datetime(2026, 12, 2, 0, 1, 0),
        drone_lat=37.422,
        drone_lon=-122.084,
        altitude_m=150.0,  # exceeds default max 120m
        drone_status="ALERT_HOVER",
        location="Restricted Zone",
        camera_position="South-IR",
    )
    record, ctx = processor.process_and_store(payload)
    assert record.id > 0
    assert ctx.is_night_hours is True
    assert ctx.is_restricted_zone is True
    assert ctx.altitude_status == "ABOVE_MAX"


def test_invalid_telemetry_rejected():
    with pytest.raises(ValidationError):
        TelemetrySchema(
            session_id="sess_bad",
            timestamp=datetime(2026, 12, 1, 12, 0, 0),
            drone_lat=199.0,  # invalid latitude
            drone_lon=-122.0,
            altitude_m=20.0,
            location="Main Gate",
        )
