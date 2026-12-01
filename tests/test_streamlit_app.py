"""Integration smoke tests verifying all 11 Streamlit dashboard pages render without errors."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

import app as streamlit_app

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def test_all_streamlit_pages_render_without_exception(pipeline, test_settings):
    pipeline.run_simulated_session("Standard 24-Hour Property Patrol")
    streamlit_app.get_pipeline.clear()

    pages = [
        "Home / Overview",
        "Start Monitoring",
        "Upload Video",
        "Frame Analysis",
        "Telemetry",
        "Event Timeline",
        "Security Alerts",
        "Frame Search",
        "AI Security Analyst Chat",
        "Session Summary",
        "System Settings",
    ]

    at = AppTest.from_file(APP_PATH, default_timeout=20)
    at.run()
    assert not at.exception

    for page_name in pages:
        at.sidebar.radio[0].set_value(page_name).run()
        assert not at.exception, f"Page '{page_name}' raised exception: {at.exception}"
