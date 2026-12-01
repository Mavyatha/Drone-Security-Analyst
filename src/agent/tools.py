"""LangChain @tool definitions exposing indexed frames, events, alerts, telemetry, and summaries."""

from __future__ import annotations

import json
from datetime import datetime
from typing import List, Optional

from langchain_core.tools import BaseTool, tool

from src.database.repository import SecurityRepository
from src.indexing.service import FrameIndexingService
from src.summarization.summarizer import SessionSummarizer


def _parse_iso_dt(value: Optional[str]) -> Optional[datetime]:
    if not value or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip())
    except ValueError:
        return None


def build_analyst_tools(
    repository: SecurityRepository,
    indexer: FrameIndexingService,
    summarizer: SessionSummarizer,
    default_session_id: Optional[str] = None,
) -> List[BaseTool]:
    """Build LangChain tools bound to the active repository, indexer, and summarizer."""

    @tool
    def search_frames(
        query: Optional[str] = None,
        object_type: Optional[str] = None,
        color: Optional[str] = None,
        location: Optional[str] = None,
        start_time_iso: Optional[str] = None,
        end_time_iso: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Search indexed drone frames by keyword, object type (e.g. truck, person, vehicle), color (e.g. blue), location, or ISO timestamp range."""
        sid = session_id or default_session_id
        results = indexer.search_frames(
            query=query,
            object_type=object_type,
            color=color,
            location=location,
            session_id=sid,
            start_time=_parse_iso_dt(start_time_iso),
            end_time=_parse_iso_dt(end_time_iso),
            limit=25,
        )
        if not results:
            return json.dumps({"found": False, "count": 0, "frames": []})
        return json.dumps({"found": True, "count": len(results), "frames": results}, default=str)

    @tool
    def search_events(
        event_type: Optional[str] = None,
        location: Optional[str] = None,
        severity: Optional[str] = None,
        keyword: Optional[str] = None,
        start_time_iso: Optional[str] = None,
        end_time_iso: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Search logged security and activity events by type, location, severity, keyword, or ISO timestamp range."""
        sid = session_id or default_session_id
        events = repository.search_events(
            session_id=sid,
            event_type=event_type,
            location=location,
            severity=severity,
            keyword=keyword,
            start_time=_parse_iso_dt(start_time_iso),
            end_time=_parse_iso_dt(end_time_iso),
            limit=30,
        )
        if not events:
            return json.dumps({"found": False, "count": 0, "events": []})
        payload = [
            {
                "event_id": ev.event_id,
                "frame_id": ev.frame_id,
                "timestamp": ev.timestamp.isoformat(),
                "event_type": ev.event_type,
                "location": ev.location,
                "severity": ev.severity,
                "description": ev.description,
            }
            for ev in events
        ]
        return json.dumps({"found": True, "count": len(payload), "events": payload})

    @tool
    def search_alerts(
        status: Optional[str] = None,
        severity: Optional[str] = None,
        location: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Search security alerts by status (Open, Acknowledged, Resolved), severity (Low, Medium, High, Critical), or location."""
        sid = session_id or default_session_id
        alerts = repository.search_alerts(
            session_id=sid,
            status=status,
            severity=severity,
            location=location,
            limit=30,
        )
        if not alerts:
            return json.dumps({"found": False, "count": 0, "alerts": []})
        payload = [
            {
                "alert_id": al.alert_id,
                "frame_id": al.frame_id,
                "event_type": al.event_type,
                "severity": al.severity,
                "status": al.status,
                "timestamp": al.timestamp.isoformat(),
                "location": al.location,
                "triggered_rule": al.triggered_rule,
                "description": al.description,
            }
            for al in alerts
        ]
        return json.dumps({"found": True, "count": len(payload), "alerts": payload})

    @tool
    def retrieve_telemetry(
        location: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Retrieve drone telemetry records (GPS coordinates, altitude, drone status, camera position, timestamps)."""
        sid = session_id or default_session_id
        records = repository.list_telemetry(session_id=sid, location=location, limit=30)
        if not records:
            return json.dumps({"found": False, "count": 0, "telemetry": []})
        payload = [
            {
                "frame_id": rec.frame_id,
                "timestamp": rec.timestamp.isoformat(),
                "location": rec.location,
                "altitude_m": rec.altitude_m,
                "drone_lat": rec.drone_lat,
                "drone_lon": rec.drone_lon,
                "drone_status": rec.drone_status,
                "camera_position": rec.camera_position,
            }
            for rec in records
        ]
        return json.dumps({"found": True, "count": len(payload), "telemetry": payload})

    @tool
    def count_object_sightings(
        object_query: Optional[str] = None,
        color: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Count how many frames an object (e.g. truck, Ford F150, person) with optional color appeared in, returning exact timestamps and locations."""
        sid = session_id or default_session_id
        result = repository.count_object_sightings(
            object_query=object_query,
            color=color,
            session_id=sid,
        )
        result["found"] = result["distinct_frame_sightings"] > 0
        return json.dumps(result)

    @tool
    def summarize_session(session_id: Optional[str] = None) -> str:
        """Generate a factual one-sentence summary and breakdown of the monitoring session from database records."""
        sid = session_id or default_session_id
        breakdown = summarizer.get_detailed_breakdown(session_id=sid)
        return json.dumps(breakdown)

    return [
        search_frames,
        search_events,
        search_alerts,
        retrieve_telemetry,
        count_object_sightings,
        summarize_session,
    ]
