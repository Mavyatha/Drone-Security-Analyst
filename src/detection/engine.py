"""Evaluates structured frame analysis and telemetry against configurable security rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from config.settings import Settings, get_settings
from src.database.repository import SecurityRepository
from src.telemetry.processor import TelemetryContext
from src.vision.schemas import FrameAnalysisSchema


@dataclass
class DetectedEventCandidate:
    """Intermediate event + optional alert trigger emitted by detection rules."""

    event_type: str
    location: str
    description: str
    severity: str  # Info | Low | Medium | High | Critical
    should_alert: bool = False
    triggered_rule: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


class EventDetectionEngine:
    """Applies contextual security rules using frame analysis, telemetry, and session history."""

    def __init__(
        self,
        repository: SecurityRepository,
        settings: Optional[Settings] = None,
    ) -> None:
        self.repository = repository
        self.settings = settings or get_settings()

    def evaluate_frame(
        self,
        session_id: str,
        analysis: FrameAnalysisSchema,
        telemetry_ctx: Optional[TelemetryContext] = None,
    ) -> List[DetectedEventCandidate]:
        """Inspect a newly stored frame analysis + telemetry and return contextual events."""
        candidates: List[DetectedEventCandidate] = []
        ts_str = analysis.timestamp.strftime("%H:%M")
        loc = analysis.location
        desc_lower = analysis.description.lower()
        activities_lower = " ".join(analysis.activities).lower()

        is_night = telemetry_ctx.is_night_hours if telemetry_ctx else self._is_night(analysis.timestamp)
        is_restricted = (
            telemetry_ctx.is_restricted_zone
            if telemetry_ctx
            else any(z.lower() in loc.lower() for z in self.settings.restricted_zones)
        )
        is_main_gate = "main gate" in loc.lower() or "gate" in loc.lower()

        # 1. Telemetry altitude range check
        if telemetry_ctx and telemetry_ctx.altitude_status != "NORMAL":
            candidates.append(
                DetectedEventCandidate(
                    event_type="ALTITUDE_OUT_OF_RANGE",
                    location=loc,
                    description=(
                        f"Drone altitude {telemetry_ctx.altitude_m:.1f}m is {telemetry_ctx.altitude_status} "
                        f"(allowed {self.settings.min_altitude_meters:.0f}m–{self.settings.max_altitude_meters:.0f}m)."
                    ),
                    severity="Medium",
                    should_alert=True,
                    triggered_rule="RULE_ALTITUDE_BOUNDS",
                    metadata={"altitude_m": telemetry_ctx.altitude_m, "status": telemetry_ctx.altitude_status},
                )
            )

        # 2. Vehicle & repeated-vehicle checks
        vehicles = [obj for obj in analysis.objects if obj.type in {"vehicle", "truck", "car"}]
        for veh in vehicles:
            veh_label = veh.description
            is_entering = "entering" in desc_lower or "entering" in activities_lower
            event_type = "VEHICLE_ENTERING" if is_entering else "VEHICLE_DETECTED"
            candidates.append(
                DetectedEventCandidate(
                    event_type=event_type,
                    location=loc,
                    description=f"{veh_label} spotted at {loc}, {ts_str}.",
                    severity="Info",
                    should_alert=False,
                    metadata={"object": veh_label, "color": veh.color},
                )
            )

            # Check prior sightings in the same session (note: current frame is already saved)
            sightings = self.repository.count_object_sightings(
                object_query=veh.attributes.get("make_model") or veh.description,
                color=veh.color,
                session_id=session_id,
            )
            count = sightings["distinct_frame_sightings"]
            if count >= self.settings.repeated_vehicle_threshold:
                sev = "High" if (is_night or is_restricted) else "Medium"
                candidates.append(
                    DetectedEventCandidate(
                        event_type="REPEATED_VEHICLE_SIGHTING",
                        location=loc,
                        description=(
                            f"Repeated sighting (#{count}): {veh_label} observed again at {loc} ({ts_str})."
                        ),
                        severity=sev,
                        should_alert=True,
                        triggered_rule="RULE_REPEATED_VEHICLE",
                        metadata={"sighting_count": count, "vehicle": veh_label, "color": veh.color},
                    )
                )

            if is_restricted:
                candidates.append(
                    DetectedEventCandidate(
                        event_type="RESTRICTED_ZONE_VEHICLE",
                        location=loc,
                        description=f"{veh_label} detected near restricted area ({loc}) at {ts_str}.",
                        severity="High",
                        should_alert=True,
                        triggered_rule="RULE_RESTRICTED_ZONE_ENTRY",
                        metadata={"vehicle": veh_label},
                    )
                )

        # 3. Person checks (Restricted zone, Night hours, Loitering, Main Gate anomaly, Normal baseline)
        people = [obj for obj in analysis.objects if obj.type == "person"]
        if people:
            person_desc = people[0].description
            triggered_person_alert = False

            if is_restricted:
                triggered_person_alert = True
                candidates.append(
                    DetectedEventCandidate(
                        event_type="RESTRICTED_ZONE_INTRUSION",
                        location=loc,
                        description=f"{person_desc} detected inside restricted zone ({loc}) at {ts_str}.",
                        severity="Critical" if is_night else "High",
                        should_alert=True,
                        triggered_rule="RULE_RESTRICTED_ZONE_PERSON",
                        metadata={"is_night": is_night},
                    )
                )

            # Check loitering: explicit loitering cue OR repeated person sightings at same location
            recent_same_loc = [
                ev
                for ev in self.repository.search_events(session_id=session_id, location=loc)
                if "PERSON" in ev.event_type
            ]
            loitering_cue = "loiter" in desc_lower or "loiter" in activities_lower
            repeated_person_at_loc = len(recent_same_loc) + 1 >= self.settings.loitering_threshold_count

            if loitering_cue or (repeated_person_at_loc and (is_main_gate or is_night or is_restricted)):
                triggered_person_alert = True
                sev = "Critical" if is_night else "High"
                candidates.append(
                    DetectedEventCandidate(
                        event_type="PERSON_LOITERING",
                        location=loc,
                        description=f"Person loitering at {loc.lower()}, {ts_str}.",
                        severity=sev,
                        should_alert=True,
                        triggered_rule="RULE_PERSON_LOITERING",
                        metadata={"prior_location_sightings": len(recent_same_loc), "is_night": is_night},
                    )
                )
            elif is_night:
                triggered_person_alert = True
                candidates.append(
                    DetectedEventCandidate(
                        event_type="NIGHT_PERSON_DETECTED",
                        location=loc,
                        description=f"{person_desc} detected during night hours at {loc} ({ts_str}).",
                        severity="High",
                        should_alert=True,
                        triggered_rule="RULE_NIGHT_PERSON_DETECTION",
                        metadata={"hour": analysis.timestamp.hour},
                    )
                )

            if not triggered_person_alert:
                # Normal daytime presence in non-restricted area: log event only, NO alert!
                candidates.append(
                    DetectedEventCandidate(
                        event_type="PERSON_DETECTED_NORMAL",
                        location=loc,
                        description=f"{person_desc} observed in normal area ({loc}) at {ts_str}.",
                        severity="Info",
                        should_alert=False,
                        metadata={"normal_baseline": True},
                    )
                )

        # 4. Fallback routine observation if no objects were parsed
        if not candidates:
            candidates.append(
                DetectedEventCandidate(
                    event_type="ROUTINE_PATROL_OBSERVATION",
                    location=loc,
                    description=f"Routine patrol frame at {loc} ({ts_str}): {analysis.description}",
                    severity="Info",
                    should_alert=False,
                )
            )

        return candidates

    def _is_night(self, ts: datetime) -> bool:
        hour = ts.hour
        if self.settings.night_start_hour > self.settings.night_end_hour:
            return hour >= self.settings.night_start_hour or hour <= self.settings.night_end_hour
        return self.settings.night_start_hour <= hour <= self.settings.night_end_hour
