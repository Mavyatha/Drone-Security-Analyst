"""Tests for SQLite FTS5 frame-by-frame indexing and multi-filter search queries."""

from __future__ import annotations

from datetime import datetime


def test_frame_indexing_and_assignment_queries(pipeline):
    res = pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
    sid = res.session_id

    # 1. Show all truck events / frames
    truck_frames = pipeline.indexer.search_frames(object_type="truck", session_id=sid)
    assert len(truck_frames) == 3
    assert all("F150" in f["description"] for f in truck_frames)

    # 2. Find all frames containing people
    people_frames = pipeline.indexer.search_frames(object_type="people", session_id=sid)
    assert len(people_frames) == 4

    # 3. Show events/frames near the main gate between 12:00 and 14:00
    gate_window = pipeline.indexer.search_frames(
        location="Main Gate",
        start_time=datetime(2026, 12, 1, 12, 0, 0),
        end_time=datetime(2026, 12, 1, 14, 0, 0),
        session_id=sid,
    )
    assert len(gate_window) == 1
    assert gate_window[0]["frame_id"] == "frame_001"

    # 4. Find all sightings of the blue truck via FTS5 + color filter
    blue_trucks = pipeline.indexer.search_frames(
        query="Ford F150",
        color="blue",
        session_id=sid,
    )
    assert len(blue_trucks) == 3

    # 5. Filter by event type
    loiter_frames = pipeline.indexer.search_frames(
        event_type="PERSON_LOITERING",
        session_id=sid,
    )
    assert len(loiter_frames) >= 1


def test_empty_search_results_handled_cleanly(pipeline):
    res = pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
    empty = pipeline.indexer.search_frames(
        query="yellow helicopter",
        session_id=res.session_id,
    )
    assert empty == []
