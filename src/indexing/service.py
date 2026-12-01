"""Frame-by-frame database indexing and search service (SQLite FTS5 + SQL filters)."""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import and_, select, text
from sqlalchemy.orm import selectinload

from src.database.models import DetectedObject, Event, FrameRecord
from src.database.session import DatabaseManager


def _sanitize_fts_query(query: str) -> str:
    """Convert user free-text query into a safe SQLite FTS5 MATCH expression."""
    tokens = re.findall(r"[A-Za-z0-9_]+", query.strip())
    if not tokens:
        return ""
    return " AND ".join(f"{tok}*" for tok in tokens)


class FrameIndexingService:
    """Indexes frame descriptions, objects, colors, activities, and events for fast retrieval."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        self.db_manager = db_manager

    def index_frame(self, frame_db_id: int) -> None:
        """Upsert a frame and its associated objects/events into the FTS5 index."""
        if not self.db_manager.is_sqlite:
            # PostgreSQL queries run directly against indexed relational columns.
            return

        with self.db_manager.session_scope() as session:
            stmt = (
                select(FrameRecord)
                .options(
                    selectinload(FrameRecord.detected_objects),
                    selectinload(FrameRecord.events),
                )
                .where(FrameRecord.id == frame_db_id)
            )
            frame = session.scalar(stmt)
            if frame is None:
                return

            activities = json.loads(frame.activities_json or "[]")
            objects_text = " ".join(
                f"{obj.object_type} {obj.label} {obj.description}"
                for obj in frame.detected_objects
            )
            colors_text = " ".join(
                obj.color for obj in frame.detected_objects if obj.color
            )
            activities_text = " ".join(str(a) for a in activities)
            events_text = " ".join(
                f"{ev.event_type} {ev.description} {ev.severity}"
                for ev in frame.events
            )

            session.execute(
                text("DELETE FROM frames_fts WHERE frame_db_id = :fid"),
                {"fid": frame.id},
            )
            session.execute(
                text(
                    """
                    INSERT INTO frames_fts (
                        frame_db_id, session_id, frame_id, timestamp, location,
                        description, objects_text, colors_text, activities_text, events_text
                    ) VALUES (
                        :frame_db_id, :session_id, :frame_id, :timestamp, :location,
                        :description, :objects_text, :colors_text, :activities_text, :events_text
                    )
                    """
                ),
                {
                    "frame_db_id": frame.id,
                    "session_id": frame.session_id,
                    "frame_id": frame.frame_id,
                    "timestamp": frame.timestamp.isoformat(),
                    "location": frame.location,
                    "description": frame.description,
                    "objects_text": objects_text,
                    "colors_text": colors_text,
                    "activities_text": activities_text,
                    "events_text": events_text,
                },
            )

    def search_frames(
        self,
        query: Optional[str] = None,
        object_type: Optional[str] = None,
        color: Optional[str] = None,
        event_type: Optional[str] = None,
        location: Optional[str] = None,
        session_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Search indexed frames using SQLite FTS5 + relational filters."""
        matched_ids: Optional[List[int]] = None

        with self.db_manager.session_scope() as session:
            if query and query.strip() and self.db_manager.is_sqlite:
                fts_expr = _sanitize_fts_query(query)
                if fts_expr:
                    rows = session.execute(
                        text(
                            "SELECT frame_db_id FROM frames_fts WHERE frames_fts MATCH :expr ORDER BY rank"
                        ),
                        {"expr": fts_expr},
                    ).fetchall()
                    matched_ids = [int(r[0]) for r in rows]
                    if not matched_ids:
                        return []

            stmt = (
                select(FrameRecord)
                .options(
                    selectinload(FrameRecord.detected_objects),
                    selectinload(FrameRecord.events),
                    selectinload(FrameRecord.telemetry),
                )
            )
            conditions = []

            if matched_ids is not None:
                conditions.append(FrameRecord.id.in_(matched_ids))
            elif query and query.strip() and not self.db_manager.is_sqlite:
                like_term = f"%{query.strip()}%"
                conditions.append(
                    FrameRecord.description.ilike(like_term)
                    | FrameRecord.location.ilike(like_term)
                    | FrameRecord.activities_json.ilike(like_term)
                )

            if session_id:
                conditions.append(FrameRecord.session_id == session_id)
            if location:
                conditions.append(FrameRecord.location.ilike(f"%{location.strip()}%"))
            if start_time:
                conditions.append(FrameRecord.timestamp >= start_time)
            if end_time:
                conditions.append(FrameRecord.timestamp <= end_time)

            if object_type or color:
                obj_subq = select(DetectedObject.frame_db_id)
                obj_conds = []
                if object_type:
                    obj_term = object_type.strip().lower()
                    # Treat "people" as synonym for "person"
                    if obj_term in {"people", "persons"}:
                        obj_term = "person"
                    obj_conds.append(
                        DetectedObject.object_type.ilike(f"%{obj_term}%")
                        | DetectedObject.label.ilike(f"%{obj_term}%")
                        | DetectedObject.description.ilike(f"%{obj_term}%")
                    )
                if color:
                    obj_conds.append(DetectedObject.color.ilike(f"%{color.strip().lower()}%"))
                obj_subq = obj_subq.where(and_(*obj_conds))
                conditions.append(FrameRecord.id.in_(obj_subq))

            if event_type:
                ev_subq = select(Event.frame_db_id).where(
                    Event.event_type.ilike(f"%{event_type.strip()}%")
                )
                conditions.append(FrameRecord.id.in_(ev_subq))

            if conditions:
                stmt = stmt.where(and_(*conditions))

            stmt = stmt.order_by(FrameRecord.timestamp.asc()).limit(limit)
            records = list(session.scalars(stmt).all())

            return [self._serialize_frame(frame) for frame in records]

    @staticmethod
    def _serialize_frame(frame: FrameRecord) -> Dict[str, Any]:
        return {
            "id": frame.id,
            "frame_id": frame.frame_id,
            "session_id": frame.session_id,
            "timestamp": frame.timestamp.isoformat(),
            "location": frame.location,
            "description": frame.description,
            "activities": json.loads(frame.activities_json or "[]"),
            "analysis_mode": frame.analysis_mode,
            "is_simulated": frame.is_simulated,
            "image_path": frame.image_path,
            "objects": [
                {
                    "type": obj.object_type,
                    "label": obj.label,
                    "description": obj.description,
                    "color": obj.color,
                    "attributes": json.loads(obj.attributes_json or "{}"),
                }
                for obj in frame.detected_objects
            ],
            "events": [
                {
                    "event_id": ev.event_id,
                    "event_type": ev.event_type,
                    "severity": ev.severity,
                    "description": ev.description,
                }
                for ev in frame.events
            ],
            "telemetry": (
                {
                    "drone_lat": frame.telemetry.drone_lat,
                    "drone_lon": frame.telemetry.drone_lon,
                    "altitude_m": frame.telemetry.altitude_m,
                    "drone_status": frame.telemetry.drone_status,
                    "camera_position": frame.telemetry.camera_position,
                }
                if frame.telemetry
                else None
            ),
        }
