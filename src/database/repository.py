"""Repository layer providing clean CRUD and query methods across all tables."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
from typing import Any, Dict, List, Optional

from sqlalchemy import and_, desc, func, select
from sqlalchemy.orm import selectinload

from src.database.models import (
    AgentConversation,
    Alert,
    DetectedObject,
    Event,
    FrameRecord,
    MonitoringSession,
    TelemetryRecord,
)
from src.database.session import DatabaseManager
from src.vision.schemas import FrameAnalysisSchema, TelemetrySchema


class SecurityRepository:
    """High-level database operations for sessions, telemetry, frames, events, and alerts."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager

    # ------------------------------------------------------------------
    # Monitoring Sessions
    # ------------------------------------------------------------------
    def create_session(
        self,
        name: str,
        mode: str = "simulated_demo",
        source_name: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> MonitoringSession:
        sid = session_id or f"sess_{uuid.uuid4().hex[:10]}"
        with self.db_manager.session_scope() as session:
            existing = session.scalar(
                select(MonitoringSession).where(MonitoringSession.session_id == sid)
            )
            if existing:
                return existing
            record = MonitoringSession(
                session_id=sid,
                name=name,
                mode=mode,
                source_name=source_name,
                status="active",
                started_at=_utc_now(),
            )
            session.add(record)
            session.flush()
            return record

    def complete_session(self, session_id: str, summary: Optional[str] = None) -> None:
        with self.db_manager.session_scope() as session:
            record = session.scalar(
                select(MonitoringSession).where(MonitoringSession.session_id == session_id)
            )
            if record:
                record.status = "completed"
                record.ended_at = _utc_now()
                if summary is not None:
                    record.summary = summary

    def update_session_summary(self, session_id: str, summary: str) -> None:
        with self.db_manager.session_scope() as session:
            record = session.scalar(
                select(MonitoringSession).where(MonitoringSession.session_id == session_id)
            )
            if record:
                record.summary = summary

    def get_session(self, session_id: str) -> Optional[MonitoringSession]:
        with self.db_manager.session_scope() as session:
            return session.scalar(
                select(MonitoringSession).where(MonitoringSession.session_id == session_id)
            )

    def list_sessions(self, limit: int = 50) -> List[MonitoringSession]:
        with self.db_manager.session_scope() as session:
            stmt = (
                select(MonitoringSession)
                .order_by(desc(MonitoringSession.started_at))
                .limit(limit)
            )
            return list(session.scalars(stmt).all())

    # ------------------------------------------------------------------
    # Telemetry & Frames
    # ------------------------------------------------------------------
    def save_telemetry(self, payload: TelemetrySchema) -> TelemetryRecord:
        with self.db_manager.session_scope() as session:
            record = TelemetryRecord(
                session_id=payload.session_id,
                frame_id=payload.frame_id,
                timestamp=payload.timestamp,
                drone_lat=payload.drone_lat,
                drone_lon=payload.drone_lon,
                altitude_m=payload.altitude_m,
                drone_status=payload.drone_status,
                location=payload.location,
                camera_position=payload.camera_position,
            )
            session.add(record)
            session.flush()
            return record

    def list_telemetry(
        self,
        session_id: Optional[str] = None,
        location: Optional[str] = None,
        limit: int = 200,
    ) -> List[TelemetryRecord]:
        with self.db_manager.session_scope() as session:
            stmt = select(TelemetryRecord)
            conds = []
            if session_id:
                conds.append(TelemetryRecord.session_id == session_id)
            if location:
                conds.append(TelemetryRecord.location.ilike(f"%{location.strip()}%"))
            if conds:
                stmt = stmt.where(and_(*conds))
            stmt = stmt.order_by(TelemetryRecord.timestamp.asc()).limit(limit)
            return list(session.scalars(stmt).all())

    def save_frame_analysis(
        self,
        session_id: str,
        analysis: FrameAnalysisSchema,
        telemetry_id: Optional[int] = None,
        image_path: Optional[str] = None,
    ) -> FrameRecord:
        with self.db_manager.session_scope() as session:
            frame_record = FrameRecord(
                frame_id=analysis.frame_id,
                session_id=session_id,
                telemetry_id=telemetry_id,
                timestamp=analysis.timestamp,
                location=analysis.location,
                description=analysis.description,
                activities_json=json.dumps(analysis.activities),
                raw_analysis_json=analysis.model_dump_json(),
                analysis_mode=analysis.analysis_mode,
                is_simulated=analysis.is_simulated,
                image_path=image_path,
            )
            session.add(frame_record)
            session.flush()

            for obj in analysis.objects:
                label = obj.description
                det = DetectedObject(
                    frame_db_id=frame_record.id,
                    session_id=session_id,
                    timestamp=analysis.timestamp,
                    object_type=obj.type,
                    label=label,
                    description=obj.description,
                    color=obj.color,
                    location=analysis.location,
                    attributes_json=json.dumps(obj.attributes),
                )
                session.add(det)

            session.flush()
            return frame_record

    def list_frames(
        self,
        session_id: Optional[str] = None,
        limit: int = 200,
    ) -> List[FrameRecord]:
        with self.db_manager.session_scope() as session:
            stmt = select(FrameRecord).options(
                selectinload(FrameRecord.detected_objects),
                selectinload(FrameRecord.events),
                selectinload(FrameRecord.telemetry),
            )
            if session_id:
                stmt = stmt.where(FrameRecord.session_id == session_id)
            stmt = stmt.order_by(FrameRecord.timestamp.asc()).limit(limit)
            return list(session.scalars(stmt).all())

    # ------------------------------------------------------------------
    # Objects & Sighting Counts
    # ------------------------------------------------------------------
    def count_object_sightings(
        self,
        object_query: Optional[str] = None,
        color: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Count matching object sightings across frames and return timestamps/locations."""
        with self.db_manager.session_scope() as session:
            stmt = select(DetectedObject).join(FrameRecord, DetectedObject.frame_db_id == FrameRecord.id)
            conds = []
            if session_id:
                conds.append(DetectedObject.session_id == session_id)
            if object_query:
                term = object_query.strip().lower()
                if term in {"people", "persons"}:
                    term = "person"
                conds.append(
                    DetectedObject.object_type.ilike(f"%{term}%")
                    | DetectedObject.label.ilike(f"%{term}%")
                    | DetectedObject.description.ilike(f"%{term}%")
                )
            if color:
                conds.append(DetectedObject.color.ilike(f"%{color.strip().lower()}%"))
            if conds:
                stmt = stmt.where(and_(*conds))
            stmt = stmt.order_by(DetectedObject.timestamp.asc())
            rows = list(session.scalars(stmt).all())

            # Count distinct frames where matching objects appeared
            distinct_frame_ids = {r.frame_db_id for r in rows}
            return {
                "total_object_detections": len(rows),
                "distinct_frame_sightings": len(distinct_frame_ids),
                "sightings": [
                    {
                        "object_type": r.object_type,
                        "label": r.label,
                        "color": r.color,
                        "location": r.location,
                        "timestamp": r.timestamp.isoformat(),
                        "session_id": r.session_id,
                    }
                    for r in rows
                ],
            }

    def list_detected_objects(
        self,
        session_id: Optional[str] = None,
        limit: int = 500,
    ) -> List[DetectedObject]:
        with self.db_manager.session_scope() as session:
            stmt = select(DetectedObject)
            if session_id:
                stmt = stmt.where(DetectedObject.session_id == session_id)
            stmt = stmt.order_by(DetectedObject.timestamp.asc()).limit(limit)
            return list(session.scalars(stmt).all())

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def save_event(
        self,
        session_id: str,
        frame_db_id: int,
        frame_id: str,
        timestamp: datetime,
        event_type: str,
        location: str,
        description: str,
        severity: str = "Info",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Event:
        with self.db_manager.session_scope() as session:
            event_record = Event(
                event_id=f"evt_{uuid.uuid4().hex[:10]}",
                session_id=session_id,
                frame_db_id=frame_db_id,
                frame_id=frame_id,
                timestamp=timestamp,
                event_type=event_type,
                location=location,
                description=description,
                severity=severity,
                metadata_json=json.dumps(metadata or {}),
            )
            session.add(event_record)
            session.flush()
            return event_record

    def search_events(
        self,
        session_id: Optional[str] = None,
        event_type: Optional[str] = None,
        location: Optional[str] = None,
        severity: Optional[str] = None,
        keyword: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: int = 100,
    ) -> List[Event]:
        with self.db_manager.session_scope() as session:
            stmt = select(Event)
            conds = []
            if session_id:
                conds.append(Event.session_id == session_id)
            if event_type:
                conds.append(Event.event_type.ilike(f"%{event_type.strip()}%"))
            if location:
                conds.append(Event.location.ilike(f"%{location.strip()}%"))
            if severity:
                conds.append(Event.severity.ilike(severity.strip()))
            if keyword:
                kw = f"%{keyword.strip()}%"
                conds.append(
                    Event.description.ilike(kw)
                    | Event.event_type.ilike(kw)
                    | Event.location.ilike(kw)
                )
            if start_time:
                conds.append(Event.timestamp >= start_time)
            if end_time:
                conds.append(Event.timestamp <= end_time)
            if conds:
                stmt = stmt.where(and_(*conds))
            stmt = stmt.order_by(Event.timestamp.asc()).limit(limit)
            return list(session.scalars(stmt).all())

    # ------------------------------------------------------------------
    # Alerts
    # ------------------------------------------------------------------
    def save_alert(
        self,
        session_id: str,
        frame_id: str,
        event_type: str,
        severity: str,
        timestamp: datetime,
        location: str,
        description: str,
        triggered_rule: str,
        event_db_id: Optional[int] = None,
    ) -> Alert:
        with self.db_manager.session_scope() as session:
            alert = Alert(
                alert_id=f"ALT-{uuid.uuid4().hex[:8].upper()}",
                session_id=session_id,
                event_db_id=event_db_id,
                frame_id=frame_id,
                event_type=event_type,
                severity=severity,
                timestamp=timestamp,
                location=location,
                description=description,
                triggered_rule=triggered_rule,
                status="Open",
            )
            session.add(alert)
            session.flush()
            return alert

    def search_alerts(
        self,
        session_id: Optional[str] = None,
        status: Optional[str] = None,
        severity: Optional[str] = None,
        location: Optional[str] = None,
        limit: int = 100,
    ) -> List[Alert]:
        with self.db_manager.session_scope() as session:
            stmt = select(Alert)
            conds = []
            if session_id:
                conds.append(Alert.session_id == session_id)
            if status:
                conds.append(Alert.status.ilike(status.strip()))
            if severity:
                conds.append(Alert.severity.ilike(severity.strip()))
            if location:
                conds.append(Alert.location.ilike(f"%{location.strip()}%"))
            if conds:
                stmt = stmt.where(and_(*conds))
            stmt = stmt.order_by(desc(Alert.timestamp)).limit(limit)
            return list(session.scalars(stmt).all())

    def update_alert_status(
        self,
        alert_id: str,
        new_status: str,
        operator_notes: Optional[str] = None,
    ) -> Optional[Alert]:
        valid_statuses = {"Open", "Acknowledged", "Resolved"}
        if new_status not in valid_statuses:
            raise ValueError(f"Invalid alert status '{new_status}'. Expected one of {valid_statuses}.")

        with self.db_manager.session_scope() as session:
            alert = session.scalar(select(Alert).where(Alert.alert_id == alert_id))
            if alert is None:
                return None
            alert.status = new_status
            now = _utc_now()
            if new_status == "Acknowledged" and alert.acknowledged_at is None:
                alert.acknowledged_at = now
            elif new_status == "Resolved":
                if alert.acknowledged_at is None:
                    alert.acknowledged_at = now
                alert.resolved_at = now
            if operator_notes:
                alert.operator_notes = operator_notes
            session.flush()
            return alert

    # ------------------------------------------------------------------
    # Agent Conversation History & KPIs
    # ------------------------------------------------------------------
    def save_agent_message(
        self,
        role: str,
        message: str,
        session_id: Optional[str] = None,
        tools_used: Optional[List[str]] = None,
    ) -> AgentConversation:
        with self.db_manager.session_scope() as session:
            msg = AgentConversation(
                session_id=session_id,
                role=role,
                message=message,
                tools_used_json=json.dumps(tools_used or []),
                created_at=_utc_now(),
            )
            session.add(msg)
            session.flush()
            return msg

    def list_agent_messages(
        self,
        session_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[AgentConversation]:
        with self.db_manager.session_scope() as session:
            stmt = select(AgentConversation)
            if session_id:
                stmt = stmt.where(AgentConversation.session_id == session_id)
            stmt = stmt.order_by(AgentConversation.created_at.asc()).limit(limit)
            return list(session.scalars(stmt).all())

    def get_dashboard_kpis(self, session_id: Optional[str] = None) -> Dict[str, int]:
        with self.db_manager.session_scope() as session:
            def _count(model):
                stmt = select(func.count(model.id))
                if session_id and hasattr(model, "session_id"):
                    stmt = stmt.where(model.session_id == session_id)
                return int(session.scalar(stmt) or 0)

            open_alerts_stmt = select(func.count(Alert.id)).where(Alert.status == "Open")
            high_crit_stmt = select(func.count(Alert.id)).where(
                Alert.severity.in_(["High", "Critical"]),
                Alert.status != "Resolved",
            )
            if session_id:
                open_alerts_stmt = open_alerts_stmt.where(Alert.session_id == session_id)
                high_crit_stmt = high_crit_stmt.where(Alert.session_id == session_id)

            return {
                "total_sessions": _count(MonitoringSession),
                "total_frames": _count(FrameRecord),
                "total_objects": _count(DetectedObject),
                "total_events": _count(Event),
                "total_alerts": _count(Alert),
                "open_alerts": int(session.scalar(open_alerts_stmt) or 0),
                "urgent_alerts": int(session.scalar(high_crit_stmt) or 0),
            }
