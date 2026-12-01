"""SQLAlchemy ORM models for the Drone Security Analyst Agent."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative base for all database tables."""


class MonitoringSession(Base):
    """Represents a simulated or real-video property monitoring session."""

    __tablename__ = "monitoring_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), nullable=False, default="simulated_demo")
    source_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    telemetry_records: Mapped[List["TelemetryRecord"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    frames: Mapped[List["FrameRecord"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    events: Mapped[List["Event"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    alerts: Mapped[List["Alert"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class TelemetryRecord(Base):
    """Drone telemetry snapshot associated with a monitoring session and optional frame."""

    __tablename__ = "telemetry"
    __table_args__ = (
        Index("ix_telemetry_session_ts", "session_id", "timestamp"),
        Index("ix_telemetry_location", "location"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("monitoring_sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    frame_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    drone_lat: Mapped[float] = mapped_column(Float, nullable=False)
    drone_lon: Mapped[float] = mapped_column(Float, nullable=False)
    altitude_m: Mapped[float] = mapped_column(Float, nullable=False)
    drone_status: Mapped[str] = mapped_column(String(48), nullable=False, default="PATROLLING")
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    camera_position: Mapped[str] = mapped_column(String(120), nullable=False, default="Default-Gimbal")

    session: Mapped["MonitoringSession"] = relationship(back_populates="telemetry_records")
    frame: Mapped[Optional["FrameRecord"]] = relationship(back_populates="telemetry", uselist=False)


class FrameRecord(Base):
    """Indexed video/simulated frame record with structured analysis metadata."""

    __tablename__ = "frames"
    __table_args__ = (
        UniqueConstraint("session_id", "frame_id", name="uq_frames_session_frame_id"),
        Index("ix_frames_session_ts", "session_id", "timestamp"),
        Index("ix_frames_location", "location"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    frame_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("monitoring_sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    telemetry_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("telemetry.id", ondelete="SET NULL"), nullable=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    activities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    raw_analysis_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    analysis_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="simulated_demo")
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    image_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    session: Mapped["MonitoringSession"] = relationship(back_populates="frames")
    telemetry: Mapped[Optional["TelemetryRecord"]] = relationship(back_populates="frame")
    detected_objects: Mapped[List["DetectedObject"]] = relationship(
        back_populates="frame", cascade="all, delete-orphan"
    )
    events: Mapped[List["Event"]] = relationship(
        back_populates="frame", cascade="all, delete-orphan"
    )


class DetectedObject(Base):
    """Normalized object detected within a frame for fast object/color querying."""

    __tablename__ = "detected_objects"
    __table_args__ = (
        Index("ix_objects_type_color", "object_type", "color"),
        Index("ix_objects_session_ts", "session_id", "timestamp"),
        Index("ix_objects_location", "location"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    frame_db_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("frames.id", ondelete="CASCADE"), nullable=False
    )
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("monitoring_sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    object_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    label: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    color: Mapped[Optional[str]] = mapped_column(String(48), nullable=True, index=True)
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    attributes_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    frame: Mapped["FrameRecord"] = relationship(back_populates="detected_objects")


class Event(Base):
    """Contextual security or activity event detected from frames and telemetry."""

    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_session_ts", "session_id", "timestamp"),
        Index("ix_events_type_loc", "event_type", "location"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("monitoring_sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    frame_db_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("frames.id", ondelete="CASCADE"), nullable=False
    )
    frame_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="Info")
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

    session: Mapped["MonitoringSession"] = relationship(back_populates="events")
    frame: Mapped["FrameRecord"] = relationship(back_populates="events")
    alerts: Mapped[List["Alert"]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )


class Alert(Base):
    """Actionable security alert generated by the rule engine."""

    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_status_severity", "status", "severity"),
        Index("ix_alerts_session_ts", "session_id", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alert_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("monitoring_sessions.session_id", ondelete="CASCADE"), nullable=False
    )
    event_db_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    frame_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    location: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    triggered_rule: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="Open", index=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    operator_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    session: Mapped["MonitoringSession"] = relationship(back_populates="alerts")
    event: Mapped[Optional["Event"]] = relationship(back_populates="alerts")


class AgentConversation(Base):
    """Stores analyst Q&A messages and tools invoked for auditability."""

    __tablename__ = "agent_conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    tools_used_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utc_now)
