"""Pydantic schemas for telemetry, structured frame analysis, and validation."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class TelemetrySchema(BaseModel):
    """Validated drone telemetry payload."""

    session_id: str = Field(..., min_length=1, max_length=64)
    frame_id: Optional[str] = Field(default=None, max_length=64)
    timestamp: datetime
    drone_lat: float = Field(..., ge=-90.0, le=90.0)
    drone_lon: float = Field(..., ge=-180.0, le=180.0)
    altitude_m: float = Field(..., ge=0.0, le=2000.0)
    drone_status: str = Field(default="PATROLLING", min_length=1, max_length=48)
    location: str = Field(..., min_length=1, max_length=120)
    camera_position: str = Field(default="Default-Gimbal", min_length=1, max_length=120)


class DetectedObjectSchema(BaseModel):
    """Validated structured object extracted from a frame."""

    type: str = Field(..., min_length=1, max_length=64)
    description: str = Field(..., min_length=1)
    attributes: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("type")
    @classmethod
    def normalize_type(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned:
            raise ValueError("Object type cannot be empty.")
        return cleaned

    @property
    def color(self) -> Optional[str]:
        raw = self.attributes.get("color")
        return str(raw).strip().lower() if raw else None


class FrameAnalysisSchema(BaseModel):
    """Validated structured frame analysis output matching assignment format."""

    frame_id: str = Field(..., min_length=1, max_length=64)
    timestamp: datetime
    objects: List[DetectedObjectSchema] = Field(default_factory=list)
    activities: List[str] = Field(default_factory=list)
    location: str = Field(..., min_length=1, max_length=120)
    description: str = Field(..., min_length=1)
    analysis_mode: Literal[
        "simulated_demo",
        "vision_openai",
        "vision_gemini",
        "vision_huggingface",
        "vision_mock",
    ] = "simulated_demo"
    is_simulated: bool = True
    potential_security_notes: List[str] = Field(default_factory=list)

    @field_validator("activities", "potential_security_notes")
    @classmethod
    def clean_string_list(cls, items: List[str]) -> List[str]:
        return [item.strip() for item in items if isinstance(item, str) and item.strip()]
