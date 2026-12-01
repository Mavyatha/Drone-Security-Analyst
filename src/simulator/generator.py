"""Generates realistic simulated drone telemetry and labeled demo frame descriptions."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from config.settings import get_settings
from src.vision.schemas import TelemetrySchema


@dataclass(frozen=True)
class SimulatedPatrolItem:
    """Single simulated frame description paired with synchronized drone telemetry."""

    frame_id: str
    timestamp: datetime
    location: str
    camera_position: str
    drone_lat: float
    drone_lon: float
    altitude_m: float
    drone_status: str
    description: str
    is_simulated: bool = True

    def to_telemetry_schema(self, session_id: str) -> TelemetrySchema:
        return TelemetrySchema(
            session_id=session_id,
            frame_id=self.frame_id,
            timestamp=self.timestamp,
            drone_lat=self.drone_lat,
            drone_lon=self.drone_lon,
            altitude_m=self.altitude_m,
            drone_status=self.drone_status,
            location=self.location,
            camera_position=self.camera_position,
        )


SCENARIO_CATALOG: Dict[str, Dict[str, Any]] = {
    "Standard 24-Hour Property Patrol": {
        "description": "Default FlytBase scenario: Blue Ford F150 sightings, garage pedestrians, restricted zone breach, and midnight gate loitering.",
        "source": "file",
    },
    "Night Perimeter & Loitering Drill": {
        "description": "Night-hours patrol with repeated person sightings near Main Gate and an altitude anomaly over the Back Fence.",
        "items": [
            {
                "frame_id": "frame_001",
                "offset_min": 0,
                "location": "Main Gate",
                "camera_position": "North-Gate-NightIR",
                "drone_lat": 37.421998,
                "drone_lon": -122.084000,
                "altitude_m": 22.0,
                "drone_status": "PATROLLING",
                "description": "Frame 1: Empty main gate perimeter under floodlights.",
            },
            {
                "frame_id": "frame_002",
                "offset_min": 3,
                "location": "Main Gate",
                "camera_position": "North-Gate-NightIR",
                "drone_lat": 37.421999,
                "drone_lon": -122.084002,
                "altitude_m": 20.0,
                "drone_status": "INVESTIGATING",
                "description": "Frame 2: Person wearing dark jacket standing near the main gate at midnight.",
            },
            {
                "frame_id": "frame_003",
                "offset_min": 7,
                "location": "Main Gate",
                "camera_position": "North-Gate-NightIR",
                "drone_lat": 37.421997,
                "drone_lon": -122.084005,
                "altitude_m": 19.0,
                "drone_status": "ALERT_HOVER",
                "description": "Frame 3: Same person loitering near the main gate after midnight.",
            },
            {
                "frame_id": "frame_004",
                "offset_min": 12,
                "location": "Back Fence",
                "camera_position": "South-Perimeter-Thermal",
                "drone_lat": 37.421720,
                "drone_lon": -122.084310,
                "altitude_m": 145.0,
                "drone_status": "ALTITUDE_WARNING",
                "description": "Frame 4: Red pickup truck parked outside the restricted back fence.",
            },
        ],
        "base_time": "2026-12-01T23:55:00",
    },
    "Normal Daytime Operations (Low-Alert Baseline)": {
        "description": "Routine daytime patrol in normal zones to verify low false-positive alert rate.",
        "items": [
            {
                "frame_id": "frame_001",
                "offset_min": 0,
                "location": "Courtyard",
                "camera_position": "Central-Courtyard-360",
                "drone_lat": 37.422050,
                "drone_lon": -122.084120,
                "altitude_m": 28.0,
                "drone_status": "PATROLLING",
                "description": "Frame 1: Delivery courier walking across the normal courtyard walkway.",
            },
            {
                "frame_id": "frame_002",
                "offset_min": 15,
                "location": "Visitor Parking",
                "camera_position": "West-Lot-Wide",
                "drone_lat": 37.422110,
                "drone_lon": -122.084250,
                "altitude_m": 32.0,
                "drone_status": "PATROLLING",
                "description": "Frame 2: Silver sedan parked neatly in visitor parking.",
            },
            {
                "frame_id": "frame_003",
                "offset_min": 30,
                "location": "Courtyard",
                "camera_position": "Central-Courtyard-360",
                "drone_lat": 37.422060,
                "drone_lon": -122.084100,
                "altitude_m": 27.5,
                "drone_status": "DOCKING",
                "description": "Frame 3: Grounds maintenance worker inspecting courtyard planters.",
            },
        ],
        "base_time": "2026-12-01T10:30:00",
    },
}


class DroneDataSimulator:
    """Loads curated demo frames or synthesizes telemetry + simulated frame streams."""

    def __init__(self, sample_file: Optional[Path] = None) -> None:
        settings = get_settings()
        self.sample_file = sample_file or settings.sample_frames_path

    @staticmethod
    def list_scenarios() -> List[str]:
        return list(SCENARIO_CATALOG.keys())

    @staticmethod
    def get_scenario_description(scenario_name: str) -> str:
        meta = SCENARIO_CATALOG.get(scenario_name, {})
        return str(meta.get("description", "Simulated property patrol scenario."))

    def load_default_sample_frames(self) -> List[SimulatedPatrolItem]:
        """Load the canonical simulated frame sequence from data/sample_frames.json."""
        with open(self.sample_file, "r", encoding="utf-8") as fh:
            payload = json.load(fh)

        items: List[SimulatedPatrolItem] = []
        for row in payload.get("frames", []):
            items.append(
                SimulatedPatrolItem(
                    frame_id=row["frame_id"],
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    location=row["location"],
                    camera_position=row["camera_position"],
                    drone_lat=float(row["drone_lat"]),
                    drone_lon=float(row["drone_lon"]),
                    altitude_m=float(row["altitude_m"]),
                    drone_status=row["drone_status"],
                    description=row["description"],
                    is_simulated=True,
                )
            )
        return items

    def generate_scenario(
        self,
        scenario_name: str = "Standard 24-Hour Property Patrol",
    ) -> List[SimulatedPatrolItem]:
        """Generate simulated telemetry and frame descriptions for a chosen scenario."""
        config = SCENARIO_CATALOG.get(scenario_name)
        if not config or config.get("source") == "file":
            return self.load_default_sample_frames()

        base_ts = datetime.fromisoformat(config["base_time"])
        items: List[SimulatedPatrolItem] = []
        for entry in config["items"]:
            ts = base_ts + timedelta(minutes=int(entry.get("offset_min", 0)))
            items.append(
                SimulatedPatrolItem(
                    frame_id=entry["frame_id"],
                    timestamp=ts,
                    location=entry["location"],
                    camera_position=entry["camera_position"],
                    drone_lat=float(entry["drone_lat"]),
                    drone_lon=float(entry["drone_lon"]),
                    altitude_m=float(entry["altitude_m"]),
                    drone_status=entry["drone_status"],
                    description=entry["description"],
                    is_simulated=True,
                )
            )
        return items

    @staticmethod
    def generate_telemetry_for_video_frames(
        session_id: str,
        frame_ids_and_timestamps: List[tuple[str, datetime]],
        monitored_location: str = "Main Gate",
        camera_position: str = "Drone-Gimbal-Front",
        base_lat: float = 37.421998,
        base_lon: float = -122.084000,
        altitude_m: float = 25.0,
    ) -> List[TelemetrySchema]:
        """Synthesize realistic drone telemetry synchronized to extracted video frame timestamps."""
        telemetry_list: List[TelemetrySchema] = []
        for idx, (frame_id, ts) in enumerate(frame_ids_and_timestamps):
            # Small deterministic patrol drift across frames
            lat = round(base_lat + (idx * 0.000015), 6)
            lon = round(base_lon - (idx * 0.000012), 6)
            alt = round(altitude_m + ((idx % 3) - 1) * 0.8, 2)
            telemetry_list.append(
                TelemetrySchema(
                    session_id=session_id,
                    frame_id=frame_id,
                    timestamp=ts,
                    drone_lat=lat,
                    drone_lon=lon,
                    altitude_m=alt,
                    drone_status="PATROLLING",
                    location=monitored_location,
                    camera_position=camera_position,
                )
            )
        return telemetry_list
