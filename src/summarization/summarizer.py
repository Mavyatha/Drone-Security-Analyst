"""Generates grounded one-sentence monitoring session summaries from stored database records."""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Optional

from src.database.repository import SecurityRepository


class SessionSummarizer:
    """Produces factual 1-sentence summaries strictly from stored frames, objects, and alerts."""

    def __init__(self, repository: SecurityRepository) -> None:
        self.repository = repository

    def generate_one_sentence_summary(
        self,
        session_id: Optional[str] = None,
        persist: bool = True,
    ) -> str:
        """Build a concise 1-sentence summary using actual database counts and alerts."""
        frames = self.repository.list_frames(session_id=session_id, limit=1000)
        if not frames:
            return "No frames or security events have been recorded in this monitoring session yet."

        objects = self.repository.list_detected_objects(session_id=session_id, limit=2000)
        alerts = self.repository.search_alerts(session_id=session_id, limit=500)

        # Count distinct frame sightings per object category
        vehicle_frames = {
            obj.frame_db_id
            for obj in objects
            if obj.object_type in {"vehicle", "truck", "car"}
        }
        person_frames = {
            obj.frame_db_id
            for obj in objects
            if obj.object_type == "person"
        }

        veh_count = len(vehicle_frames)
        person_count = len(person_frames)
        veh_phrase = f"{veh_count} vehicle {'sighting' if veh_count == 1 else 'sightings'}"
        person_phrase = f"{person_count} person {'sighting' if person_count == 1 else 'sightings'}"

        if alerts:
            sev_counts = Counter(a.severity.lower() for a in alerts)
            top_loc = Counter(a.location for a in alerts).most_common(1)[0][0]
            sev_parts = [
                f"{cnt} {sev}"
                for sev, cnt in sorted(sev_counts.items())
            ]
            sev_detail = ", ".join(sev_parts)
            summary = (
                f"During the monitoring session ({len(frames)} frames analyzed), "
                f"{veh_phrase} and {person_phrase} were detected, triggering "
                f"{len(alerts)} security {'alert' if len(alerts) == 1 else 'alerts'} "
                f"({sev_detail}), primarily near {top_loc}."
            )
        else:
            summary = (
                f"During the monitoring session ({len(frames)} frames analyzed), "
                f"{veh_phrase} and {person_phrase} were detected with zero security alerts raised."
            )

        if persist and session_id:
            self.repository.update_session_summary(session_id=session_id, summary=summary)

        return summary

    def get_detailed_breakdown(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Return structured metrics backing the one-sentence summary."""
        frames = self.repository.list_frames(session_id=session_id, limit=1000)
        objects = self.repository.list_detected_objects(session_id=session_id, limit=2000)
        events = self.repository.search_events(session_id=session_id, limit=500)
        alerts = self.repository.search_alerts(session_id=session_id, limit=500)

        return {
            "summary": self.generate_one_sentence_summary(session_id=session_id, persist=False),
            "frame_count": len(frames),
            "object_detection_count": len(objects),
            "event_count": len(events),
            "alert_count": len(alerts),
            "alerts_by_severity": dict(Counter(a.severity for a in alerts)),
            "alerts_by_status": dict(Counter(a.status for a in alerts)),
            "locations_monitored": sorted({f.location for f in frames}),
        }
