"""Persists detected events and creates/manages actionable security alerts."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from src.database.models import Alert, Event
from src.database.repository import SecurityRepository
from src.detection.engine import DetectedEventCandidate


class SecurityAlertEngine:
    """Converts event candidates into persisted Event logs and Alert records."""

    def __init__(self, repository: SecurityRepository) -> None:
        self.repository = repository

    def record_candidates(
        self,
        session_id: str,
        frame_db_id: int,
        frame_id: str,
        timestamp: datetime,
        candidates: List[DetectedEventCandidate],
    ) -> tuple[List[Event], List[Alert]]:
        """Persist every detected event and raise Alerts only for rule triggers."""
        saved_events: List[Event] = []
        saved_alerts: List[Alert] = []

        for cand in candidates:
            ev = self.repository.save_event(
                session_id=session_id,
                frame_db_id=frame_db_id,
                frame_id=frame_id,
                timestamp=timestamp,
                event_type=cand.event_type,
                location=cand.location,
                description=cand.description,
                severity=cand.severity,
                metadata=cand.metadata,
            )
            saved_events.append(ev)

            if cand.should_alert:
                alert = self.repository.save_alert(
                    session_id=session_id,
                    event_db_id=ev.id,
                    frame_id=frame_id,
                    event_type=cand.event_type,
                    severity=cand.severity,
                    timestamp=timestamp,
                    location=cand.location,
                    description=cand.description,
                    triggered_rule=cand.triggered_rule or "RULE_SECURITY_TRIGGER",
                )
                saved_alerts.append(alert)

        return saved_events, saved_alerts

    def acknowledge_alert(
        self,
        alert_id: str,
        notes: Optional[str] = None,
    ) -> Optional[Alert]:
        """Mark an open alert as Acknowledged."""
        return self.repository.update_alert_status(
            alert_id=alert_id,
            new_status="Acknowledged",
            operator_notes=notes,
        )

    def resolve_alert(
        self,
        alert_id: str,
        notes: Optional[str] = None,
    ) -> Optional[Alert]:
        """Mark an alert as Resolved."""
        return self.repository.update_alert_status(
            alert_id=alert_id,
            new_status="Resolved",
            operator_notes=notes,
        )
