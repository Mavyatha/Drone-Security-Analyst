"""Tests for event detection rules, repeated sightings, negative cases, and alert lifecycle."""

from __future__ import annotations

from datetime import datetime

from src.simulator.generator import SimulatedPatrolItem


def test_truck_logged_and_repeated_sighting_triggers_alert(pipeline):
    items = [
        SimulatedPatrolItem(
            frame_id="frame_001",
            timestamp=datetime(2026, 12, 1, 12, 0, 0),
            location="Main Gate",
            camera_position="North-Gate",
            drone_lat=37.422,
            drone_lon=-122.084,
            altitude_m=25.0,
            drone_status="PATROLLING",
            description="Frame 1: Blue Ford F150 near the main gate.",
        ),
        SimulatedPatrolItem(
            frame_id="frame_002",
            timestamp=datetime(2026, 12, 1, 16, 45, 0),
            location="Main Gate",
            camera_position="North-Gate",
            drone_lat=37.422,
            drone_lon=-122.084,
            altitude_m=25.0,
            drone_status="PATROLLING",
            description="Frame 2: Blue Ford F150 entering the property again.",
        ),
    ]
    res = pipeline.run_simulated_session(custom_items=items, session_name="Repeated Truck Test")
    events = pipeline.repository.search_events(session_id=res.session_id)
    alerts = pipeline.repository.search_alerts(session_id=res.session_id)

    assert any(e.event_type in {"VEHICLE_DETECTED", "VEHICLE_ENTERING"} for e in events)
    assert any(a.event_type == "REPEATED_VEHICLE_SIGHTING" for a in alerts)

    sightings = pipeline.repository.count_object_sightings(
        object_query="truck", color="blue", session_id=res.session_id
    )
    assert sightings["distinct_frame_sightings"] == 2


def test_person_near_gate_at_midnight_triggers_alert(pipeline):
    items = [
        SimulatedPatrolItem(
            frame_id="frame_001",
            timestamp=datetime(2026, 12, 2, 0, 1, 0),
            location="Main Gate",
            camera_position="North-Gate-NightIR",
            drone_lat=37.422,
            drone_lon=-122.084,
            altitude_m=20.0,
            drone_status="ALERT_HOVER",
            description="Person standing near the gate at midnight, loitering.",
        )
    ]
    res = pipeline.run_simulated_session(custom_items=items, session_name="Midnight Gate Test")
    alerts = pipeline.repository.search_alerts(session_id=res.session_id)
    assert len(alerts) == 1
    assert alerts[0].severity == "Critical"
    assert alerts[0].event_type == "PERSON_LOITERING"


def test_person_in_normal_daytime_area_does_not_trigger_alert(pipeline):
    """Negative test: routine daytime person in Courtyard must NOT raise restricted-zone or any alert."""
    items = [
        SimulatedPatrolItem(
            frame_id="frame_001",
            timestamp=datetime(2026, 12, 1, 10, 30, 0),
            location="Courtyard",
            camera_position="Central-360",
            drone_lat=37.422,
            drone_lon=-122.084,
            altitude_m=28.0,
            drone_status="PATROLLING",
            description="Delivery worker walking across the courtyard.",
        )
    ]
    res = pipeline.run_simulated_session(custom_items=items, session_name="Normal Baseline Test")
    events = pipeline.repository.search_events(session_id=res.session_id)
    alerts = pipeline.repository.search_alerts(session_id=res.session_id)

    assert len(events) == 1
    assert events[0].event_type == "PERSON_DETECTED_NORMAL"
    assert len(alerts) == 0


def test_restricted_zone_and_altitude_alert_lifecycle(pipeline):
    items = [
        SimulatedPatrolItem(
            frame_id="frame_001",
            timestamp=datetime(2026, 12, 1, 14, 0, 0),
            location="Restricted Zone",
            camera_position="South-Perimeter",
            drone_lat=37.421,
            drone_lon=-122.084,
            altitude_m=2.0,  # below min 5m
            drone_status="INVESTIGATING",
            description="A person walking through a restricted zone.",
        )
    ]
    res = pipeline.run_simulated_session(custom_items=items, session_name="Alert Lifecycle Test")
    alerts = pipeline.repository.search_alerts(session_id=res.session_id)
    types = {a.event_type for a in alerts}
    assert "RESTRICTED_ZONE_INTRUSION" in types
    assert "ALTITUDE_OUT_OF_RANGE" in types

    target_alert = alerts[0]
    assert target_alert.status == "Open"
    acked = pipeline.alert_engine.acknowledge_alert(target_alert.alert_id, notes="Dispatching guard")
    assert acked is not None and acked.status == "Acknowledged"
    resolved = pipeline.alert_engine.resolve_alert(target_alert.alert_id, notes="Area cleared")
    assert resolved is not None and resolved.status == "Resolved"
