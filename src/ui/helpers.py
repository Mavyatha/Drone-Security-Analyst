"""Shared UI formatting and session helper functions for the Streamlit dashboard."""

from __future__ import annotations

import csv
import io
from typing import Any, Dict, List


SEVERITY_COLORS: Dict[str, str] = {
    "Critical": "#FF4B4B",
    "High": "#FF8C00",
    "Medium": "#FFD166",
    "Low": "#06D6A0",
    "Info": "#4EA8DE",
}


def severity_badge(severity: str) -> str:
    """Return a clean markdown-formatted severity indicator."""
    icons = {
        "Critical": "🔴 CRITICAL",
        "High": "🟠 HIGH",
        "Medium": "🟡 MEDIUM",
        "Low": "🟢 LOW",
        "Info": "🔵 INFO",
    }
    return icons.get(severity, severity)


def events_to_csv_bytes(events: List[Any]) -> bytes:
    """Serialize Event ORM records to UTF-8 CSV bytes for download."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["event_id", "session_id", "frame_id", "timestamp", "event_type", "severity", "location", "description"]
    )
    for ev in events:
        writer.writerow(
            [
                ev.event_id,
                ev.session_id,
                ev.frame_id,
                ev.timestamp.isoformat(),
                ev.event_type,
                ev.severity,
                ev.location,
                ev.description,
            ]
        )
    return buf.getvalue().encode("utf-8")
