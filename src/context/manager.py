"""Maintains bounded session context, repeated object counts, and relevant historical retrieval."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from config.settings import Settings, get_settings
from src.database.repository import SecurityRepository
from src.indexing.service import FrameIndexingService


@dataclass
class SessionContextSnapshot:
    """Compact, token-bounded context bundle passed to the Security Analyst Agent."""

    session_id: Optional[str]
    session_name: str
    mode: str
    total_frames_in_scope: int
    repeated_objects: Dict[str, int]
    recent_events: List[Dict[str, Any]]
    active_alerts: List[Dict[str, Any]]
    relevant_frames: List[Dict[str, Any]]

    def to_prompt_text(self) -> str:
        lines = [
            f"Session Scope: {self.session_name} (ID: {self.session_id or 'ALL'}, Mode: {self.mode})",
            f"Frames Indexed in Scope: {self.total_frames_in_scope}",
        ]
        if self.repeated_objects:
            top_objs = ", ".join(f"{k}: {v}" for k, v in list(self.repeated_objects.items())[:8])
            lines.append(f"Repeated/Frequent Object Sightings: {top_objs}")
        if self.active_alerts:
            lines.append("Recent Alerts (bounded):")
            for al in self.active_alerts:
                lines.append(
                    f"  - [{al['severity']}] {al['alert_id']} ({al['status']}) at {al['location']} "
                    f"({al['timestamp']}): {al['description']}"
                )
        if self.recent_events:
            lines.append("Recent Events (bounded):")
            for ev in self.recent_events:
                lines.append(
                    f"  - [{ev['severity']}] {ev['event_type']} at {ev['location']} "
                    f"({ev['timestamp']}): {ev['description']}"
                )
        if self.relevant_frames:
            lines.append("Query-Relevant Indexed Frames (bounded):")
            for fr in self.relevant_frames:
                lines.append(
                    f"  - {fr['frame_id']} ({fr['timestamp']}, {fr['location']}): {fr['description']}"
                )
        return "\n".join(lines)


class ContextManager:
    """Retrieves relevant bounded context from the database instead of dumping all rows."""

    def __init__(
        self,
        repository: SecurityRepository,
        indexer: FrameIndexingService,
        settings: Optional[Settings] = None,
    ) -> None:
        self.repository = repository
        self.indexer = indexer
        self.settings = settings or get_settings()

    def build_context(
        self,
        session_id: Optional[str] = None,
        query: Optional[str] = None,
    ) -> SessionContextSnapshot:
        """Assemble a strictly bounded snapshot of session history, alerts, and relevant frames."""
        session_meta = self.repository.get_session(session_id) if session_id else None
        kpis = self.repository.get_dashboard_kpis(session_id=session_id)

        # Bounded recent events (most recent N)
        all_events = self.repository.search_events(session_id=session_id, limit=200)
        bounded_events = all_events[-self.settings.max_context_events :]

        # Bounded active/recent alerts
        alerts = self.repository.search_alerts(
            session_id=session_id,
            limit=self.settings.max_context_alerts,
        )

        # Track repeated object sightings (counting distinct descriptions/types)
        det_objs = self.repository.list_detected_objects(session_id=session_id, limit=500)
        obj_counts: Counter[str] = Counter()
        seen_per_frame: set[tuple[int, str]] = set()
        for obj in det_objs:
            key = f"{obj.label} ({obj.object_type})"
            if (obj.frame_db_id, key) not in seen_per_frame:
                seen_per_frame.add((obj.frame_db_id, key))
                obj_counts[key] += 1

        # Retrieve query-relevant frames via FTS5 / SQL filters (bounded)
        relevant_frames = self.indexer.search_frames(
            query=query,
            session_id=session_id,
            limit=self.settings.max_context_frames,
        )

        return SessionContextSnapshot(
            session_id=session_id,
            session_name=session_meta.name if session_meta else "All Monitoring Sessions",
            mode=session_meta.mode if session_meta else "mixed",
            total_frames_in_scope=kpis["total_frames"],
            repeated_objects=dict(obj_counts.most_common(10)),
            recent_events=[
                {
                    "event_id": ev.event_id,
                    "event_type": ev.event_type,
                    "severity": ev.severity,
                    "location": ev.location,
                    "timestamp": ev.timestamp.isoformat(),
                    "description": ev.description,
                }
                for ev in bounded_events
            ],
            active_alerts=[
                {
                    "alert_id": al.alert_id,
                    "severity": al.severity,
                    "status": al.status,
                    "location": al.location,
                    "timestamp": al.timestamp.isoformat(),
                    "description": al.description,
                }
                for al in alerts
            ],
            relevant_frames=relevant_frames,
        )
